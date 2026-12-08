"""The typed object graph. Nothing crosses a stage boundary except one of these.

Mirrors ``db/migrations/0001_init.sql``. Where the two disagree, the migration is
authoritative for storage and this module is authoritative for semantics.

Timestamps are timezone-aware UTC everywhere in memory and ISO-8601 'Z' strings on
disk; :func:`to_iso` / :func:`from_iso` are the only sanctioned conversion, because
the queue's lease logic depends on those strings sorting lexicographically.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, field_validator

__all__ = [
    "CONFIDENCE_PROVENANCE",
    "PAGE_READING_CONFIDENCE",
    "PUBLIC_RECORD_CONFIDENCE",
    "Candidate",
    "Company",
    "CompanyExtraction",
    "ComplianceVerdict",
    "Contact",
    "DnsHygiene",
    "EmailStatus",
    "EmployeeBand",
    "Evidence",
    "FundingInfo",
    "Job",
    "JobStatus",
    "Lead",
    "LegalityClass",
    "Offer",
    "PageTriggerCode",
    "Persona",
    "QueryPlan",
    "RawDocument",
    "StageResult",
    "Tier",
    "Trigger",
    "TriggerCode",
    "from_iso",
    "lead_id_for",
    "provenance_of",
    "to_iso",
    "utcnow",
]


# ------------------------------------------------------------------ time helpers


def utcnow() -> datetime:
    """Timezone-aware now, in UTC. Never use ``datetime.now()`` bare."""
    return datetime.now(UTC)


def to_iso(value: datetime) -> str:
    """Serialize to a lexicographically sortable ISO-8601 UTC string."""
    if value.tzinfo is None:
        raise ValueError("refusing to serialize a naive datetime; attach UTC first")
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def from_iso(value: str) -> datetime:
    """Parse what :func:`to_iso` produced (and plain ISO-8601, for hand-edited rows)."""
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def lead_id_for(canonical_domain: str) -> str:
    """Stable forever: ``sha256(canonical_domain)[:16]``."""
    return hashlib.sha256(canonical_domain.strip().lower().encode()).hexdigest()[:16]


# ------------------------------------------------------------------ vocabularies

# T0_INBOUND is not in the master prompt's taxonomy. PLAN.md 2.8: inbound mail from
# contact@cindrasec.com is the highest-intent source there is, and it needs a trigger
# code so it inherits dedupe, compliance and scoring like everything else.
TriggerCode = Literal[
    "T0_INBOUND",
    "T1_AI_SHIP",
    "T2_FUNDING",
    "T3_HIRING_SEC",
    "T4_HIRING_AI_ONLY",
    "T5_COMPLIANCE",
    "T6_INCIDENT",
    "T7_SURFACE_SPRAWL",
    "T8_HYGIENE_GAP",
    "T9_MARKETPLACE",
    "T10_VENDOR_PRESSURE",
    "T11_STACK_RISK",
    "T12_LOCAL",
]

# The subset a model reading one page may claim. Four codes are excluded.
#
# Three are not page facts at all, and a model asserting one would assert a lookup
# nobody made:
#
#   T0_INBOUND         mail we received at contact@cindrasec.com
#   T7_SURFACE_SPRAWL  derived by the Enricher from certificate-transparency logs
#   T8_HYGIENE_GAP     derived by the Enricher from a live DNS query
#
# `T9_MARKETPLACE` is the fourth and it is excluded on measured evidence rather than on
# principle. Its designed source is a third-party listing -- `serp_marketplace_pentest`
# in `icp.yaml`, a SerpAPI query, **commented out** with a note that restoring it as
# written would only spend credits again -- and `TRIGGER_DECAY_DAYS` gives it 14 days,
# the shortest in the table, because a posted brief goes stale. It has **zero live
# triggers in the corpus and has never had one.**
#
# Then rule 12 shipped and all three probe variants claimed it off tavus.io, whose
# visible text is an API platform, a pricing link and a Book Demo button and contains no
# brief, bounty or RFP of any kind. Three of three is stable rather than a sampling
# fluke, and the identifier is the likeliest reason: "MARKETPLACE" reads as *they have
# one*, which fights the definition the prompt gives it.
#
# What makes that unacceptable rather than merely noisy is `recommended_offer`:
# `T9_MARKETPLACE` short-circuits it to `gig` **ahead of every other code**, on the
# reasoning that a marketplace brief means the prospect has already written down that
# they want to buy. So a false T9 does not add 28 points, it **re-prices the
# engagement** -- and every downstream guard keys on the offer, so the wrong price
# reaches a prospect's inbox with nothing to catch it.
#
# The asymmetry decides it, the way it decided `inferred_band_from_open_roles`: the
# honest case is a company publishing its own bounty scope, which has produced nothing
# in the life of the project, and the false case produced itself on the first probe.
# Restoring it means restoring a template that reads the marketplace, which is where
# the signal was always supposed to come from -- not widening what a homepage may claim.
#
# The last two are `DERIVED_TRIGGERS`: they carry no date on a card precisely because
# `observed_at` is when *we* looked, not when the company acted. A page sighting of one
# would arrive dated, which is the defect that note exists to prevent.
#
# Narrowed in the grammar rather than forbidden in the prompt, because **a rule in the
# prompt is a preference and a rule in the code is a rule** -- the seventh time that
# conclusion is reached here, after `means`, the offer slugs, the free-offer flag, the
# recency guard, the Bengali field and the invented-offer guard. The Resolver filters
# incoming codes against the full `TriggerCode` and never re-validates a stored
# extraction, so narrowing this costs no already-written row.
PageTriggerCode = Literal[
    "T1_AI_SHIP",
    "T2_FUNDING",
    "T3_HIRING_SEC",
    "T4_HIRING_AI_ONLY",
    "T5_COMPLIANCE",
    "T6_INCIDENT",
    "T10_VENDOR_PRESSURE",
    "T11_STACK_RISK",
    "T12_LOCAL",
]

Persona = Literal["founder_cto", "head_eng", "compliance", "ai_lead", "generic"]
EmailStatus = Literal["verified", "role_account", "catch_all", "risky", "unverified", "none"]
EmployeeBand = Literal["1-10", "11-50", "51-200", "201-1000", "1000+"]
Tier = Literal["A", "B", "C", "REJECT"]
Offer = Literal["snapshot_free", "watch", "ai_llm_assessment", "gig"]
LegalityClass = Literal["public_record", "public_web", "licensed_api", "first_party"]

# `triggers.confidence` is **provenance, not probability**, and it was two magic numbers
# in two agents with a third place formatting them.
#
# The Resolver writes 0.7 for a trigger a 4B read off a page; the Enricher writes 0.8
# for one derived from a public record it looked up itself, and its own comment says so:
# "a public record read directly, not a model's reading of a page". Neither varies by
# company -- there are exactly two values the column can ever hold.
#
# Rendered as `0.70` and `0.80` on a Discord card that is the difference between a
# constant and a measurement, and it reads as the second: an operator seeing
# `T1_AI_SHIP 0.70` reasonably takes it for "70% sure about *this* claim". It is not.
# Named here so the two writers and the card cannot drift, and so the card can print
# what the number means instead of the number.
PAGE_READING_CONFIDENCE = 0.7
PUBLIC_RECORD_CONFIDENCE = 0.8

#: How we came to believe a trigger, keyed by the constant that records it.
CONFIDENCE_PROVENANCE: dict[float, str] = {
    PAGE_READING_CONFIDENCE: "read off their page",
    PUBLIC_RECORD_CONFIDENCE: "public record",
}


def provenance_of(confidence: float) -> str:
    """The phrase for a stored confidence, or the number when it is neither constant.

    Falls back rather than failing closed, the same call as `surfaces` against `offers`:
    a third value in the column is a bug, and dropping the trigger to report it would
    hide a real signal from the operator. Compared with a tolerance because the value
    makes a round trip through SQLite REAL, and an exact float key is the kind of thing
    that works until the day it does not.
    """
    for value, phrase in CONFIDENCE_PROVENANCE.items():
        if abs(confidence - value) < 1e-9:
            return phrase
    return f"{confidence:.2f}"


JobStatus = Literal["pending", "in_flight", "done", "failed", "dead"]


class _Model(BaseModel):
    """Strict base: unknown fields are an error, not a shrug."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


# ------------------------------------------------------------------ provenance


class Evidence(_Model):
    """Proof of what we saw and when. A claim without one of these does not exist."""

    evidence_id: str = ""
    url: HttpUrl
    source_id: str
    snippet: str = Field(max_length=500)
    observed_at: datetime
    content_sha256: str
    last_checked_at: datetime | None = None
    reachable: bool | None = None

    def model_post_init(self, _context: Any, /) -> None:
        if not self.evidence_id:
            digest = hashlib.sha256(f"{self.url}|{self.content_sha256}".encode()).hexdigest()
            object.__setattr__(self, "evidence_id", digest[:16])


class RawDocument(_Model):
    """A fetched artifact. ``body`` is held in memory only.

    PLAN.md 2.7: the body is persisted zstd-compressed under ``var/cache/``, and only
    this row's metadata goes to SQLite, so the DB stays small enough to back up nightly.
    """

    content_sha256: str
    url: HttpUrl
    source_id: str
    legality_class: LegalityClass
    content_type: str | None = None
    byte_size: int = 0
    fetched_at: datetime
    expires_at: datetime | None = None
    injection_flag: bool = False
    body: str | None = None


# ------------------------------------------------------------------ entities


class DnsHygiene(_Model):
    """Public DNS record lookups only.

    Never a finding, never "we scanned you", never an active probe. An internal
    prioritisation hint and nothing else.
    """

    mx_present: bool | None = None
    spf: str | None = None
    dmarc_policy: Literal["none", "quarantine", "reject"] | None = None
    dkim_present: bool | None = None
    dnssec: bool | None = None
    security_txt: bool | None = None
    checked_at: datetime | None = None


class FundingInfo(_Model):
    stage: str | None = None
    amount_usd: float | None = None
    currency: str | None = None
    announced_at: datetime | None = None
    investors: list[str] = Field(default_factory=list)


class Trigger(_Model):
    """A dated reason to buy. Fit alone is noise; this is the actual product."""

    code: TriggerCode
    confidence: float = Field(ge=0, le=1)
    observed_at: datetime
    decays_at: datetime
    evidence: list[Evidence] = Field(min_length=1)
    rationale: str = Field(default="", max_length=280)


class Contact(_Model):
    full_name: str | None = None
    role_title: str | None = None
    persona: Persona | None = None
    email: EmailStr | None = None
    email_status: EmailStatus = "none"
    linkedin_url: HttpUrl | None = None
    source: Evidence
    # B2B only. Business contacts, never personal addresses, never unaffiliated people.
    pii_basis: Literal["public_business_contact"] = "public_business_contact"


class Company(_Model):
    canonical_domain: str
    legal_name: str | None = None
    display_name: str
    country: str | None = Field(default=None, min_length=2, max_length=2)
    hq_city: str | None = None
    employee_band: EmployeeBand | None = None
    industry: str | None = None
    description: str | None = None
    tech_signals: list[str] = Field(default_factory=list)
    ai_surface: list[str] = Field(default_factory=list)
    subdomain_count_ct: int | None = None
    dns_hygiene: DnsHygiene | None = None
    funding: FundingInfo | None = None
    first_seen_at: datetime = Field(default_factory=utcnow)
    last_updated_at: datetime = Field(default_factory=utcnow)

    @field_validator("canonical_domain", mode="before")
    @classmethod
    def _normalize(cls, v: str) -> str:
        if not isinstance(v, str) or not v.strip():
            raise ValueError("canonical_domain is required and must be a non-empty string")
        return v.strip().lower().rstrip(".")

    @field_validator("country", mode="before")
    @classmethod
    def _upper_country(cls, v: str | None) -> str | None:
        return v.strip().upper() if isinstance(v, str) and v.strip() else None


class ComplianceVerdict(_Model):
    passed: bool
    checks: dict[str, bool] = Field(default_factory=dict)
    basis: str = "legitimate_interest_b2b"
    vetoes: list[str] = Field(default_factory=list)
    reviewed_at: datetime = Field(default_factory=utcnow)


class Lead(_Model):
    lead_id: str
    company: Company
    contacts: list[Contact] = Field(default_factory=list, max_length=3)
    triggers: list[Trigger] = Field(min_length=1)  # NO TRIGGER, NO LEAD.
    score: int = Field(ge=0, le=100)
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    tier: Tier
    recommended_offer: Offer
    outreach_angle: str = Field(default="", max_length=400)
    bengali_angle: str | None = None
    risk_notes: list[str] = Field(default_factory=list)
    compliance: ComplianceVerdict
    first_seen_at: datetime = Field(default_factory=utcnow)
    last_updated_at: datetime = Field(default_factory=utcnow)
    pipeline_version: str
    prompt_version: str = ""


# ------------------------------------------------------------------ pipeline transport


class QueryPlan(_Model):
    """Scout output: one search to run, and why."""

    query: str
    engine: str = "google"
    # Which `icp.yaml` template produced this. Carried all the way to
    # `companies.discovered_by` so query yield is measurable rather than argued:
    # without it there is no way to tell which template found the funded healthtech
    # and which found the tic-tac-toe game, and every rewrite is a guess.
    template_id: str = ""
    params: dict[str, str] = Field(default_factory=dict)
    targets: list[TriggerCode] = Field(default_factory=list)
    rationale: str = ""
    cache_ttl_hours: int = 24


class Candidate(_Model):
    """Extractor output: unresolved claims, still awaiting canonicalization."""

    candidate_id: str
    content_sha256: str
    display_name: str
    homepage: HttpUrl | None = None
    country: str | None = None
    description: str | None = None
    tech_signals: list[str] = Field(default_factory=list)
    ai_surface: list[str] = Field(default_factory=list)
    trigger_claims: list[Trigger] = Field(default_factory=list)
    contacts: list[Contact] = Field(default_factory=list)
    resolved_domain: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class CompanyExtraction(_Model):
    """What the local model is actually asked to emit. Flat, on purpose.

    Measured on a Pi 5 (2026-08-15): asking a 4B for the full nested ``Candidate``
    shape timed out at 180 s per page. Two separate problems, one fix:

    1. **Grammar cost.** Ollama compiles the JSON Schema into a sampling grammar.
       ``Candidate`` carries three nested ``$defs`` (Evidence, Trigger, Contact);
       every sampled token is checked against that, and it is far more expensive
       than a flat object with string lists.

    2. **Hallucination surface.** The nested shape asked the model to emit
       ``Evidence.url`` and ``Evidence.content_sha256``. Those are *facts already
       known to the Harvester* — the URL we fetched and the hash of what came back.
       Letting a 4B invent them puts fabricated values in the one field the entire
       "no evidence, no lead" rule rests on.

    So the model emits claims and verbatim snippets; the pipeline attaches
    provenance from the ``RawDocument`` it already has. The model cannot invent a
    URL because it is never asked for one.

    Every bound below is deliberate. Measured on the Pi (2026-08-15), decode is
    99% of the cost on a short page and 68% on a long one, at roughly 2.8 tok/s.
    Prefill is nearly free by comparison. So the lever is output length, and the
    cheapest way to bound output is the grammar itself: ``maxLength`` and
    ``maxItems`` reach Ollama through the JSON Schema, so the model *cannot* run
    long. That is worth far more than asking it politely in the prompt.
    """

    display_name: str = Field(max_length=80)
    canonical_domain: str | None = Field(default=None, max_length=80)
    country: str | None = Field(default=None, max_length=2)
    # A one-line summary, not an essay. Unbounded, a 4B will happily write 300
    # tokens of marketing copy here and blow the whole latency budget.
    description: str | None = Field(default=None, max_length=160)
    employee_band: EmployeeBand | None = None
    industry: str | None = Field(default=None, max_length=40)
    tech_signals: list[Annotated[str, Field(max_length=24)]] = Field(
        default_factory=list, max_length=6
    )
    ai_surface: list[Annotated[str, Field(max_length=24)]] = Field(
        default_factory=list, max_length=4
    )
    trigger_codes: list[PageTriggerCode] = Field(default_factory=list, max_length=4)
    # Verbatim spans supporting the claims above. The Extractor pairs these with
    # the fetched URL + content hash to build real Evidence objects.
    evidence_snippets: list[Annotated[str, Field(max_length=120)]] = Field(
        default_factory=list, max_length=2
    )


class LeadProse(_Model):
    """The only three fields a model is allowed to write on a Lead.

    Separate from `Lead` on purpose. The Scorer computes the number first and hands it
    to the model as a fact; this schema has no numeric field at all, so there is no
    shape in which the model's output could become the score.

    The bounds are grammar rules through Ollama's `format`, and they hold: a field
    bounded at 20 returns exactly 20 characters, cut mid-phrase. That is also what keeps
    a 4B from writing 300 tokens of marketing copy at 3.7 tok/s.

    **They bound characters, though, and the decode budget bounds tokens** -- the same
    number only in English. Every bound here is half a decision; the other half is
    `PROSE_MAX_TOKENS*` in `scorer.py`, and nothing at runtime notices if they disagree.
    Raising one of these without raising the budget means the grammar permits a string
    the budget cannot finish, and the object is lost to a JSON EOF rather than arriving
    short.
    """

    rationale: str = Field(default="", max_length=280)
    # Section 7: name the observed trigger, name what we would look at, make a
    # low-friction ask. Never imply anything has already been scanned.
    outreach_angle: str = Field(default="", max_length=400)
    # A real rewrite for BD prospects, not a machine gloss. Reviewed by a human
    # before Phase 5 closes.
    #
    # 220, not 400. Bengali is several tokens per *character* in this tokenizer, so the
    # old bound was legal grammar worth ~1200 tokens on a box that does 3.7 tok/s --
    # minutes per BD lead, to say something an English angle says in 400 characters. The
    # grammar enforced it faithfully; the budget could not pay for it, and the decode
    # died inside a string that was never going to be too long.
    bengali_angle: str | None = Field(default=None, max_length=220)


class Job(_Model):
    """A row of the durable queue."""

    job_id: str
    kind: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: JobStatus = "pending"
    priority: int = 100
    # Two counters, because an interruption is not a failure. `attempts` is charged
    # only when a stage ran and errored; `reclaims` when a lease was orphaned by a
    # worker that died or was restarted mid-job. Conflating them let three deploys
    # bury a job that had never failed.
    attempts: int = 0
    max_attempts: int = 3
    reclaims: int = 0
    max_reclaims: int = 10
    dedupe_key: str | None = None
    worker_id: str | None = None
    lease_expires_at: datetime | None = None
    available_at: datetime = Field(default_factory=utcnow)
    last_error: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class StageResult(_Model):
    """What a stage hands back. ``follow_on`` jobs are enqueued in the same
    transaction that completes the current job — that is what makes the pipeline
    exactly-once across a power cut."""

    ok: bool
    stage: str
    job_id: str
    follow_on: list[tuple[str, dict[str, Any]]] = Field(default_factory=list)
    error: str | None = None
    duration_ms: int = 0
    cost_units: float = 0.0
