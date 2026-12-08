#!/usr/bin/env python
"""Ask the same page three times under three grammars, and print what came back raw.

`description` and `industry` have been null for every company ever extracted --
583 of 583, and 0 of 37 after the prompt was fixed to describe them. Two prompt
hypotheses have now been written and both missed, so this stops arguing about the
wording and looks at the one thing nothing in the pipeline records: **the bytes the
model actually returned**.

`StructuredLLM.generate` parses and discards the raw text, so an omitted key and an
explicit `null` are indistinguishable by the time anything logs them -- Pydantic turns
both into `None`. They are completely different defects:

  * **omitted** -- the grammar let the model skip the field. `required` is
    `['display_name']` and nothing else, so every optional property is legal to leave
    out, and the shortest legal completion is the one a low-temperature sampler takes.
    That is a schema bug and no amount of prompt wording fixes it.
  * **explicit null** -- the model was asked, considered, and declined. That is a
    prompt or a page-budget problem, and the next move is rule wording or
    `PROMPT_CHAR_BUDGET`.

The three variants differ *only* in the grammar. The prompt is byte-identical in all
three, so whatever the difference is, it is not the wording:

  control   the shipping schema, exactly as the Extractor sends it
  required  same, but the probed fields are required with no `null` branch and, for a
            list, `minItems: 1`, so the grammar has no path that says nothing
  minimal   name plus the probed fields. If the model fills it here and not in
            `control`, the cost is the size of the object rather than the fields

`--fields` is the whole script now, because this was never only about two columns.
`trigger_codes` was the third field to hit it and the most expensive: `T1_AI_SHIP` is
the heaviest trigger in the taxonomy and **666 rows, zero written in the 78 days
after the template fallback was deleted**, because the fallback was the only thing
producing it. `required` is `['display_name']` and nothing else, the enum ships as
thirteen bare identifiers with not one of them described, and
`prompts/extract_company.md` never names a single code -- so the test that exempted
`trigger_codes` from the prompt-coverage guard argued from "248 T1_AI_SHIP triggers"
that the enum is self-documenting, **citing a count the fallback had written.** The
evidence for the exemption was the defect.

`--show-text` is here for the same reason. The first T1 probe reported a full 1493 of
1500 chars and the model returned no AI surface at all -- on a page whose URL is an
AI-feature announcement. The budget had been spent on the site's navigation and
industry list, so that run could not tell "the model will not name the trigger" from
"the model was never shown the claim", and the count on its own said neither.

Run it on the Pi -- it needs the real Ollama:

    .venv/bin/python scripts/probe_extraction.py https://rtrvr.ai
    .venv/bin/python scripts/probe_extraction.py --fields trigger_codes,ai_surface \
        --show-text https://tavus.io

Roughly 64 s per variant per URL. It writes nothing to the database.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import sys
from typing import Any

import httpx

from cindraleads.agents.extractor import PROMPT_CHAR_BUDGET
from cindraleads.config import load_prompt, settings
from cindraleads.injection import wrap_untrusted
from cindraleads.llm import LLMRequest, ModelRegistry, OllamaBackend, strip_schema_annotations
from cindraleads.models import CompanyExtraction
from cindraleads.textextract import extract_text

DEFAULT_FIELDS = ("description", "industry")

# Three variants at up to ~140 s each on a warm Pi, and the slowest is the one worth
# waiting for. Deliberately not derived from `MAX_STAGE_SECONDS`: that bounds what a
# worker may spend holding a job, and nothing here holds a job.
PROBE_TIMEOUT_SECONDS = 600.0


def _control_schema() -> dict[str, Any]:
    schema = strip_schema_annotations(CompanyExtraction.model_json_schema())
    assert isinstance(schema, dict)
    return schema


def probed_fields(spec: str) -> tuple[str, ...]:
    """Parse `--fields`, rejecting a name the schema does not have.

    A typo used to reach `_minimal_schema` and die on `KeyError: 'anyOf'` several
    frames down. `withheld_angles.py` read a column its SELECT did not have and
    `reprose_selection.py` read a `jobs.state` that is called `status`; both reached
    the Pi and both were found by running them. **An instrument that crashes on the
    box is one you stop reaching for**, so the failure belongs at the argument.
    """
    names = tuple(part.strip() for part in spec.split(",") if part.strip())
    known = set(CompanyExtraction.model_fields)
    unknown = [name for name in names if name not in known]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"not fields of CompanyExtraction: {', '.join(unknown)}. "
            f"Choose from: {', '.join(sorted(known))}"
        )
    return names or DEFAULT_FIELDS


def _demand(prop: dict[str, Any]) -> dict[str, Any]:
    """The same property with every legal way of saying nothing taken away.

    `str | None` with a default is two separate invitations to stay silent -- the
    `null` branch, and absence from `required`. A list carries a third: `[]` is as
    legal as a filled array. The shortest legal completion is the one a
    low-temperature sampler takes, so each of those is a path to an empty column
    that no prompt wording closes.

    **The array variant must never ship.** A grammar that forces `trigger_codes` to
    hold an item is the `CallFirst`/`Gleamit` defect rebuilt one layer down: a claim
    about a stranger asserted because the shape demanded one rather than because
    anything read the page, and the evidence gate cannot catch it -- `trigger_codes
    = claimed if evidence_ids else []` asks whether *a* snippet verified, never
    whether a snippet supports *this* trigger. It belongs here, where the only
    question is whether the model can produce the field when it has no way out.
    """
    string_branch = next(
        (b for b in prop.get("anyOf", []) if b.get("type") == "string"),
        None,
    )
    if string_branch is not None:
        return dict(string_branch)
    if prop.get("type") == "array":
        return {**prop, "minItems": 1}
    return dict(prop)  # already a bare value -- the fix has landed


def _required_schema(fields: tuple[str, ...]) -> dict[str, Any]:
    """The shipping schema with the probed fields' escape routes removed.

    Takes the string branch alone, or `minItems: 1` for a list, and puts the key in
    `required`, leaving the model no legal output that lacks a value.
    """
    schema = copy.deepcopy(_control_schema())
    props = schema["properties"]
    for name in fields:
        props[name] = _demand(props[name])
    schema["required"] = sorted({*schema.get("required", []), *fields})
    return schema


def _minimal_schema(fields: tuple[str, ...]) -> dict[str, Any]:
    """Name plus the fields under investigation. Nothing else to spend decode on."""
    control = _control_schema()["properties"]
    return {
        "type": "object",
        "properties": {
            "display_name": dict(control["display_name"]),
            **{name: _demand(control[name]) for name in fields},
        },
        "required": ["display_name", *fields],
    }


def _verdict(raw: str, fields: tuple[str, ...]) -> str:
    """Omitted, explicitly null, or filled -- per field, from the raw bytes.

    The three are different defects with different fixes and every log in the
    pipeline flattens them: Pydantic turns an omitted key and an explicit `null`
    into the same `None`, and an empty list reaches a column as "nothing here".
    """
    try:
        obj = json.loads(raw)
    except ValueError:
        return "unparseable JSON"
    if not isinstance(obj, dict):
        return "not an object"
    parts = []
    for name in fields:
        if name not in obj:
            parts.append(f"{name}=OMITTED")
        elif obj[name] is None:
            parts.append(f"{name}=null")
        elif obj[name] == []:
            parts.append(f"{name}=EMPTY")
        else:
            parts.append(f"{name}={obj[name]!r}")
    return "  ".join(parts)


async def _probe(
    url: str,
    *,
    model: str,
    backend: OllamaBackend,
    template: str,
    fields: tuple[str, ...],
    show_text: bool,
) -> None:
    async with httpx.AsyncClient(
        timeout=30.0, follow_redirects=True, headers={"User-Agent": "cindraleads-probe"}
    ) as client:
        response = await client.get(url)
        response.raise_for_status()
        body = response.text

    page_text = extract_text(body, max_chars=PROMPT_CHAR_BUDGET)
    prompt = template.format(url=url, content=wrap_untrusted(page_text))
    print(f"\n=== {url}")
    print(f"page text fed to the model: {len(page_text)} chars (budget {PROMPT_CHAR_BUDGET})")
    if show_text:
        # The count alone cannot tell a full budget of the article from a full budget
        # of the navigation menu, and the difference decides whether an empty field
        # is the model declining or the model never having been shown the fact.
        # `extract_text` keeps what a visitor sees, in document order, so a page whose
        # nav and industry list come before the post spends the whole budget on chrome.
        print("--- page text begins")
        print(page_text)
        print("--- page text ends")

    for name, schema in (
        ("control", _control_schema()),
        ("required", _required_schema(fields)),
        ("minimal", _minimal_schema(fields)),
    ):
        request = LLMRequest(
            prompt=prompt, schema=schema, model=model, temperature=0.2, max_tokens=1024
        )
        try:
            result = await backend.generate(request)
        except (httpx.HTTPError, OSError) as exc:
            print(f"  {name:9} BACKEND ERROR {type(exc).__name__}: {exc}")
            continue
        print(f"  {name:9} {result.latency_ms / 1000:5.1f}s  {_verdict(result.text, fields)}")
        print(f"            raw: {result.text.strip()[:600]}")


async def _main(
    urls: list[str], *, fields: tuple[str, ...], show_text: bool, timeout: float
) -> int:
    cfg = settings()
    template = load_prompt("extract_company", base=cfg.resolve(cfg.prompt_dir))
    model = ModelRegistry.from_config(cfg).tag("workhorse")
    # Production's ceiling is 180 s and it is right there: a stage that slow is one the
    # worker should give up on. A probe is not a stage. The `required` variant is the
    # largest grammar of the three and therefore the slowest, and it is the one that
    # answers whether the model *can* fill a field when it has no way out -- so on a
    # warm Pi it is the first to die and the last one you can afford to lose. Measured
    # 2026-12-08: control 97.8 s, minimal 139.5 s, required `ReadTimeout`.
    backend = OllamaBackend(timeout=timeout)
    print(f"model: {model}")
    print(f"probing: {', '.join(fields)}")
    for url in urls:
        try:
            await _probe(
                url,
                model=model,
                backend=backend,
                template=template,
                fields=fields,
                show_text=show_text,
            )
        except (httpx.HTTPError, OSError) as exc:
            print(f"\n=== {url}\n  FETCH FAILED {type(exc).__name__}: {exc}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="+", help="page URLs to extract")
    parser.add_argument(
        "--fields",
        type=probed_fields,
        default=DEFAULT_FIELDS,
        help=(
            "comma-separated CompanyExtraction fields to interrogate "
            f"(default: {','.join(DEFAULT_FIELDS)})"
        ),
    )
    parser.add_argument(
        "--show-text",
        action="store_true",
        help="print the page text handed to the model, not just its length",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=PROBE_TIMEOUT_SECONDS,
        help=(
            "seconds to wait for one generation "
            f"(default {PROBE_TIMEOUT_SECONDS:.0f}; production's ceiling is 180)"
        ),
    )
    args = parser.parse_args()
    return asyncio.run(
        _main(
            args.urls,
            fields=args.fields,
            show_text=args.show_text,
            timeout=args.timeout,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
