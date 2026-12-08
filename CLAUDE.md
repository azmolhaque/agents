# CindraLeads

Autonomous lead intelligence for Cindrasec. Runs on a Raspberry Pi 5 (16 GB).

## Absolute rules

1. **PASSIVE-ONLY.** Never write code that scans, probes, brute-forces, or authenticates
   against a prospect. Public-record and self-published lookups only. This is a legal
   boundary and the entire brand promise ("no scan without a signed RoE"), not a
   preference. See `PLAN.md` and `docs/COMPLIANCE.md` (Phase 5).
2. Every lead needs >= 1 Trigger with >= 1 reachable Evidence URL. **No evidence, no lead.**
3. Local model first. Cloud API is a rationed escalation path with a hard daily cap
   (`DAILY_CLOUD_USD_CAP`, default $0.50), persisted in SQLite, surviving restart.
4. Nothing crosses a stage boundary except a validated Pydantic model.
5. Secrets live in `.env`, are redacted in logs, and are never committed.
6. The Dispatcher writes to Discord. It **never** emails a prospect. A human decides.

## Commands

```
make install     # venv + dev extras
make test        # everything
make check       # lint + typecheck + test (what CI runs)
make gate        # Phase 0 acceptance: 100 jobs, kill -9, exactly once
make fmt         # ruff format + autofix
make schema      # regenerate db/schema.sql from db/migrations/
make fixtures    # gather tests/fixtures/html/ (needs open outbound HTTPS)
make bench       # Phase 1 benchmark -> docs/BENCHMARKS.md (RUN ON THE PI)

cindra db migrate | db status | db schema-dump | db backup <path>
cindra queue status | queue reclaim | queue enqueue --kind K
cindra harvest [--dry-run] [--limit N]   # Scout -> durable harvest jobs
cindra pipeline                          # harvest -> extract -> resolve -> enrich -> score -> dispatch
cindra work --kinds harvest.query,extract.candidate,... [--drain-inflight]
cindra dispatch-test [--dry-run]         # prove the Discord wiring, any tier
cindra health                            # what the thermal governor sees
cindra queue release [--kind K]          # pull deferred jobs forward
cindra status                            # candidates, companies, live triggers
cindra maintain [--dry-run] [--no-network]  # nightly: retire, decay, resample, purge
cindra reconcile [--force] [--reprose]   # enqueue-only: lost/superseded extracts, unenriched, stale scores
cindra explain [--near-misses N]         # scores, penalties, and yield per query template
cindra digest [--dry-run] [--limit N]    # batch the Tier C backlog to Discord
cindra serve [--port 9109]               # /healthz, /metrics, HTML view (localhost)
cindra worklist [--limit N] [--tier A,B] # the call list: who to email, and what to say
cindra suppress <domain> [--reason R] [--remove] [--list]  # never contact them again
cindra feedback <lead_id> good|bad        # manual verdict, same write path as the bot
cindra feedback-bot                       # Discord gateway client (optional unit)
cindra precision-report [--write]         # of what we sent, how much was worth sending
cindra critic [--write]                   # proposals. Applies none of them.
cindra acceptance [--hours 72] [--write]  # what the unattended run actually proved
cindra selftest prepare | selftest verify # what `make gate` drives
cindra version                            # build and pipeline version
```

`test_every_command_is_documented_and_every_documented_command_exists` reads this block
against the real Typer app, in both directions and with no exemption list. The reverse
half is the one that was failing: `suppress` and `worklist` were named repeatedly in the
prose below while this block -- the place anyone looks for the list -- omitted them.

## Conventions

Python 3.11+, asyncio, Pydantic v2, ruff + mypy strict, pytest.
Every network call: timeout, retry with jitter, circuit breaker.
Every LLM call: JSON Schema via Ollama `format`, parsed into Pydantic, retried once at
temp 0, then escalated, then dead-lettered. **Never regex a model's prose into a field.**
Prefer stdlib and small arm64-native deps. Justify anything over ~200 MB.

## Approved deviations from the master prompt

These are decided; do not "fix" them back. Rationale in `PLAN.md` Part 2.

- **No `qwen3:1.7b` router.** Three models contend for two Ollama load slots. Two
  resident models only: `qwen3:4b-instruct` + `bge-m3`.
- **`anthropic` SDK, not `claude-agent-sdk`** in prod (100 MB and wants Node, for an
  agent loop we do not use). `claude-agent-sdk` is dev-extra only.
- **Dedupe rungs 1/2/4 ship; the vector rung is gated off** behind config. `sqlite-vec`
  and `company_vectors` exist from day one so enabling it is never a migration.
- **Discord feedback needs a gateway bot** (Phase 8). Webhooks are write-only and
  cannot read reactions; `dispatch_log.discord_message_id` exists for the join.
- **One fetch per path we ask for, per domain per 24 h**, >= 3 s apart. The spec's
  "<=2/day" contradicted its own 5-path fetch list; 6 then contradicted the 9-path list
  it grew into, and `/about`, `/team` and `/legal` were never once requested as a
  result. **The budget is the length of the list** (9 today) and a test asserts it, so
  the two cannot drift a third time. The lines that make this a self-published lookup
  rather than a scan are the ones underneath and they do not move: a fixed list of
  conventional paths on the company's own site, >= 3 s apart, robots honoured, no
  authentication, once per rolling 24 h.
- **`T0_INBOUND`** added to the trigger taxonomy so inbound mail becomes a real Lead.

## Where things are

```
config/*.yaml   behaviour - edit these, not code       prompts/        all LLM prompts
db/migrations/  schema source of truth                 db/schema.sql   generated, do not edit
src/cindraleads/  pipeline                             docs/RUNBOOK.md what to do at 3am
scripts/        instruments: render the real thing     tests/          unit, integration, chaos
```

**Not built, and listed here because this map used to claim they were:** `tests/golden/`
and `mcp_servers/`. The map is the first thing anyone reads to orient, and it pointed at
two directories that do not exist -- one of them backing a testing rule below that
therefore could not be followed, and was not, when `outreach_angle.md` changed on
2026-09-22. `test_every_path_in_the_file_map_exists` is the check; it reads this block.

## Testing rules

- **A prompt change is guarded structurally, not by output fixtures.** There are no
  golden fixtures. What exists: the placeholder check in both directions
  (`test_the_prompt_asks_for_nothing_the_scorer_does_not_supply`, read out of the source
  with `ast`), the single-call-site check (`test_nothing_else_builds_the_outreach_prompt_itself`),
  the prompt-against-config checks (`test_the_prompt_does_not_forbid_what_the_offer_text_contains`,
  `test_the_prompt_requires_the_price_the_dispatcher_checks_for`), the overstatement ban
  on `proof`, and the rule that every optional free-text field in `CompanyExtraction` is
  named in its prompt. **None of them looks at what a real model returns** -- that is the
  Phase 3 accuracy gate, still unmeasured. Render the change with
  `scripts/preview_angle.py` and `scripts/preview_card.py` before shipping it; every
  prose defect this project has shipped was visible there and invisible in the code.
- Every rule in the compliance section gets its own test. CI fails on a missing one.
- The durability drill (`make gate`) spawns real processes and sends real SIGKILLs.
  If you make it pass by weakening it, you have deleted the reason the queue exists.

## Current state

**Phases 0-6 code complete.** The pipeline produces Tier A leads end to end.

The pipeline runs end to end: `Scout -> Harvester -> Extractor -> Resolver -> Enricher
-> Scorer -> Dispatcher`, six durable job kinds driven by one async worker loop. Every stage is two-phase --
`prepare()` does network I/O outside any transaction, `commit()` writes inside the one
that also enqueues follow-on jobs and completes the current job. A stage that fails,
by returning `ok=False` or by raising, rolls its own writes back.

Two rules are enforced mechanically rather than trusted:
- A snippet that does not literally appear in the fetched page is dropped, and a
  candidate with no surviving snippet keeps no trigger claims.
- The Extractor holds an LLM and a fetcher and nothing else, so a successful prompt
  injection can only produce a wrong extraction. The regex tripwire in `injection.py`
  is a detection signal, not the defence.

**Phase 0 complete.** Models, store, durable queue, structlog + redaction, CLI skeleton, CI.

**Phase 1 measured on the Pi, gate passing on a 3-page sample.** See
`docs/BENCHMARKS.md` (generated, never hand-edited). Measured 2026-08-15:

| | qwen3:4b-instruct on Pi 5 |
| --- | --- |
| Schema validity | **100%** (gate is >= 95%) |
| Prefill | 42.2 tok/s |
| **Decode** | **3.7 tok/s** ← the binding constraint |
| p50 page | 64 s |
| Peak temp | 79.6 C, no active throttle |
| Cold model load | ~32 s off microSD |

**Decode costs ~11x more per token than prefill.** Every tuning decision follows from
that: output is bounded in the schema (`maxLength`/`maxItems` become grammar rules), and
the prompt budget is 1500 chars because 4000 cost 150 s/page against 64 s.

**`maxLength` bounds characters; `max_tokens` bounds tokens; the two are only the same
number in English.** Verified directly -- a field bounded at 20 returned exactly 20
characters, cut mid-phrase, so the grammar does hold. What it does not do is keep the
model inside the *budget*: a 400-character `bengali_angle` is legal grammar worth ~1200
tokens, and against a 400-token budget the decode ran out inside a string the grammar
was still happy with. JSON EOF, whole object lost, `EOF while parsing a string at line 3
column 908` -- a byte column, which is how 300 Bengali characters reads as 908.

**A bound and a budget are one decision made in two files, and nothing at runtime checks
they agree.** `test_the_bengali_bound_is_the_one_the_budget_was_sized_for` is that check.
A ceiling is also not a cost -- decode stops at the stop token -- so sizing `max_tokens`
tightly to the bound saves nothing and converts a long answer into a lost one.

Two numbers that are latency-tuned against a *schema-validity* gate and must be re-tuned
in Phase 3 against *field accuracy*: `textextract.extract_text(max_chars=1500)` and the
`CompanyExtraction` field bounds. A short budget drops footers, which is where headcount
and location live.

**Phase 2 gate passed on the Pi (2026-08-15).** 21 discovery queries, 151 extract jobs,
and a repeat run at zero network calls (`skipped_cached=10`, free plans dropped to 0).
Three defects were found doing it, all of which made a broken run *look* like a passing
one; the tests named after them are the reason they cannot come back.

**Still open before Phase 3 is formally closed — all of it needs the Pi:**

- The three-way accuracy gate (PLAN.md 2.11): schema validity >= 98%, critical fields
  >= 90%, soft fields >= 70%. Nothing has been measured against a real model yet;
  every extract test here uses a stub backend and asserts pipeline judgement, not
  extraction quality.
- Re-tune `PROMPT_CHAR_BUDGET` and the `CompanyExtraction` bounds against field
  accuracy rather than latency.
- Duplicate rate < 2% on real data using rungs 1/2/4.
- Phase 1's full 24-page benchmark (`make bench`, ~26 min).

**Phase 4 done, and it is what made Tier A reachable.** The same company that scored
**52 (Tier C)** before enrichment scores **74 (Tier A)** after, verified end to end over
real HTTP: reachability 0 -> 100 from a contact on the company's own page, surface
60 -> 75 from a published DMARC gap. `reachability` is 15% of the score and `surface`
another 10%; before the Enricher both were structurally zero and no lead could clear the
threshold no matter how good it was.

Enrichment is passive throughout: CT logs, public DNS, RDAP, the company's own pages and
their ATS board's public JSON. `contacts.py` imports no socket library at all, which is
the strongest available form of "never SMTP VRFY/RCPT" -- a test asserts it.

**A thermal pause is a defer in every stage that runs a model, and the Extractor was
missed.** It turned every `SchemaValidationError` into a stage error, so a pause
incremented `attempts` and retried within seconds -- three pauses in one minute
dead-lettered 11 candidates that had never once been shown to the model. Fixed in the
Scorer first; nothing asked whether another stage had the same shape, and it did.

**Fixing the cause does not recover what the bug buried.** Those candidates sat in
`candidates` with status `new` and no live job, invisible to every reconciler --
`enqueue_unenriched` and `enqueue_stale_scores` both start from `companies`, and a
candidate that never extracted never became one. `enqueue_unextracted` is the third
reconciler and the only one that recovers *lost* work rather than late work.

**`cindra maintain` is the only thing in the system that looks backwards.** Every stage
moves work forward and never revisits a row it wrote, so decay, retirement, evidence
reachability and retention all live in one nightly pass (PLAN.md 2.7,
`deploy/systemd/cindraleads-maintenance.*`).

It exists because narrowing `mail_auth_weakness` did not un-write the 95 T8 rows the
loose rule had already produced -- they kept a 60-day decay and kept feeding scores.
**Editing a derived-trigger rule is half a change; the other half is an entry in
`RETIREMENT_RULES` so the pass re-runs it over what the old rule wrote.** Retirement
also has to enqueue its own re-scoring: `enqueue_stale_scores` reconciles on
`MAX(observed_at) > lead.last_updated_at`, and retiring a trigger moves neither.

Reachability is three-valued on purpose. `evidence.reachable` is 1, 0 or NULL, and a
robots denial, an exhausted domain budget and a timeout all leave NULL. Only a 4xx
(never 401/403/429) sets 0, and a trigger is retired for dead evidence only when every
URL it cites is *known* dead.

**Still unmeasured: extraction accuracy.** Every extract test uses a stub model. Nothing
has been checked against a real one, so `employee_band` and `display_name` correctness
are unknown. That is the Phase 3 gate (PLAN.md 2.11) and needs ~50 hand-labelled pages.

**Phase 7 code complete; the 72 h unattended run is not yet done.** Two long-running
units (`worker`, `health`) and four timers (`harvest`, `reconcile`, `digest`,
`maintenance`), installed by `./deploy/install_pi.sh --install-units`. `docs/RUNBOOK.md`
is the 3am document.

**Timers only ever enqueue; the worker drains.** A timer that also drained would race
the worker for the same jobs and load a second copy of the model on a box sized for two.
That is why `cindra reconcile` exists separately from `cindra pipeline`.

Three things that shape the rest of Phase 7:

- **Metrics are computed from SQLite at scrape time, never accumulated in process
  memory.** Harvest, digest and maintenance are short-lived processes; an in-process
  counter would die with each one and a scrape would report whatever the last process
  to exit had done. `prometheus_client` is deliberately unused -- the text format is a
  dozen lines, and a metrics endpoint that fails to start on a missing optional extra
  is worse than none.
- **A count that only climbs cannot answer a present-tense question.** `dead_letter`
  is append-only and nothing purges it, so the all-time total held `/healthz` at
  degraded indefinitely over four jobs buried by two bugs that were already fixed --
  the pre-0006 attempt accounting and the watchdog crash loop. `/healthz` now grades
  `dead_letter_recent` (24 h) and reports the total alongside it; `cindra acceptance`
  still grades "no job lost" over the window a human chose. A probe that stays
  degraded after the fault is gone is one you learn to ignore.
- **The health endpoint's whole job is telling *idle* from *stopped*.** Zero ready jobs
  is both a healthy finished system and one whose harvest timer died on Tuesday; the
  job table cannot distinguish them, so `HEARTBEAT_UNITS` does. **A new timer needs an
  entry there or it is a blind spot** -- a test asserts every `*.timer` has one, and it
  caught exactly that when `enrich.timer` was renamed to `reconcile.timer`.
- **Degraded is not failure.** Ollama down, budget spent, SoC hot are all designed-for
  states: `/healthz` returns 200 and only a stuck queue, a dead-letter pile or a silent
  unit gives 503. A probe that failed on heat would restart the worker into the heat.

**Tier C now batches.** `digest_pages` existed and was tested but nothing called it, so
Tier C posted one message per lead. The per-lead stage now sends only A and B; `cindra
digest` reconciles the rest against `dispatch_log` daily, so a missed morning costs a
day's delay and not a day's leads.

**Scoring recalibrated 2026-08-18, measured before and after on 169 real leads.**
Sendable 7 -> 60, hit rate 5% -> 34%, mean score 6.8 -> 31.8, Tier B 0 -> 8. Two
defects, both found by `cindra explain` and neither visible from the tier counts alone:

- `single_source` inspected only the *top* trigger, so 56 of 57 leads corroborated by
  two or more independent sources carried it anyway -- 96% incidence, which is a
  constant offset rather than a discriminator. It now asks whether the *lead* rests on
  one source, counting **sources not URLs** (three pages of a company's own site are
  one party's word for it). Now 50% incidence, and the report confirms **0 of 84**
  corroborated leads still carry it.
- `no_contact` (-25) charged the same fact as the `reachability` component (0-15), so
  one fact cost 40 points of a 100-point scale with a Tier C floor of 40. Removed; the
  gradient carries it alone. `enrichment_ran` went with it, which loses the
  unknown-versus-absent distinction in reachability -- "we looked and found nobody" and
  "we have not looked" both score 0. A real gap, unmade rather than wrong.

**A scoring change is only half done until the corpus is rescored.** Leads carry a
`scoring_version` (config hash + hand-bumped `ARITHMETIC_VERSION`), `enqueue_stale_scores`
treats a mismatch as stale, and the fingerprint is in the dedupe key -- without that the
rescore collides with the job that already ran and the mechanism reports success having
changed nothing. `cindra reconcile --force` exists for the case a job *ran* but achieved
nothing, which no query can detect.

**Prose is prospect-facing and gets guarded twice.** The first Tier B card ever
dispatched read "You published T1_AI_SHIP and T8_HYGIENE_GAP on your public page": the
prompt was handed the raw code and nothing knew what it meant. Every trigger now has a
`means` phrase in `scoring.yaml` (outside the fingerprint -- it changes prose, never
numbers), and any `T\d+_[A-Z_]+` surviving into an angle is discarded at generation
*and* withheld at dispatch. The second guard matters because leads scored under an older
build keep their bad angle and nothing re-queues them.

**The decode budget for prose is sized by language, and it is part of the prose
version.** `LeadProse` allows 1080 characters and 400 tokens covered that in English;
Bengali is several tokens per *character* in this tokenizer, so a BD lead ran out
mid-string and produced JSON ending in the middle of a value. Three Tier B cards reached
Discord with a dash where the angle belongs.

Raising the budget was half the change. Nothing could find those three leads again: the
arithmetic had not moved so `scoring_version` matched, no trigger had moved so
`last_updated_at` was current, and the score job had completed successfully -- **a failed
prose call is not a failed score.** `prompt_version` would not have caught it either,
because the fix was a constant in `scorer.py` and that hash covers prompt files.
`prose_version()` now hashes both, the Scorer stamps it on every lead it writes, and
`enqueue_stale_scores` re-queues a lead that is angle-less **and** stamped by an older
build. Both halves are load bearing: without the first it re-decodes angles that are
already fine, and without the second a lead whose prose leaks trigger codes -- discarded
on purpose, and the same prompt will do it again -- asks forever.

**Discovery is weighted by what a hit *proves*, not by what it announces.** The
first corpus reached 148 companies at 82% T1_AI_SHIP -- a tic-tac-toe game, a world
clock, a personal blog -- because unfiltered Show HN sat at weight 95 and the HN
hiring thread at 72. With a 12-plan budget per run the project sources consumed it
before the company sources were reached. The question every template weight now
answers: does a hit here imply payroll or investors? A public ATS board does, a
funding announcement does, an org-owned repo usually does, a Show HN post does not.

`companies.discovered_by` records the template that found a company first (never
overwritten -- a re-sighting does not reassign discovery), and `cindra explain` reports
sendable-per-template. **Before it existed, no query change was checkable.** A weight in
`icp.yaml` is a guess until that table disagrees with it.

**`discovered_by` was NULL for every company ever recorded, and nothing noticed for
days.** The Harvester puts `template_id` on the extract job; the Resolver reads it out
of the *candidate's stored payload* to write the column. The Extractor sat between them
and forwarded neither. Both ends had tests and both passed -- nothing crossed the seam,
which is the only place the bug could live. `cindra explain` reported `(unknown) 201`
and read as "these predate the column" rather than "this never works".

The lesson is the one this project keeps relearning: **a field threaded through three
stages needs a test that drives all three.** Same shape as `digest_pages` and
`extend_lease` -- built, tested in isolation, never actually wired.

`organizations_only` defaults ON for GitHub. `stack_risk_repos` documented "Restricted
to organizations" for weeks while calling an unfiltered search, so every personal
langchain project became a candidate.

**A retry that completes successfully is invisible to everything built to catch a
loop.** A prose failure is not a stage failure -- the lead is scored and stored, the
job returns `ok` and completes -- so `attempts` never increments, `max_attempts` never
applies, nothing dead-letters and `/healthz` reads ok. Fourteen leads were re-decoding
every twenty minutes with no counter anywhere that could say so. `MAX_PROSE_ATTEMPTS`
is the ceiling, carried in the follow-on payload because it is per-attempt state and a
lead re-scored for another reason should start over.

**A thermal pause is charged to its own counter, for the same reason the queue splits
`attempts` from `reclaims`.** Three failed calls say the prompt or the budget is wrong;
three pauses say the box was hot for an hour, which is designed-for. On one counter a
single hot spell spends the whole allowance and the lead is angle-less *permanently* --
silently, because by then `prose_version` matches and `enqueue_stale_scores` is right to
report nothing to do. `MAX_PROSE_PAUSES` is 12, four hours; past that the governor is
not having a spell, it is the steady state.

They were looping because **`_RECOVERABLE` matched a fact about the configuration
rather than about the failure.** "no escalation backend" is appended to every
exhausted-ladder message on a box with no cloud tier, which is this box, always -- so a
deterministic JSON truncation read as transient. A marker present in 100% of cases is a
constant, not a discriminator, exactly like `single_source` at 96% incidence.

**A `git pull` does not change what is running.** The worker and health units are
long-lived Python processes; they keep the modules imported at boot while the new code
sits on disk, draining jobs and reporting healthy. Deploying is
`git pull && cindra db migrate && sudo systemctl daemon-reload && sudo systemctl restart
cindraleads-worker cindraleads-health`.

**A unit change is not deployed by `git pull`, and `daemon-reload` does not rescue it.**
`deploy/systemd/*.service` is a *template*: `install_pi.sh` rewrites the paths and user
and copies the result into `/etc/systemd/system/`. So the live unit is a copy, a pull
never touches it, and a reload faithfully reloads the old one. `TimeoutStopSec=960` was
pulled, reloaded and restarted, and `systemctl show` still reported `3min` through all
three. Deploying a unit change is:

```
./deploy/install_pi.sh --install-units
systemctl show cindraleads-worker -p TimeoutStopUSec   # verify, do not assume
```

Third layer of the same defect: a long-lived worker pins the prompt it imported, systemd
pins the unit it cached, and the installed unit is a copy of a file nobody edits twice.
`source_mtime` catches none of it -- it scans `src/`, `prompts/` and `config/`, and a
`.service` file is in none of them.
`/healthz` reports the gap as `worker:build` -- the worker stamps `source_mtime` on its
heartbeat and health compares it against the newest file on disk. Timers are exempt:
each firing is a fresh process.

**That check scanned `*.py` only, and the two directories this project changes most are
not code.** `config/*.yaml` and `prompts/` are read exactly once, at stage construction
-- `load_prompt` in the Extractor's `__post_init__`, `icp.yaml` in `Scout.from_config`,
`scoring.yaml` for the Scorer's lifetime -- so a long-lived worker pins an edited prompt
exactly as firmly as an edited module. `source_mtime` now covers all three trees,
resolved through `Settings` rather than guessed from `__file__`. **A staleness probe
blind to the file you just edited is worse than none, because it answers confidently.**

**Phase 8 code complete; the loop has no real reactions in it yet.** A gateway bot
(`cindraleads-feedback.service`, optional) turns Discord reactions into `feedback` rows,
`cindra precision-report` measures them, and `cindra critic` argues with the config.

Four things shape it:

- **The join is the whole mechanism.** A reaction carries a message id and nothing else
  -- Discord has never heard of a lead. `dispatch_log.discord_message_id` is the only
  bridge, which is why the Dispatcher POSTs with `?wait=true`. A card sent before that
  column was populated can never be reacted to, and the code says so rather than
  guessing at the most recent lead.
- **The bot and `cindra feedback` share one write path.** They did not at first, and
  the CLI inserted unconditionally: marking a lead `good` then `bad` by hand left both
  rows, and the pessimistic resolution in `precision_report` made the correction
  unreachable rather than authoritative. One verdict per person per *question* --
  `contacted` does not overwrite `good`, because they answer different ones.
- **`OPTIONAL_UNITS` exists so a declined bot is not permanently degraded.** Never
  having run one is normal and reported `ok`; having run it and stopped is degraded and
  never critical, because a probe that 503'd on a Discord outage would restart a worker
  that is working. Nothing that drains the queue may be listed there -- a test asserts
  it.
- **The Critic proposes and applies nothing, checked by content.** A test hashes
  `config/*.yaml` before and after a full run, so a future "just apply the obvious ones"
  flag fails regardless of how it is spelled. The reason is not caution about bugs: a
  scoring change that applied itself would be one nobody read, measured against a corpus
  scored under the rules it just replaced.

**The Critic argued about a penalty that no longer exists.** `penalty_counts` is read
off stored `score_breakdown` rows -- what the build that scored each lead applied, not
what the file says now. `no_contact` was deleted from `scoring.yaml` on 2026-08-18 and
three stale leads still carried it, so the report proposed editing a key that is not in
the file, quoting a point value from history. It even flagged those leads as stale at
the top of its own output and argued from them anyway. **Every penalty rule now checks
the running config first.**

Meanwhile `single_source` -- 52% incidence, holding 47 of 262 leads out of a better
tier, the largest lever in the report -- drew no proposal, because incidence was the
only thing being asked about and 52% is far under `CONSTANT_OFFSET_INCIDENCE`.
`HELD_BACK_SHARE` closes the band, but **only paired with an incidence floor**: "promotes
a tenth of the corpus" alone fires on any penalty applied near a tier boundary, including
one doing exactly its job.

**A hit that is a platform URL implies nothing, whatever the source implies.**
`hn_who_is_hiring` sat at weight 96 as the strongest free company signal and returned 19
hits, 16 platform drops, 0 candidates -- because "Ask HN: Who is hiring" is *one story*
whose URL is news.ycombinator.com, with the companies in its comments. `hn_show_ai`
converts 100 hits into 35 candidates for the opposite reason: a Show HN story carries an
external `url`. The distinction was never the source, it was whether a hit carries a
company's own domain.

**`comments: true` makes a hit a comment**, which is what closed it. The HN permalink
stays the hit URL -- that is what we actually saw, dated and quotable -- and the company
URL inside the comment goes in `raw["homepage"]`, where `extraction_target` already
looks. So the Extractor reads the company's page while the citation points at the
comment; citing acme.io as evidence for "they are hiring" would be a claim their landing
page may not make. A comment naming no domain is skipped, never guessed at. Bounded at
3 threads x 40 comments and **sliced client-side as well as requested** -- a bound the
remote enforces is not a bound, and each accepted comment is ~64 s of decode.

**The mock passed and the mock was wrong.** `hn.algolia.com` is blocked by the dev
session's network policy, so the tests drive a mock encoding the assumed response shape
-- and a mock cannot know the *query* is wrong. Two live calls from the Pi found what
786 green tests could not: `query` is full text, so "Ask HN Who is hiring" was matching
"Who wants to fund DB research?" and "Do you know how much head hunters cost?". **This
template had never once found the thread it is named after**, which is the real reason
it produced nothing; reading comments would have faithfully read the wrong threads.
`tags: story,author_whoishiring` selects the monthly bot post exactly.

**Most links in that thread are an ATS, and an ATS host is worse than useless.**
Measured on the first 10: 7 were `teamtailor.com`, `wellfound.com`, `careerpuck.com`,
`kula.ai`, `applicantstack.com`, `uctalent.io` or `forms.gle`, against 3 real company
domains. Each hosts many companies behind a slug, so
`arborealmanagement.na.teamtailor.com` canonicalizes to `teamtailor.com` and every
company on that ATS would merge onto one bogus row -- rung 1 doing exactly its job to
data that should never have reached it. They are in `PLATFORM_HOSTS` now.

**Algolia has no boolean operator, and five templates had returned zero hits for the
life of the project.** Not zero candidates -- zero *hits*. `query` is typo-tolerant full
text where every word must match, so `raises seed OR "Series A" OR "we raised"` requires
seven tokens in one story and finds nothing, while `Series A` fills a page. `Dhaka
startup` is the one to remember: two tokens, still zero, because both must co-occur. It
is not length, it is requiring several rare terms at once -- **one concept per
template**. SerpAPI and GitHub do support boolean and keep theirs.

That is why the corpus was 79% T1_AI_SHIP + T8_HYGIENE_GAP with the trigger mean pinned
at 35 against the 75 Tier A needs. T2, T3, T4, T6 and T12 could not exist in quantity
because the only free queries that find them matched nothing. It read for weeks as
"discovery is hard" rather than "five queries are malformed".

**Weight decides order; `max_hits` decides share, and share is what a fixed decode
budget rations.** Unfiltered Show HN was 250 hits and 85 candidates over five runs --
more than every other template combined -- while converting 1 of 17 companies into a
sendable lead (6% against a 33% baseline, mean 23.6 against 32.3). Demotion alone never
touched it, because it returns a full page whenever it runs at all.

**`is_barren` needs a minimum sample or it condemns templates nobody measured.** It
flagged a template with one hit across two runs in the same words as one with nineteen,
and the advice attached is "lower the weight or retire it".

**Precision is scoped to dispatched leads; the Critic is not.** `precision_report`
answers "of what we sent, how much was worth sending" and joins through `dispatch_log`
inside a window. The Critic argues about weights, and a verdict typed at the CLI on a
lead that never cleared the floor is exactly the signal it needs -- so it counts every
judged lead. Reporting `judged` from one population while arguing from the other
produced a report claiming nothing was judged directly above a proposal citing eighteen
judged leads.

**Tier A is not an enrichment problem, and `cindra explain` now proves it rather
than arguing it.** The report re-tiers every lead with `reachability` set to a perfect
100. If Tier A is still zero there, contacts cannot reach it -- and at the current means
they cannot: solving the weighted sum for the Tier A floor of 75 needs `trigger >= 81`
against a corpus mean of 35. That is a discovery problem. The counterfactual is printed
directly under the tier table so the next person does not spend a week on the wrong
component, the way this one nearly did.

**A template that produces nothing is invisible to the table built to judge
templates.** `cindra explain`'s yield view groups `companies.discovered_by`, so a query
returning only platform URLs has no row and reads as one never tried. `serpapi_marketplace`
(weight 98) and `serpapi_jobs` (94) were each returning 10 hits, dropping 10 as platform
URLs and producing zero candidates on every run, spending SerpAPI credits hourly. The
Harvester now persists per-run yield to `metrics` and `explain` reports it worst-first,
flagging any template that found hits and converted none. `dropped_platform` itself is
correct -- a LinkedIn URL has no company behind it -- the defect was that nobody could see
how often it fired.

**Most contacts were in the markup, and `extract_text` throws markup away.** The
Enricher found contacts for 23 of 201 companies, so `reachability` -- 15% of the score --
was zero on 173 of 195 leads and ten of them sat 0.8 points under the Tier C floor. The
cause was not that the addresses were absent: a page whose contact is a "Get in touch"
button publishes it in `href="mailto:..."`, and the text extractor keeps only what a
visitor sees. `emails_from_markup` reads the raw body; the obfuscation rule is untouched,
because `hello [at] acme.io` is a request not to be harvested and a `mailto:` link is the
opposite.

The security.txt `Contact:` line is read for the same reason -- we already fetched the
file to decide whether one exists and discarded the body. RFC 9116 makes the field
mandatory, so it is a free address, and the most relevant one available: the mailbox the
company nominated for security correspondence.

**The contact loop exists only to find a contact, and it kept fetching after it had
one.** `site.text` has exactly one consumer -- `extract_contacts` -- so every page after
the first address can only spend budget, and the old loop always ran all four. One
company could burn the whole 6-per-24h allowance that tomorrow's evidence re-check also
needs. Stopping early is what makes room for `/privacy`, `/imprint` and `/impressum`,
which are the highest-yield pages available because they are *legal obligations*: GDPR
Art. 13 requires a controller contact and an Impressum is mandatory in DE/AT/CH, so they
are populated even on sites that publish nothing else.

**security.txt is fetched first, and that is a fix.** It ran after the page loop, so a
domain whose budget ran out mid-loop never got one -- and `security_txt` feeds
`hygiene_gaps`, so an exhausted budget silently cost a *trigger* as well as a contact.

**RDAP is deliberately not a contact source.** Registrant records are redacted post-GDPR
and the abuse contact belongs to the registrar, not the prospect -- presenting it as a
company contact would be wrong rather than merely useless.

**Improving the Enricher is half a change.** `enriched_at` records that we looked, not
what we could see at the time, so none of this reaches the 201 companies already marked
enriched until the 30-day sweep. `cindra reconcile --force` now re-queues enrichment as
well as scoring. Same shape as `RETIREMENT_RULES`.

**An interruption is not a failure, and the queue used to charge them to one counter.**
`attempts` was incremented at *claim* time, so a worker killed mid-job looked exactly
like a stage that raised. Three deploys during a slow LLM call dead-lettered a
`score.company` job that had never once failed -- found by `cindra acceptance` on its
first real run, below `/healthz`'s dead-letter warn threshold of 5 and therefore
invisible until something asked "did this run lose work".

`attempts` now counts stage failures only and is charged in `fail()`; `reclaims`
counts orphaned leases and is charged in `reclaim_expired()`, with its own higher
ceiling. **Every claim still ends in exactly one of done, `attempts+1` or
`reclaims+1`** -- that accounting is why the claim-time increment existed, and it is
preserved rather than dropped. The ceilings differ because the evidence does: three
stage failures say the job is broken, three interruptions say we deployed three times.

**Two deadlines run during a stage and only one of them is ours.** The lease is ours;
the watchdog is systemd's, and it is the one that bites. `WatchdogSec=180` means the
worker must ping every 90 s. The renewal interval was `lease / 3`, which at the unit's
`--lease 600` is 200 s -- so every stage slower than three minutes sat inside
`asyncio.wait` without petting and took SIGABRT at 180. Twelve crash-loop restarts,
presenting as low throughput and worker gaps rather than as arithmetic.
`_renewal_interval` now takes the nearer of the two and halves the watchdog's, because
`Watchdog.pet()` rate-limits itself and waking exactly on the interval lets jitter push
a ping past its own gate.

The renewal loop also writes the heartbeat. The main loop writes it every 60 s and does
not run while a stage does, so a stage slower than `HEARTBEAT_GAP_SECONDS` would be
reported by `cindra acceptance` as a gap -- the signal that means the worker died.

**`extend_lease` shipped in Phase 0, was tested, and nothing ever called it** -- the
same shape as `digest_pages`. The worker now renews the lease and pets the watchdog
while `prepare()` runs, which is what stops a slow stage being reclaimed out from under
itself. That needs a bound or it defeats both mechanisms: a stage wedged in a socket
read would renew forever. `MAX_STAGE_SECONDS` is the line, and past it the stage is
cancelled and the job fails honestly.

**The Phase 7 gate was re-specified 2026-08-19, because the old one asserted a
heatsink.** "`get_throttled` stays `0x0` for 72 h" was already false twenty minutes
after a cold boot -- sticky bits 17/18/19, bits 0/16 clear, so thermal and not power.
It also required that the thermal governor never once act, on a system that has a
thermal governor. Under real load it engaged, `scorer_prose_failed` logged
`will_retry: true`, and the jobs completed later; the old gate failed the run for
exactly that.

`cindra acceptance [--hours 72]` grades what the software controls -- throughput, no
job lost, no silent unit, one build throughout, and **the governor recovered if it
engaged**. Heat is reported and never graded. Two rules in it:

- **A criterion that cannot be evaluated reports `n/a` and does not pass.** A box with
  no sensor must not read as a box that stayed cool, which is how the `0x0` gate would
  have been satisfied by a machine that never measured anything.
- **A gap is never credited to the state that preceded it.** Crediting the interval
  across an outage would report hours of `nominal` for a window in which nothing ran.

It reads the `metrics` table, which the worker writes to every 60 s anyway -- the
heartbeat now carries `thermal_state`, `temp_c` and `throttled_now`. Before that the
governor kept its state in memory and `/healthz` reported only the instant, so "did it
engage over those 72 hours, and did it come back" died with each poll.

**`description` and `industry` were in the extraction schema and nowhere in the prompt,
so the model nulled them 583 times out of 583.** Rule 2 tells it that an unstated field
is null, and a bare `str | None` with no rule and no enum has nothing to go on. The cost
was not two empty columns: `industry` is the text `not_government_or_cni`,
`not_a_competitor` and `not_an_excluded_sector` all match on, so **three compliance rules
have only ever seen `display_name`** -- which is why nyc.gov passed as "New York City
Public Interest Tech". `description` is handed to the prose prompt, so every outreach
angle was written without knowing what the company does.

Invisible to every test, because a stubbed model returns whatever the fixture says. Only
counting the corpus could show it -- `SUM(industry IS NOT NULL)` over `companies`. The
guard is now mechanical: every optional free-text field in `CompanyExtraction` must be
named in `prompts/extract_company.md`. `trigger_codes` and `evidence_snippets` are
exempt and populate fine, because an enum and a self-describing list name carry their
own semantics through the schema.

Naming them was not enough on its own: rule 2 required every field to be "supported by
text that literally appears on the page", and the model obeyed rule 2 over rule 10.
Probed against the real model, it quoted the company's own tagline verbatim into
`evidence_snippets` and returned `description: null` in the same object -- it had the
information and the rules forbade writing it. Rule 2 now carves out the two summary
fields, and a test asserts the carve-out, because re-tightening it would silently empty
both columns with every test still green.

**Two prompt fixes shipped and the next 37 companies came out null as well, which was
neither fix being wrong.** `scripts/probe_extraction.py` settled it: holding the prompt
byte-identical and varying only the grammar, the *shipping* schema fills both fields on
the first attempt. The prompt on disk was correct and the worker was still holding the
one it loaded at boot -- see the `source_mtime` note above, which is the same defect
seen from the other end. **Two hypotheses were argued from the corpus before anything
asked the model; the probe cost three minutes.** Nothing records the bytes a model
returns, so an omitted key and an explicit `null` reach every log as the same `None`,
and they are different defects with different fixes.

**And fixing a prompt does not un-write what the broken one produced.**
`enqueue_stale_extractions` is the fourth reconciler and re-extracts on two predicates,
the pair `prose_version` needed: the company is missing `description` or `industry`,
**and** its extraction is stamped by an older `prompt_version`. Without the first it
re-decodes hundreds of pages that are already fine; without the second a bare login page
that genuinely says nothing asks again forever. Bounded at `DEFAULT_RESTALE_LIMIT` per
pass because the cost is decode -- a whole corpus is hours of inference in the queue a
fresh harvest drains, and a backfill nobody is waiting on must never be what a new lead
waits behind.

**It shipped filtering on `candidates.status = 'extracted'`, which no row that has a
company can ever hold.** The Extractor writes `extracted`; the Resolver overwrites it
with `resolved` in the very next stage, and a `companies` row exists only because the
Resolver ran -- so the filter and the join were mutually exclusive and the query
returned zero rows for every possible database state. `cindra reconcile` said "queued 0
for re-extraction" against 583 null rows and read as *nothing to do*. Its test passed
because the fixture wrote `extracted` next to a company row by hand, a pair the pipeline
cannot produce. **Third time now** -- `discovered_by`'s test hand-wrote the one key the
Harvester never sets, and the HN mock encoded an assumed response shape. The rebuilt
test drives the real Extractor and the real Resolver and fails against the old query.

**A bound per pass is not a bound when something else decides how often a pass runs.**
`reconcile.timer` fires every 30 minutes and 50 re-extracts is ~46 minutes of decode, so
adding 50 a pass outruns the worker by construction -- the backlog grows every half hour
and a freshly harvested lead ends up behind hundreds of backfill jobs, which is the one
thing the limit existed to prevent. It counts jobs still *outstanding* and tops up to
the limit instead. A backfill job is otherwise indistinguishable from a fresh extract --
same kind, same shape -- so it carries a `backfill` flag, and the defer path carries the
flag too or a thermal pause silently frees budget the next pass spends again.

**A publisher is not a platform host, it is worse than one.** A worklist about to be
emailed had lead #9 reading `Shikho · techcrunch.com`, contact `aisha@techcrunch.com`,
evidence a TechCrunch article about a third company's earphones. Every stage worked: the
Extractor read the article and took its *subject* as the company, the Resolver
canonicalized the article URL to the publisher, the Enricher found a real journalist's
address on the publisher's own site. A GitHub repo canonicalizes to something that
resolves to nothing and is dropped downstream; **an article canonicalizes to a live
organization with a working mailbox**, so nothing downstream objects and the card
pitches an assessment to a reporter about a story she wrote. Publishers and wire
services are in `PLATFORM_HOSTS` now.

**The offer slugs leak exactly the way the trigger codes did.** `Offer` is a `Literal`
of four identifiers handed to the prose prompt with nothing that knows what they mean --
where `T1_AI_SHIP` stood before `means` existed. Eight of ten cards read "an AI-LLM
assessment" and the ninth read "I'd like to run an ai_llm_assessment for you": *usually*
is why this is a guard and not a prompt fix. Both guards now match snake_case as well as
`T\d+_[A-Z_]+`, underscores only -- a card saying "watch" or "snapshot" in running
English is fine and matching those words would withhold half the corpus. The pattern is
in `prose_version`, because widening what counts as a leak makes an angle the old build
accepted one this build re-asks for.

**The enterprise veto has never once fired.** `under_employee_ceiling` returns True when
`employee_band` is None -- "silence is not evidence of size" -- and `_icp_component`
scores an unknown band at 55 of 100 for the same reason. Both defaults are right for the
case they were written for. Measured 2026-08-30: **`employee_band` was non-null for 1 of
616 companies**, so both mechanisms have been off for the life of the project and every
company is scored as though it might be 11-50. That is how OpenAI reached the top ten of
a call list at 65 with `disclosure@openai.com` attached.

Unlike `description`, the prompt cannot fix this: a tagline is on the page and a
headcount genuinely is not, and rule 3 forbidding the model from inventing a number is
correct and stays. The Enricher was already fetching the company's public ATS board and
already counting it -- `analyze_postings` reads the postings for hiring triggers and
drops the list. `companies.open_roles` keeps that count as the fact it is, and the band
is derived at read time so a threshold edit re-scores through `scoring_version` rather
than leaving a stale column for `RETIREMENT_RULES` to chase.

**The inference only ever costs points, and that asymmetry is the design.** A wrong
"small" puts an enterprise in front of a human as a Tier A lead, which is the failure
being fixed; a wrong "large" drops a real prospect into the digest, where it is still
read. So only the large bands are inferable and a low count infers nothing -- three open
roles is a five-person startup or a hundred-person company hiring quietly. A stated band
always beats an inferred one.

**A publisher denylist cannot be complete, and the obvious general rule is unsafe.**
One report after the first 25 hosts shipped, the corpus produced `Chaya ·
dhakatribune.com` -- the TechCrunch defect again, in Bangladesh, which is 40% of the
ICP's geography and so the likeliest place for it to recur -- plus `France 24`,
`WeeTracker`, and `linecast · terminaltrove.com`, a *directory* rather than a publisher
and a third shape of the same failure.

The tempting general rule is "the display name does not match the canonical domain".
**`Rover · rtrvr.ai` kills it**: one of the best leads in the corpus, a real company
whose name genuinely does not resemble its domain. A mismatch is a signal worth
quarantining for review, never a veto, and nothing here should auto-reject on it.

The measurement to run before building anything: how many companies have a name that
fails a `name_similarity` check against their own domain, and what share of those are
real. Until that exists the list is the patch and it is known to be losing.

**Adding a host to the list is half a change.** It stops the next candidate and does
nothing about the rows already written: a day after the regional publishers were
blocked, `France 24`, `Chaya`, `WeeTracker` and `linecast · terminaltrove.com` were all
still on the near-miss list and `The Financial Times · ft.com` had joined them.
`suppress_platform_companies` in `cindra maintain` re-runs the rule over what the old
one produced, the same shape as `RETIREMENT_RULES`. It suppresses rather than deletes,
through the table the rest of the system already consults -- the Scout skips a
suppressed domain at plan time, `worklist` joins it live, `is_suppressed` is -100 in the
arithmetic -- so the company row and its evidence survive and the record of what we
believed is kept. **The list will keep growing; what this removes is the manual step
after each addition, which is the one nobody performs twice.**

**Only the Snapshot is free, and for the life of the project every card said otherwise.**
Rule 2 of `outreach_angle.md` read *Write "I'd like to run X for you, free, under a
signed RoE"*, with X substituted blindly from `recommended_offer`. For any company with
T1_AI_SHIP and an AI surface -- 487 of 1201 live triggers -- that is
`ai_llm_assessment`, a BDT 40k-1.5L / $2k-8k engagement. **Every Tier A and B card
offered it at no charge, in writing**, and eight of the first ten on a call list said so
in text a human was about to paste into an email.

The slug reaching the prompt bare was the same defect as `T1_AI_SHIP` before `means`
existed -- and the comment two lines above that call said exactly that while passing
`result.offer` anyway. `scoring.yaml` now carries an `offers` map with a `means` phrase
and a `free` flag, load fails closed on a missing phrase, and a paid phrase still names
the free Snapshot as the small first step so the ask stays tiny without giving the
engagement away. `offers` is outside the fingerprint for the same reason `means` is: it
changes prose, never a number.

**The prose prompt was handed five facts while thirteen sat next to it.** `_facts`
builds name, domain, description, industry, country, employee_band, ai_surface,
subdomain_count, hygiene_gaps, contacts, triggers, evidence and evidence_urls. The
`format()` call passed six. So every card opened "you announced an AI feature" -- true
of half the internet -- while the *verified quote from the company's own page*, the
specific surface they shipped, the concrete DNS gap and the reader's own name were each
one argument away.

Four now reach it. The quotes are the strongest of them and the safest: a snippet only
survives the Extractor if it appears in the fetched page character for character, so a
4B quoting one cannot invent a claim. Prefill is 42 tok/s against 3.7 for decode, so
~100 extra prompt tokens costs ~2 s on an 18 s call -- specificity is nearly free at
this end and it is the whole difference between a mail that is read and one that is not.

`ai_surface` values are identifiers and got a phrase map like `means` and `offers`, the
third time. Unlike `offers` it does **not** fail closed: those come from the model
rather than a `Literal`, so an unknown value is dropped instead of taking the config
down -- vague costs a clause, a slug in a prospect's inbox costs the mail.

**A `{placeholder}` the Scorer does not supply raises inside `prepare()`**, which would
fail every score job in the queue on a stage designed so prose failures are survivable.
A test now asserts the prompt's placeholders and the format kwargs are the same set, in
both directions: the reverse is the quieter half, and it is exactly how four facts sat
unused for a month.

**Every prose defect this project shipped was visible in the prompt text and invisible
in the code.** `T1_AI_SHIP` in a prospect's inbox, `ai_llm_assessment` wrapped in a
hardcoded "free", four assembled facts never passed -- and in the last case the comment
directly above the offending `format()` call described the exact defect it was
committing. `scripts/preview_angle.py <domain>` renders the real prompt from the real
database with no inference and no queue, so "did the fact arrive" is a one-second
question instead of a wait for a score job to reach the front of 770. Read it for what
is *populated*: an empty block is silent in a finished card, which is the whole problem.

**A quote must be something they wrote, and the first rendered prompt proved it was
not.** The Enricher writes evidence rows too, and their snippets are *ours*: "85
certificate names, 20 new in 30d", "no SPF record published", a contact address. Nobody
published those sentences. That certificate line was handed to the model as a verified
quote from Tavus's own page, and a model told to reproduce a quote verbatim writes a
sentence that reads as the result of a scan -- the one promise this project rests on,
breached in prose, on a card meant to be pasted into an email.

`content_sha256` is the discriminator and it was already in the schema: only the
Extractor stamps it, because only the Extractor literal-matched the string against a
page whose bytes it hashed. An empty hash means we composed the sentence. **The preview
found this in one second and no card had shipped yet** -- which is the argument for
rendering a prompt rather than reading the code that builds it.

**Re-reading a page is not the company doing something again.** `observed_at` reaches
the prospect as "you announced an AI feature (today)", so moving it on every
re-observation asserts an act on a date. The re-extraction backfill re-read tavus.io and
turned a four-day-old Sparrow-2 announcement into one made today -- **the same defect as
dating a DNS lookup as though the prospect acted that morning, arriving by a route that
did not exist when that one was fixed.** Caught by the preview, before any card shipped.

The discriminator is the evidence URL, not the code: a company that announces again in
September is genuinely fresh, and the codes are coarse enough that both announcements
share one row. Same URL, same story, whatever the page says today. `decays_at` is pushed
out either way -- the trigger is still true, and freezing that would retire a live fact
for the crime of being re-read. The Enricher's `_trigger` is deliberately left alone:
its triggers are standing facts re-derived from a fresh lookup, and freezing those would
decay away a DMARC gap that is still open.

**The rows already re-dated were written off as unrecoverable before anyone checked the
database, and they were not.** Re-extraction *inserts* evidence rows and never deletes
them, and `trigger_evidence` accumulates -- so the original sighting is still there
under the trigger it belongs to. `restore_first_observation` in `cindra maintain` pulls
`observed_at` back to `MIN(evidence.observed_at)` and is the other half, the same shape
as `RETIREMENT_RULES`. Scoped by `content_sha256` rather than by a list of codes that
would drift: only the Extractor stamps it, and only a page sighting is an event with a
date. It runs before decay, so a trigger pulled back past its own `decays_at` expires in
the same pass.

**Its first dry run reported 838 of 1201 live triggers, which was the query being wrong
rather than the damage being that large.** Extraction and resolution are separate jobs,
so `evidence.observed_at` is always earlier than `triggers.observed_at` by the queue
latency between them, and an unscoped `MIN` fires on nearly every trigger by minutes.
Worse, it would have fought the Resolver nightly: that rule moves the date forward for a
*new* URL, and pulling back to the oldest evidence ever joined would undo it. It now
takes the newest sighting's URL and the earliest time we saw *that* page, and ignores
differences under `REDATE_TOLERANCE_DAYS`. **A repair whose count is dominated by noise
cannot tell you whether it worked.**

**Two deadlines run during a stage, and it happened a second time.** `MAX_STAGE_SECONDS`
is 900 and the worker unit's `TimeoutStopSec` was 180, so systemd stopped waiting five
times sooner than the worker was permitted to take -- any deploy landing during a slow
stage was SIGKILL rather than a shutdown. Measured over 24 h: **3 builds, 1 announced
exit, 2 worker gaps**, and the two missing goodbyes are the two gaps. `no_job_lost`
still passed, because the lease reclaim is exactly what covers this, but the job sat
unclaimed for up to `--lease 600` and charged a reclaim against a ceiling meant for
genuinely broken work. The box being warm or hot 76% of the window is what stretches an
ordinary stage past 180 s in the first place.

Identical in shape to `WatchdogSec` against the lease, and to the prose bound against
its token budget: **one decision made in two files with nothing at runtime checking they
agree.** `test_systemd_waits_longer_than_a_stage_may_run` is that check, and it fails
against the old value.

**`full_name` has one reader and zero writers, and the obvious fix does not work.**
`worklist` reads it, `has_named_contact` is worth +10 of the reachability component,
`persona_for` routes on it, and `_recipient_name` feeds it to the outreach prompt as
`recipient` -- and nothing ever assigns a value. **289 contacts, 0 names**, so every
angle opens cold and that bonus has never fired. Fifth instance of
built-wired-never-connected, after `digest_pages`, `extend_lease`, `open_roles` and
`discovered_by`.

Deriving the name from the local part was tried and **reverted after one measurement**.
The argument was that a separator means the company published first-and-last, so
`sarah.chen@` is structural rather than a guess. Against the real corpus that rule
produced 13 names, of which **seven were role mailboxes wearing a separator** --
`customer-service@`, `cyber.security@`, `analyst-relations@`, `info-us@`,
`security-alert@` -- four were journalists at publishers we suppress, and **two** were a
real person at a real prospect. A 54% false-positive rate, and "Hi Cyber," to the FT is
the same defect as "Hi Jdoe" that the strictness existed to prevent.

It was also backwards. The real names in the corpus are the *bare* tokens the rule
excluded -- `aarik@`, `abu@`, `beni@`, `bon@` -- sitting alongside `dev@`, `demo@`,
`bugs@`, `blog@`, `alerts@`, which are equally bare and not people. No regex separates a
given name from a role word without a name list.

**And the ceiling is not the filter.** 200 of 289 contacts are role mailboxes: this
corpus barely publishes personal addresses, so a perfect rule wins two contacts. Names
need the team page, and a team page needs a fetch and a parser -- not a cleverer regex
on an address. Do not retry the address route.

**A veto is arithmetic, and the veto list was never in the stamp.** `anti_icp` is -100,
so `exclude_sectors` decides whether a lead scores 66 or 0 -- but it lives in `icp.yaml`
and `ScoringConfig.fingerprint()` hashes `scoring.yaml`, so **editing the veto list has
never invalidated a single stored lead.** Found through `schneier.com`: Tier B at 66
with `industry = "security consultancy"`, a sector already on the list, because the lead
was scored before `industry` was populated and nothing could find it afterwards -- the
calibration matched, no trigger had moved, the angle was present.

`calibration_version(scoring, gate)` is now the stamp, computed in **one** function used
by the Scorer that writes it and `enqueue_stale_scores` that compares against it. Two
copies would mark every lead stale on every pass and rescore the corpus forever -- the
same one-decision-in-two-files shape as the prose bound against its budget and
`MAX_STAGE_SECONDS` against `TimeoutStopSec`. `suppressed_domains` is deliberately
excluded: it changes on every `cindra suppress`, and rescoring 780 leads to reject one
domain is the wrong trade when `worklist` joins it live and the Scout checks it at plan
time.

**The publication exclusion is the general rule the host denylist could not be.**
`thenewway.ai` is an AI news blog on its own domain, so `ghost.io` in `PLATFORM_HOSTS`
never saw it; the page says what it is and `industry` finally carries that. Multi-word
terms on purpose -- bare "media" would veto a social-media platform and bare "news" a
news-reader app, both real prospects. The labels came from the corpus rather than
imagination, and extending them is a query:
`SELECT industry, COUNT(*) FROM companies GROUP BY industry ORDER BY 2 DESC`.

That query is also a warning: **`developer tools` is 153 of 482.** `industry` is the
model's loose summary, not a taxonomy, so it is a usable compliance input only for
labels specific enough to mean one thing.

**One writer, three readers, and the third was missed.** `calibration_version` was
introduced so the Scorer that stamps `leads.scoring_version` and `enqueue_stale_scores`
that compares against it could not drift -- and `diagnose()` was still comparing against
`ScoringConfig.fingerprint()`, the arithmetic half. So the moment the gate joined the
stamp, **every lead the new build scored read as stale to the report built to say so**:
`832 of 833 lead(s) were scored by a DIFFERENT calibration`, over a corpus that was
current, telling the operator to wait for a rescore that had already run. The Critic
reads the same field and discounted its own proposals on it.

**832 of 833 is the shape of a constant, not a finding** -- the same tell as
`single_source` at 96% incidence and "no escalation backend" in 100% of exhausted
ladders. A number that high is a claim about the measurement, and it was read as a claim
about the corpus for a week.

`test_a_rescored_corpus_reports_current` used to set the column by hand to the value the
*reader* wanted, so it passed against a broken production path. It now drives the real
Scorer and reads its stamp back, and it fails against the old comparison. Fourth
instance, after `discovered_by`, `enqueue_stale_extractions` and the HN mock: **a test
that supplies the input the code expects proves nothing.**

**Slow is a way of failing, and the fan-out only ever handled the other way.**
`return_exceptions=True` means a source that *raises* costs its own field; a source that
never answers cost the whole company. `prepare()` ran until the worker cancelled it --
`enrich.company: CindraError: stage enrich.company exceeded 900s and was cancelled` --
the job failed, and an attempt was charged against the dead-letter ceiling for a
prospect whose only fault was a slow host. Nothing about that is exotic: six site
fetches at three retries, a 30 s timeout and up to 60 s of backoff each is ~1260 s with
no bug at all. The fan-out now keeps whatever answered inside `ENRICH_DEADLINE_SECONDS`
and reports the rest as failed sources, which is what "one failing source must not fail
the company" was always supposed to mean.

**A ceiling that one code path is not subject to is not a ceiling.** `_backoff` is
capped at `backoff_max_seconds` precisely because there is a length of time past which
we would rather fail a fetch than hold a worker -- and the `Retry-After` branch slept
for whatever the remote asked for, uncapped. Past the ceiling we now stop retrying
rather than retry sooner: the server named a number, and asking again inside it is the
hammering the header exists to prevent. `nan` parses as a float and compares False
against every bound, so `_retry_after` rejects non-finite values before they reach a
sleep that would never end.

`ENRICH_DEADLINE_SECONDS` is derived from `MAX_STAGE_SECONDS`, which moved to `config`
so a stage can bound itself against the same number instead of a copy of it. Fourth
instance of one-decision-in-two-files, after the prose bound against its budget,
`WatchdogSec` against the lease, and `MAX_STAGE_SECONDS` against `TimeoutStopSec`.

**"No evidence, no lead" was enforced at write time and never against the calendar.**
A lead whose every trigger has decayed keeps its tier, its score and its outreach angle
forever, and stays dispatchable -- `worklist`, `cindra digest` and the Dispatcher all
read `FROM leads` and filter on `tier`, and not one of them joins a trigger. So a Tier B
card can invite a human to cite a fact the system no longer claims is current, which is
absolute rule 2 breached by the passage of time.

**Three mechanisms that look like they cover it, and none does.**
`enqueue_stale_scores` joins `triggers` on `active = 1 AND decays_at > now`, so a lead
with no live trigger produces no row -- not stale, *invisible*. Queue one anyway and the
Scorer returns `skipped="no live trigger"` and `commit` returns ok **without touching
the lead**, so the row survives a re-score that reports success. And
`retire_unevidenced_triggers` retires triggers for dead links, never the lead above
them. Every part worked; nothing owned the question.

`retire_unevidenced_leads` in `cindra maintain` is that owner, running last of the
retirements because it asks what is left after decay, supersession and dead links have
each had their say. It retires rather than deletes -- the row and its breakdown survive,
the same choice as `suppress_platform_companies` -- and deliberately does **not** move
`last_updated_at`, so a genuinely new trigger satisfies `MAX(t.observed_at) >
l.last_updated_at` and scores the lead back up. Self-healing, not a one-way door. The
`evidence_expired` marker is written straight into `score_breakdown` and is deliberately
**not** in `scoring.yaml`: the Scorer never computes it, so a config entry would claim an
arithmetic that does not run and would invalidate `calibration_version` for the whole
corpus to store a number nothing reads.

Found at 5 leads, all already REJECT, so nothing had leaked -- **but the mechanism never
looked at the tier.** A defect that is currently harmless by luck is still the defect.

**`dead_letter` is an archive and `cindra status` reports it as a present tense.** Dated
2026-09-15, all 26 rows: **11 on one day (2026-08-21)** from the thermal pause charged as
an extraction failure, **3 on 2026-08-19** from pre-`extend_lease` lease expiry, and
**12 network failures spread evenly over 31 days** at ~0.4/day. Every bug-caused dead
letter in this system is closed history -- 25 days clean on the first, 27 on the second.
The count only climbs, so it reads as a growing pile of current faults. `/healthz`
already grades `dead_letter_recent`; nothing else does.

**`recent errors` listed jobs that had already recovered.** It selects on
`last_error IS NOT NULL`, and `last_error` survives a successful retry, so the list means
"errored at some point" under a heading that claims "is failing". Two `enrich.company`
rows sat at the top of it reading as a live fault -- both `done`, one of them three weeks
old -- and a full round of diagnosis went into asking whether a bound shipped that
morning was holding. The answer was in the two columns the line did not print. It now
prints the date and the state. Still not filtered to failures: a job that failed twice
and then succeeded is exactly the flakiness worth seeing, it just must not look identical
to one that is still broken.

**A certificate that does not verify is an answer, not a fault.** The Extractor already
treats a 4xx that way -- "it will say the same thing on every retry, so failing the job
would spend three attempts and a dead-letter row establishing that" -- and an expired or
self-signed certificate is the same kind of permanent. It was taking the timeout branch.
Detected on the exception *chain* rather than the message, because httpx raises
`ConnectError` from the underlying `ssl.SSLError` and by the time it reaches a log the
type is gone.

**`no_job_lost` graded a background rate nobody can fix.** An unreachable prospect is not
lost work: the job ran, reached the network, and the host did not answer after every
retry. At ~0.4/day those alone fail a 72 h window, which is exactly the defect that
retired the `get_throttled == 0x0` criterion -- grading something outside the software.
The gate now grades `jobs_lost` and reports the unreachable count beside it.

Two rules hold it honest, and they are the whole reason this is not just a weakened gate:
**the exemption is an allow-list of remote-origin markers, never a deny-list** -- an
unrecognised error still counts as lost, so a new failure mode cannot quietly acquire an
excuse -- and **both numbers are always printed**, because an exemption nobody can see is
a weakened gate, and a rising unreachable count is how a broken uplink *on this end*
would present.

The tempting version was to convert a final-attempt timeout into `skipped` so no
dead-letter row is written at all. **Rejected:** if the timeouts are ever ours, that rule
discards hundreds of real candidates into a `skipped` bucket nobody watches, and the
census looks healthier the worse things get. Keep the row, narrow the claim.

**Throughput passed for the first time on 2026-09-15: 21.0 Tier A+B/day against a
target of 15, 53 dispatched in 24 h.** It had been 0.0/day. What moved it was the
`reconcile --force` re-enrichment reaching the 880 companies whose `enriched_at` recorded
only that we had looked, under the old contact loop -- `reachability` is 15% of the score
and it was structurally zero on 583 of 833 leads.

**Fixing one gate started failing another.** Raising `TimeoutStopSec` to 960 s, so a
deploy landing mid-stage is a shutdown rather than a SIGKILL, means a *clean* stop now
legitimately takes up to 16 minutes -- three times `HEARTBEAT_GAP_SECONDS`, which is 300.
`no_silent_unit` reads every gap as "the worker died on Tuesday and nobody noticed", so a
clean deploy during a slow stage now fails it: **4 clean exits and 2 worker gaps in one
window**, where the earlier note had gaps tracking the *missing* goodbyes exactly.

The discriminator was already in the heartbeat and already being read. `exiting=True` is
the last beat the worker writes before returning, `worker_restarts` counts them -- and
the gap loop never looked at the flag sitting immediately before the gap. **Sixth
instance of built-wired-never-connected**, after `digest_pages`, `extend_lease`,
`open_roles`, `discovered_by` and `full_name`.

`ANNOUNCED_STOP_SECONDS` is derived from `MAX_STAGE_SECONDS`, because what bounds an
honest shutdown is how long the worker is permitted to spend finishing the job it holds.
Bounded rather than waived: a worker that said goodbye and stayed away for an hour is
exactly the outage the criterion exists for, and the goodbye is not a blank cheque.

**`one_build_throughout` failing at 3 builds is the gate working.** It asks whether the
window was unattended, and a window with three deploys in it was not. That one needs a
quiet period, not a code change.

**The free-offer claim has now been got wrong in both directions, and the second one
was mine.**

First: rule 2 of `outreach_angle.md` hardcoded *Write "I'd like to run X for you, free"*
with X substituted blindly from `recommended_offer`, so every company with an AI surface
was offered a $2k-8k assessment at no charge, in writing. Real defect, correctly fixed.

Then the opposite. Reading **only** cindrasec.com's `schema.org makesOffer` block --
which prices the Snapshot at $250-$600 and encodes no free tier -- I declared
`snapshot_free: {free: true}` false, stripped "free" out of all four phrases, called it
"the worst defect this project has shipped", and shipped that to the Pi. **The page says
"first Snapshot free" in fourteen places**: the meta description, the hero CTA, a pill on
the Snapshot card, the assurance strip, an entire Founding Cohort section, the pricing
banner, the FAQ and the billing note ("genuinely free -- no card, no obligation to
continue"). The flag was right all along; only its *precision* was wrong.

`makesOffer` carries list prices. **A cohort promotion is not a list price, and absence
from one machine-readable block is not absence from the business.** The principle -- a
claim about money is checkable or it is not made -- was right. The execution checked one
source, confidently, and that is the same failure this project keeps paying for in a new
costume: the HN mock encoded an assumed response shape, `test_only_the_snapshot_is_free`
encoded the author's memory, and this encoded one `<script type="ld+json">`.

What the corpus actually gets: the *first* Snapshot free, founding cohort, while pilot
slots last, under a signed RoE. `company.yaml` records `first_free` with its condition
and its source alongside the list price, so **when the cohort closes one flag turns it
off in every card in the same deploy**. `test_the_free_flag_is_backed_by_the_site` ties
`scoring.yaml`'s flag to a zero price *or* a free first engagement, in both directions.

**The dispatch guard had to be narrowed in the same commit or the original defect came
back through its own fix.** It asked "is anything free anywhere", which discriminated
perfectly while the answer was no -- and the moment one genuinely free offer existed, a
blanket allowance would let an angle promise a free $2k-8k assessment again. It keys on
the lead's own `recommended_offer` now.

**The card asked a stranger for $250-$8000 on the strength of nothing.** The outreach
prompt described us as "a B2B security studio" and stopped, while two pieces of
third-party-verifiable work sat published on our own site reaching no prospect: a Google
VRP report (authentication bypass on a forgotten subdomain of an acquisition, triaged
P2/S2, decommissioned nine days later) and a measured prompt-injection study (256 trials
per attack, the same technique swinging 4.6x in success by changing only the goal). For
cold outreach from an unknown studio that is the largest single lever available, and at
42 tok/s prefill against 3.7 decode it costs about a second.

`proof` in `company.yaml` is **matched, not generic**, and the match is most of the
value: a company that just shipped an agent gets the injection measurement, a company
with subdomain sprawl gets the finding that *was itself* a forgotten subdomain. Ordered
by the lead's own trigger order so the proof answers the reason the card exists, and
empty when nothing fits -- a proof clause that does not fit reads as a form letter,
which is what the card is trying not to be.

**Every claim is deliberately under-stated, and a test enforces it.** The Photomath
writeup spends its length explaining why the $0 reward was *correct* and why "reachable
through Google" is not "run by Google". A card reading "we found a critical
vulnerability in Google" would contradict our own published analysis, in writing, to a
reader one click away from it. `test_no_proof_claim_overstates_what_the_writeup_says`
bans "critical", "severe", "bounty", "rewarded" and requires the URL to be on our own
site.

**The strongest sentence in the business reached no card at all.** `cindrasec.com/healthcare/`
positions the whole vertical on one credential -- *"security assessment for hospitals,
diagnostic chains, clinics and health-tech, **by a registered nurse turned security
researcher**"* -- and `icp.yaml` has listed healthtech as primary ICP for the life of the
project. No competitor can make that claim, and a healthtech prospect was getting a
generic prompt-injection statistic instead.

`proof` matches on **industry first**, then trigger, then surface, because specificity is
the whole value: a healthtech company that also shipped an agent should hear about the
nurse, not about garak trial counts. `industry` is the model's loose summary rather than
a taxonomy, so the match is substring-against-a-term-list -- usable precisely because
"clinic", "patient" and "diagnostic" mean one thing.

**Rule 5 was a legal boundary paraphrased from memory.** `legal/Rules-of-Engagement.md`
v3.0 says it in one line -- *"Nothing is scanned until both parties sign"* -- and the
prompt carried my wording instead. Same failure mode as the free-offer defect, on a more
serious claim. The RoE's own sentences are in `company.yaml` now. The rule also needed a
carve-out it never had: it forbids implying we scanned *their* systems, and the proof
line describes work published about someone else.

**`test_the_prompt_asks_for_nothing_the_scorer_does_not_supply` restated the code from
the same memory as the code.** Its `supplied` set was a hand-maintained list, so a kwarg
added to `scorer.py` and forgotten there passed silently -- the half of a two-way check
that matters least often and most. It reads the `format()` call out of the source with
`ast` now. Fifth instance of the same lesson, after `discovered_by`,
`enqueue_stale_extractions`, the HN mock and the free-offer flag.

**And the instrument built to catch prose defects had its own copy of the call.**
`scripts/preview_angle.py` duplicated the `format()` kwargs, so the tool whose entire
purpose is rendering the *real* prompt was rendering a different one -- and the moment
`{proof}` was added it stopped rendering at all: `KeyError: 'proof'`, on the first run
after the deploy. The `ast` check written one commit earlier to catch exactly a missing
kwarg parsed only `scorer.py` and saw nothing.

Seventh instance of one decision in two files, and the sharpest: **the duplicate was
inside the detector.** `Scorer.angle_kwargs` is now the only place those keys are named,
the script calls it, and `test_nothing_else_builds_the_outreach_prompt_itself` walks
`src/` and `scripts/` for any other `_angle_prompt.format(...)` with keywords. Deleted
rather than synchronised -- two call sites that must agree will stop agreeing.

**Resolved: the RoE form's "Free Pilot" is the founding-cohort Snapshot.**
`legal/Rules-of-Engagement.md` lists `☐ Free Pilot ☐ Snapshot ☐ Watch ☐ AI/LLM` and the
homepage explains it -- "we're onboarding a small number of pilot clients at no cost to
build honest, redacted case studies". It needed no new `Offer` literal; it is
`snapshot_free`, which is what the slug said. Flagging it as unresolved was right;
concluding from `makesOffer` that nothing was free was not.

**A lead whose angle is present but *wrong* is invisible to every query in the system.**
The calibration matches, no trigger has moved, and the angle is not blank -- so
`enqueue_stale_scores` is right to report nothing to do, because it only ever re-proses
a lead that has no angle at all. That predicate is correct for automatic reconciliation:
re-decoding an angle that is already fine costs ~18 s each, and a rule that fired on
every wording change would spend the whole queue on cosmetics.

It became a real backlog the day the offer wording changed twice. The corpus now holds
angles written under **three** regimes -- the original free-Snapshot wording, the
paid-only wording that was wrong, and the current one. The middle batch is the awkward
one: it is not a *lie*, so no dispatch guard will ever withhold it; it simply
undersells by omitting a free offer. Nothing asks.

`cindra reconcile --reprose` is the second human override, for the case `--force` does
not reach -- `--force` bypasses the dedupe key, and the problem here is the *predicate*,
not the key. Bounded at `REPROSE_LIMIT` per pass for the same reason
`DEFAULT_RESTALE_LIMIT` is: a whole corpus is hours of decode, and a backfill nobody is
waiting on must never be what a new lead waits behind. The number it prints is what was
queued, not what remains.

Not automatic, and that is the design. **"Some angles are worse than others" is a
judgement about copy that no predicate can make.**

**A repository is the `terminaltrove.com` shape, and `arxiv.org` reached Tier A at 74**
-- the highest-scoring lead in the corpus. `hn_ai_agent` surfaced a paper and the
Extractor read the host it was posted on. Not a publisher writing *about* companies but
a repository hosting other people's work, and it scores well for the same reason a
publisher does: a real organisation, a live site, a working mailbox, and an "AI feature"
on every page. A non-profit run by a university library is also in no ICP this project
has -- the part no trigger could ever have caught. Preprint servers, journals,
`huggingface.co` and `researchgate.net` are in `PLATFORM_HOSTS` now.

**CT certificate count looked like a free enterprise veto and the distribution killed
it.** The proposal was to mirror `inferred_band_from_open_roles` with a large-band
inference from `subdomain_count_ct` -- a public record we already collect, strong at the
extremes, and safe under the same asymmetry (only large bands inferable, a low count
infers nothing). Measured 2026-09-15 across 926 companies:

| certs | companies | sendable |
| --- | --- | --- |
| unknown | 182 | 16 |
| 0-24 | 653 | 60 |
| 25-99 | 64 | 16 |
| 100-299 | 19 | 10 |
| 300-999 | 6 | 0 |
| 1000-4999 | 2 | 1 |
| **5000+** | **0** | **0** |

**The 5000+ band is empty**, on a corpus that unquestionably contains large companies.
An absent bucket is a claim about the measurement before it is a claim about the world --
the same tell as `832 of 833` and `single_source` at 96%. Whatever the cause, a veto
keyed on a signal that is blank for the biggest companies would have been
anti-correlated with what it exists to catch, and would have shipped looking reasonable.

**I then explained the empty bucket with `apple.com` and got the company wrong and the
mechanism half right.** Its actual row:

    apple.com | YouCal - AI Calorie Tracker | productivity software | certs 0

**Not Apple.** An App Store listing canonicalized to the store, the `teamtailor.com`
shape in its purest form -- so the row proved nothing about enterprises, and I had
written a paragraph of confident explanation about a company that was not there.

The truncation mechanism itself turned out to be real, and worse than described.
`defaults.max_bytes` is 900,000, `body` is truncated at it **before** parsing, and one
maintenance pass shows both halves: a fetch logging exactly `bytes: 900000`, and a
crt.sh response for one ordinary company already at 522,908. But the failure does not
leave NULL as I claimed -- `_safe_json` returns None, `growth` returned `(0, 0)`, and
the Enricher wrote that. **A body we could not read was recorded as "this company has
zero subdomains."**

That is the three-valued distinction `evidence.reachable`, `SecurityTxt.present` and
`ThermalWindow.measured` each make, missing from the one field that feeds a size
judgement -- and missing in the direction that matters, because the larger the estate
the likelier the truncation. `growth` returns `None` now; the Enricher's `_subdomains`
already treated None as a failed source, so the column simply stays NULL and nothing
downstream needed changing. **The answer only had to stop being a number.**

Asking for the distribution before picking a threshold cost ten seconds and saved a
shipped mechanism that would silently never have fired. Explaining it without reading
the row cost a paragraph of confident invention in this file.

**`inferred_band_from_open_roles` cannot be tightened either, and the same census says
so.** The proposal was to lower the `40 -> "1000+"` threshold, because `thoughtworks.com`
(~10,000 people) sits at 39 and misses by one role. Measured: 40 already catches
`latitude.so` (40), `supabase.com` (60) and `temporal.io` (71) -- none of which is
within an order of magnitude of 1000. **Open roles measure hiring intensity, not
headcount**, and a funded startup out-posts a consultancy. Lowering the threshold makes
it wrong more often, not less. Left alone, and the asymmetry is why that is survivable:
a wrong "large" only drops a real prospect into the digest, where it is still read.

**The Bengali site checked out, and checking it was the point.** `/bn/` is a faithful
translation: **প্রথম Snapshot ফ্রি**, the same founding-cohort pill, the same four
offers, and the same four prices. Nothing to correct -- which is worth recording,
because the last two times a second source was consulted it disagreed with the config.

What it *did* show is that every card quoted USD. cindrasec.com prices in both and its
currency toggle **defaults to Taka for Bangladesh**, which is 40% of the ICP's
geography. `offer_phrase(offer, country)` returns the Taka phrase for a BD lead --
BDT 15,000-25,000, 5,000-12,000/mo, 40,000-1,50,000, 7,000-15,000, straight from the
site.

`means_bd` is optional and falls back to English rather than failing closed, unlike
`means` itself: a missing translation should cost a card its currency, not take the
config down -- the same call as `surfaces` against `offers`. `snapshot_free` is the live
case, free and so carrying no price at all.

The currency follows the **country, not the language**. `bengali_angle` is written for
BD leads only, but the offer line feeds the English angle too, and a human emailing a
Dhaka company sends one message rather than two.

**`lwn.net` arrived through the evidence resampler, not the near-miss list.** A
maintenance pass fetched `lwn.net/Articles/924577/` as company evidence -- the publisher
shape again, by a route nothing was watching. Worth remembering that
`suppress_platform_companies` and `cindra explain`'s near-miss table both read the
*lead* side; a host can sit in `evidence` for a long time before it becomes a company.

**`country` is NULL for 827 of 908 companies -- 91% -- and three prose mechanisms are
gated on it.** `bengali_angle` is requested only when the country is BD,
`_prose_budget` grants the larger Bengali decode on the same condition, and
`offer_phrase` quotes Taka on it. **A Bangladeshi company on a `.com.bd` domain was
getting an English-only card**: the local-trust wedge switched off for exactly the
companies it exists for.

The extraction rule is not the bug. Rule 6 says `country` only "when the page names a
location", almost no landing page does, and a 4B asked to guess one invents it -- the
stray `EU`, `NU` and `N` values already in the column show what unguarded free text
produces. Same shape as `employee_band` at 1 of 616: the information is genuinely not on
the page.

**The domain says it, and the Scorer already trusted the domain.** `_icp_component`
awards `local_bonus` on `local_tlds` OR `country in {BD, LK, NP, PK}` -- so a `.com.bd`
suffix was good enough to score as local and not good enough to choose the prospect's
language. One decision made in two places with the prose half left empty, and
`test_the_local_tlds_that_score_as_local_can_also_be_named` is the check that they
agree.

`country_from_domain` fills a null and never overrides a stated value, derived at read
time so editing the map re-scores through `scoring_version` -- the `band_from_open_roles`
shape exactly. Only unambiguous ccTLDs: `.io` and `.ai` are deliberately absent, because
inferring British Indian Ocean Territory from a generic suffix would quote the wrong
currency at a real prospect.

**Worth noting how thin the Taka work was without this.** Shipped one commit earlier, it
reached BD companies recommended a *paid* offer -- and of 9 BD companies, the one
sendable lead drew `snapshot_free`, whose Taka and English phrases are identical because
it is free and carries no price. The feature was correct and touched nothing. **A
feature keyed on a column is worth exactly what the column is populated with**, and this
project has now paid that four times: `employee_band`, `description`, `full_name`,
`country`.

**A test dated by a literal fails on a day nobody changed anything.**
`test_crtsh_growth_separates_recent_from_total` pinned `2026-08-10` as "recent" against
a 30-day window; it was true the week it was written and quietly stopped being true a
month later. The timestamp is relative now. A test that fails without a cause is how a
suite gets ignored.

**Discovery is eight-fourteenths Hacker News, and HN is an American forum.** 15 South
Asian companies in 908 -- 1.6% against `icp.yaml`'s `bd_south_asia: 0.4`, a 25x gap --
fed by exactly one template, `hn_south_asia`, a full-text search for "Bangladesh" that
mostly returns *articles about* Bangladesh whose publishers (`dhakatribune.com`,
`thedailystar.net`, `prothomalo.com`) are correctly in `PLATFORM_HOSTS`. That block was
right and it removed most of what the template was finding.

`github_orgs` is the free alternative and it asks a different question from every other
template in the file. The others ask "what happened recently"; this asks "who is
*there*", because the measured problem is not that South Asian companies lack triggers,
it is that they are not in the corpus for a trigger to attach to. GitHub's **users**
endpoint has both qualifiers repo search lacks -- `type:org` and `location:` -- so the
"is this a company" filter that costs `search_repos` a post-fetch filter is free in the
query. The org page is the hit URL and the company's site goes in `raw["homepage"]`,
the same split as the HN comment expansion and for the same reason: cite what you read.
An org with no website is skipped, never guessed at.

**Be honest about what a hit proves here: less than most.** An org account with a site
is a team, not a payroll -- an OSS collective and a university lab both qualify -- and
T12_LOCAL is the weakest trigger in the taxonomy. The value is the doorway: the
Extractor then reads the company's own homepage and the Enricher runs against their real
domain, which is where a T1 or a DMARC gap is actually found. Weights 70 and 62 are
guesses, and `cindra explain`'s yield row is what settles them.

**Measured 2026-09-19, one day in: it works, and the predicted failure is real at 38%.**
29 companies against `hn_south_asia`'s 6 for the life of the project, and the hits are
the best-converting in the file -- 18 hits to 15-16 candidates, ~85%, against 33% for
`hn_ai_agent` and 2% for `hn_south_asia`. That ratio is the whole thesis restated: an
org with a website *is* a company domain, so almost nothing is dropped as a platform URL.
The corpus finally contains SSLCOMMERZ, Brain Station 23, Vivasoft, Themeum, Technext --
real Bangladeshi software companies, not a tic-tac-toe game from Show HN.

And ~11 of the 29 are not prospects: two universities, a foundation, a student rover
team at BRAC, and five individual educators' personal brands. **The note above predicted
exactly this and it should be read as a warning that came true, not as one that was
heeded** -- shipping the template with the risk written down did not stop the risk.

`not_academic` closes the university half, suffix-first for the same reason
`not_government_or_cni` is: `iutoic-dhaka.edu` arrived as "Department of Computer Science
and Engineering", which contains no word any rule looks for. **The nonprofit half is
deliberately left open.** Bare "foundation" would veto a "Foundation Health", which is
primary ICP -- the trap that killed bare "media" in the publication list and the
name-does-not-match-domain rule that `Rover · rtrvr.ai` killed. A rule that cannot be
made safe is left unwritten, and `test_the_nonprofits_the_academic_rule_deliberately_misses`
records the gap so the next person does not think it is closed.

**Two data-quality findings from the same 29 rows, neither of them a rule.**
`templatecookie.com` has `display_name` "LAUTANTOTO" -- an Indonesian gambling brand on a
Bangladeshi template company's domain, so the site is spammed or parked, and a card would
open by addressing them as a casino. And `hasinhayder.com` came out as
"লার্ন উইথ হাসিন হাFRINGদার", with "FRING" spliced into the middle of a Bengali name.
Both would reach a prospect's inbox as written. Neither is caught by anything.

**`ComplianceGate.fingerprint` hashed the veto *config* under a docstring promising the
veto *rules*, and adding `not_academic` proved it.** A new rule is worth -100 to every
university in the corpus and moves neither `excluded_sectors` nor `max_employees`, so
`calibration_version` matched, `enqueue_stale_scores` had nothing to do, and
`mbstu.ac.bd` would have kept its score forever. **That is the identical defect this
function was written to fix -- `exclude_sectors` invisible to `scoring.yaml`'s hash --
recurring one level up inside the fix.** Found by reading the docstring against its own
last line, which is the cheapest audit available and had never been done.

`sorted(RULES)` and the suffix/word tuples are in the hash now, because adding `ac.pk`
to `_ACADEMIC_SUFFIXES` is as much a veto change as adding a sector. A change to a rule's
*body* that touches no constant still escapes; that is stated rather than papered over,
because `inspect.getsource` would invalidate 959 leads on a reworded comment and a
staleness signal that cries wolf is one nobody reads.

It is a separate **engine** rather than a parameter on `github_api` because a source id
is a cache namespace: both would key through `GitHubClient.cache_key`, which builds from
the repo-search URL, so an org plan would read a repo plan's cached body. Two
templates rather than one merged query for the same measurement reason -- a merged query
could never report which half worked.

**`GITHUB_TOKEN` was in `.env.example`, in `Settings`, in the redaction list, in two
`auth_env` lines and in `GitHubClient(token=...)`, and no request has ever carried it.**
Every hop of the chain was built except the last, so GitHub search has run at 60
requests an hour for the life of the project -- fine at one request per template, and
not fine at the 21 an org plan spends. Eighth instance of built-wired-never-connected,
after `digest_pages`, `extend_lease`, `open_roles`, `discovered_by`, `full_name`, the
heartbeat `exiting` flag and `_facts`.

`auth_env` alone was a declaration nothing acted on. `auth_scheme: bearer` is the half
that makes the egress attach the header, and `auth_tokens_for` resolves `GITHUB_TOKEN`
to `Settings.github_token` **by convention rather than by a list**, because a list is a
second place to register a source and therefore a second place to forget one. The
credential is handled exactly like `secret_params` -- on the wire, never in the cache
key (a rotated token would orphan every cached document) and never in a log.
`test_every_bearer_source_has_a_settings_field_to_read` drives the real resolver against
the real registry, and a missing token is info and not an error: unauthenticated GitHub
is slower, not broken, which is every dev checkout.

**CI caught the follow-on defect two minutes after the push and nobody read it.** Run
#139, `check (py3.13)` failed and `check (py3.11)` passed, at 21:17 on 2026-09-15. It
was found four days later by a human running `install_pi.sh` on the hardware. The 3.13
matrix entry exists precisely for this and its comment says so; **a guard that fires
into a log nobody opens is not a guard.** Green locally is not green, and the last step
of a push is reading the run it triggered.

The defect itself: three auth tests each opened a `Store` and none closed it. On 3.13 --
what Debian 13 and so the Pi ships, and what 3.11 does not do -- a collected
`sqlite3.Connection` raises `ResourceWarning: unclosed database`, `filterwarnings =
["error"]` promotes it, and pytest charges an unraisable warning to **whichever test is
running when the collector gets to it**. So a passing assertion was reported as the
failing test, in the same shape as `recent errors` listing jobs that had already
recovered: the line named something true and attributed it to the wrong row.

Both rigs are fixtures now, closing in teardown rather than at the end of a test body --
that line does not run when an assertion fails, which would turn one real failure into
two, in different files. `_counting_rig` in `test_enrich.py` had the same latent shape
and was converted with it.

**And "I cannot reproduce it locally" was wrong.** The dev `.venv` is 3.11 and
`/usr/bin/python3.13` was on the same box the whole time; a throwaway `uv venv --python
3.13` reproduced the failure exactly and then proved the fix against it. Asserting the
limitation cost more than testing it would have, which is the `makesOffer` lesson in a
new costume: **check the second source before describing what it must say.**

**There was never a second worker.** `ps` on 2026-09-19 shows one `cindra work`, one
`cindra serve`, one `feedback-bot` -- and `worker_id` is `f"{nodename}:{getpid()}"`,
which is unique only *within a boot*. So `cindrasec-node:1723` and `:55895` are two
process **lifetimes**, which one `systemctl restart` produces, and reading them as two
concurrent processes was never supported by the field. Several rounds of diagnosis went
into hunting a process that did not exist -- the `apple.com` shape again: a confident
explanation built on a row nobody checked.

The reverse is worse and silent: PIDs are small and predictable right after boot, so the
same number genuinely recurs across reboots and two unrelated lifetimes would collapse
into one id. `worker_identity()` puts `/proc/sys/kernel/random/boot_id` between them and
degrades to the old `hostname:pid` when there is none, because a fabricated constant
would claim every lifetime was the same one -- the failure it exists to prevent,
restated as a default. Nothing matches on the value; it is provenance, so the format is
free to say more. It was assembled in two places in `cli.py`, and
`test_nothing_else_assembles_a_worker_identity` is the guard.

**The 43-minute stall is now unrecoverable, and the reason is recorded here as a
standing cost.** journald is volatile on this box and it rebooted on 2026-09-19, so the
window is gone. Three asks for `ps` and `dmesg` produced a clean answer about *today*
and nothing about the day in question. **A diagnostic that only exists at the moment of
asking cannot answer a question about last week** -- which is the argument for
persistent journald, not for asking a fourth time.

**And the box is rebooting uncleanly.** `EXT4-fs (mmcblk0p2): orphan cleanup on readonly
fs` at mount is a dirty filesystem, which is the third such shutdown. No `i/o error` and
no mmc fault in that boot's ring buffer -- but `dmesg` after a reboot covers only the
current boot, so that is 2 h of evidence about the card and not a verdict on it.
`PRAGMA integrity_check` returned `ok` again on 2026-09-19, three unclean shutdowns in.
Still luck rather than design, and the install script's own warning names the reason:
SQLite WAL on microSD is the documented corruption path.

**`install_pi.sh --install-units` did not deploy a unit change either, which is the
third layer of one defect.** `enable --now` starts a *stopped* unit and does nothing to a
running one -- so on every box past the first install the script copied new units,
reloaded them, printed `units installed and enabled`, and left the worker holding the
code and the unit config it started with. The two layers already recorded above are that
a `git pull` does not change what is running and that `daemon-reload` does not rescue a
unit change; **nobody asked whether the script written to fix that fixed it.** `enable`
for boot persistence and `restart` to pick it up, which is safe because `TimeoutStopSec`
is 960 s and a stage in flight finishes and writes its `exiting` heartbeat. Timers keep
`--now`: each firing is a fresh process, so there is no long-lived import to invalidate.

`test_installing_units_restarts_the_long_lived_ones` reads the script text, for the same
reason `test_systemd_waits_longer_than_a_stage_may_run` reads the unit file rather than
restating its number.

**`/healthz`'s `worker:build` is what makes this self-reporting.** The worker stamps
`source_mtime` on its heartbeat and health compares it against the newest file across
`src/`, `prompts/` and `config/`, so a pull without a restart is visible rather than
inferred. That probe was built for exactly this and is the first thing to read after a
deploy -- the question "is the running process this build" has an endpoint, and it had
been answered by argument three times running.

**The 72 h unattended run is not achievable on this grid, and the gate was measuring
the grid.** Heartbeat coverage per day, read 2026-09-19: `09-19` 6.6 h, `09-16` 23.4 h,
`09-15` 26.9 h, `09-14` 13.8 h — and **17 and 18 September have no rows at all.** Load
shedding, plus the unclean shutdowns already recorded. So a 72 h window covered 12.5 h
of running, and two criteria graded the electricity supply rather than the software:

- `no_silent_unit` counted the outage as a worker gap. A power cut has no `exiting`
  beat, so it read as "the worker died on Tuesday" — a failure no code change can fix,
  which is exactly why `get_throttled == 0x0` was retired and why an unreachable
  prospect was taken out of `no_job_lost`.
- `throughput` divided by wall-clock: 0.7/day for a worker that was managing ~11.5 per
  hour-of-running. **A rate whose denominator is mostly darkness is not a rate.**

**The discriminator was already in the heartbeat again — for the third time.** `worker_id`
carries the boot token as of `worker_identity()`, so a gap the machine rebooted across
is one it was switched off for. Same shape as `exiting=True` sitting unread immediately
before a gap, and as `_facts` building thirteen values while six were passed.

Both exemptions follow the `no_job_lost` discipline exactly: **positive evidence, never
absence of it** — the boot token must be known on *both* sides and different, so a beat
predating the token (None) buys no alibi and a worker that genuinely died while the box
stayed up still fails — and **both numbers are always printed**, the rate beside the
hours it was measured over, because an exemption nobody can see is a weakened gate and
hours lost to power is the number that argues for a UPS rather than for a code change.

`MIN_THROUGHPUT_HOURS` is 6: below that the criterion reports `n/a` and does **not**
pass. One lucky dispatch in a one-hour window is 24/day, so without a floor a run could
prove throughput by being too short to measure it. Short windows are the only ones this
grid allows; short *enough* is still too short, and the report has to say which it was.

**A test asserted the box was cool, on the project that retired that exact gate.**
`test_healthz_and_metrics_answer_over_http` checked `payload["status"] == "ok"`. Every
other test in that file stubs the governor with `_Governor()`; this one cannot, because
`serve` builds the handler and the handler calls `assess` with no thermal argument -- so
it polled the real SoC. Green on a dev box with no `vcgencmd`, red on the Pi at 78 C,
which is the *designed* state. Second test here to encode the dev machine, after the one
that pinned a literal date, and the same family as the 3.13 `ResourceWarning`: **green
locally is a claim about the laptop.**

It now asserts what it is for -- the server binds, answers over real HTTP, and every
check *we* control is `ok` -- while `thermal` and `disk` are named as the machine's.
Verified by forcing a hot governor and re-running: the old assertion fails, the new one
passes, and all ten controllable checks stay green.

**`install_pi.sh` aborted before installing units twice, silently both times.** `set -e`
exits in the middle of a hundred lines of output and the systemd block is near the
bottom, so a failing `make gate` ends the run before the one step the flag exists for --
and both times that read as "the install finished with a test failure" rather than "the
install did not happen". An `ERR` trap now names what did not run. `ERR` and not `EXIT`,
because the units block sets its own `EXIT` trap for a temp dir and a second one would
silently replace it.

**The first real call list, read card by card before sending: 7 problems in 10.** The
guardrails held -- no trigger code, no offer slug, no invented quote, the free-Snapshot
wording correct on every card -- and the *content* is where it went wrong. Worth
recording as the answer to "are we ready to send": the things built to stop us saying
something forbidden work; nothing had yet checked whether we were saying something true.

- **Findcheap cited `chromewebstore.google.com/detail/findcheap/...`** as proof of what
  findcheap.ai announced. `_top_trigger` took whichever evidence row the join returned
  and `PLATFORM_HOSTS` is applied when a *company* is canonicalized, nowhere near an
  evidence URL. **The join has no ORDER BY and SQLite walks it by `evidence_id`**, which
  is a random hex, so the cited URL is a coin flip per company -- which is why it hit
  production and not the first version of the test. Own domain first, then any
  non-platform URL, and a platform link only when it is all we hold, shown rather than
  blanked so the operator can see the proof is weak.
- **Matcha's `why:` says T3_HIRING_SEC and its angle describes a mail-auth gap.**
  `_top_trigger` returns the heaviest trigger and the model opened with a different one,
  so the URL printed beside the text does not support the text. Not yet fixed.
- **Findcheap's angle says "announced an AI feature today"** on a Chrome Web Store
  listing -- the re-dating shape again, by a route `restore_first_observation` scopes
  out (it keys on `content_sha256`, and this evidence is not a page sighting we hashed).
- **Pamir opens "Pamir announced an AI feature 10 days ago; you published..."** -- third
  person then second in one sentence.
- **Pamir and Vigilator both list three triggers**, against a prompt that says at most
  one because "a list of three reads as a report".
- **Tavus, the top lead at 85, still has an empty `description`** -- so the strongest
  card in the corpus is written without knowing what the company does, after both the
  prompt fix and the re-extraction backfill.
- **ThunderPhone's best contact is `legal@`**, which `_best_contact` ranks on status
  and never on what the local part implies.

**Preferring their own page was half the fix, and the next call list said so.**
Findcheap still cited the Chrome Web Store after the change, because that *is* the only
evidence its T1 trigger holds -- the intended behaviour, chosen so a weakly-evidenced
trigger is visible rather than blanked. Except nothing made it visible: an unmarked
store listing renders exactly like the company's own announcement. The card now says
`[!] not their page -- verify before sending`, and a second test asserts the marker is
absent when the URL *is* theirs, because a warning on every card is one nobody reads.

**Every card opens with the weakest trigger it has, and the cause is structural.** The
prompt says "the first one is the reason to write" and the list is ordered by scoring
weight -- so T1_AI_SHIP at 30 always leads, and T1_AI_SHIP is "you announced an AI
feature", which this file already calls true of half the internet. Both previews read in
detail show the same burial:

- **Tavus** carries a funding round from *3 days ago* under an AI feature from 3 weeks
  ago, and the card never mentions the funding.
- **Traccia** carries T10_VENDOR_PRESSURE -- *a customer asked them for a pentest
  report*, the highest-intent signal in the taxonomy -- and the card leads with the AI
  feature and a DMARC gap instead.

**Weight answers "how much is this lead worth"; an opening line needs "what does this
prospect already know they need".** Those are different questions and one ordering is
serving both. Not changed here: re-ordering what the prompt sees invalidates prose for
the whole corpus through `prose_version`, and picking the opener is a judgement about
copy -- but the current order is a *default nobody chose*, not a decision.

**`description` was empty on both companies previewed** -- Tavus at 85 and Traccia at 67
-- after the prompt fix and the re-extraction backfill. Two of two is a sample, not a
proof, but it is the second time this column has been declared fixed.

**And one quote handed to the model was scraped UI chrome**: Traccia's second verified
snippet is `"Unified Agent Registry traccia · governance console $ traccia agents list
142 agents · 3 environments Customer Support ·"`. It passed the literal-match rule
because it genuinely appears on the page -- the rule proves *we did not invent it*, and
was never a claim that it reads like a sentence a human wrote.

**The Bengali angle is not fit to send, and no guard fixes the reason.** Read as a
Bengali speaker rather than as JSON, the dispatched cards are machine-translation
garbage in the one language whose whole purpose is sounding local:

- `স্বাধীন রো ই সঙ্গে` -- "RoE" transliterated phonetically as *ro-i*, meaningless.
- `এই আই` and `এই-এলএম` -- "AI" and "AI-LLM" spelled out letter by letter.
- `এটি আপনার জন্য মুক্ত হবে` -- **মুক্ত means *liberated*, not *free of charge*.** The
  word for that is বিনামূল্যে. The free-offer claim, which two commits have now been
  spent getting exactly right in English, is simply wrong in Bengali.
- `যার গুরুত্ব বিভক্ত হয়েছে` for "with gaps in it" -- not a sentence anyone would write.

**This is a capability limit, not a bug.** A 4B writing marketing Bengali produces text
that reads as foreign to a native speaker, which is the precise opposite of the
local-trust wedge `T12_LOCAL` and Taka pricing exist to build. `PROSE_MAX_TOKENS_BENGALI`
is about *length*; nothing in this project has ever checked the Bengali for *quality*,
and every test of it asserts a stub. **Do not send a Bengali card until a native reader
has approved the wording** -- and the honest fix is a human-written template with slots,
not a bigger budget.

**Two things in those cards were mechanical, and are now guarded.**
`shovels.ai` ended in twenty-odd dandas -- `। । । । ।` -- a 4B degenerating into
repetition at the end of a decode rather than truncating, so no token budget touches it.
And `moza · jigjoy.ai` opened *"You announced an AI feature today; you published code
using an LLM agent framework today"* on a card whose own trigger list reads **16d ago**:
the model invented a date the prompt had supplied correctly, and the card contradicts
itself where the reader can see it.

The prompt already forbids both. It says "Where there is no time, do not invent one ...
'today' would be wrong", and it says so because this had happened before. **A rule in the
prompt is a preference; a rule in the code is a rule** -- the same conclusion `means`,
the offer slugs and the free-offer flag each reached by the same route. Both guards are
in `prose_version`, because widening what counts as unusable makes an angle the old
build accepted one this build must re-ask for.

The recency guard counts **dated triggers only**: a derived trigger is a standing fact
re-derived from a fresh lookup and carries no date, so it can neither support a "today"
nor refute one, and counting it would discard an angle for disagreeing with a claim
nothing made.

**The denylist gained four hosts in one session and one maintenance pass found five
more shapes it does not cover.** `phoronix.com` and `theconversation.com` (publishers --
the latter fetched as company evidence for an article about *Star Trek*),
`reactorcore.itch.io` (a game host), `blog.lukesalamone.com` (a personal blog) and
`bollywoodle.app` (a Bollywood guessing game). Every host added this session was added
*after* a card had already been dispatched.

`scripts/name_mismatch.py` is the measurement this file has asked for for weeks and that
four list edits in one session were spent avoiding. It buckets the corpus by
`name_similarity(display_name, domain-stem)` and prints the **sendable count per band**,
because that is the question -- a band that is mostly junk is worth quarantining for
review, and a band holding real leads is not. It rejects nothing.

**Measured 2026-09-19 over 1029 companies, and the answer is no.** The rule this file
has been circling for weeks does not work:

| band | companies | sendable | share |
| --- | --- | --- | --- |
| 0-29 shares almost nothing | 98 | 28 | **29%** |
| 30-49 faint | 52 | 20 | 38% |
| 50-69 partial | 74 | 24 | 32% |
| 70-100 clearly the same name | 805 | 309 | 38% |

**The bands barely differ, and the worst one is 29% against a 38% corpus baseline.**
Name-domain similarity is very nearly uncorrelated with lead quality. Quarantining the
bottom band would put **28 real leads** behind manual review to catch some publishers.
Same shape as the CT-certificate veto: the distribution killed a mechanism that would
have shipped looking reasonable, and asking cost ten seconds.

`Rover · rtrvr.ai` scores 60, in the *partial* band. So even the counterexample this
file recorded was aimed at the wrong place -- the hazard at the bottom is **acronyms**
(`Electronic Frontier Foundation` against `eff.org` is 19.4 and perfectly honest), not
Rover. Both the rule and the objection to it were wrong; only the measurement settled it.

**What the run did find, by making a human read 32 rows:**

- **`deepgram · fly.dev` and `Zhin.js · js.org`** -- the *merging* shape, which is worse
  than a publisher. Fly.io's shared app domain and a free-subdomain service for JS
  projects, so every company hosted there collapses onto one row. `teamtailor.com`
  exactly. In `PLATFORM_HOSTS` now, with `apnews.com`.
- **`null · bopbook.com`, industry `null`** -- the literal four-character *string*,
  which is why it passed the `display_name IS NOT NULL AND <> ''` filter. A card would
  greet them as "null". Not yet fixed.
- **Personal domains are their own shape**: `Ablaut · romainflorentz.com`,
  `Sourcery · sameerhimati.com`, `ODYSSEY EXPLORER · georgemasto.com`. Someone's own
  name as the host, which is a person and not a B2B prospect -- and no host list can
  enumerate those.

So the list stays the patch, and the general rule is still unfound. What changed is that
it is now unfound *for a measured reason* rather than an argued one, and the next
proposal has a baseline to beat.

**`PLATFORM_HOSTS` is two lists with two different membership rules, and only one of
them can be finished.** The publisher half has no closed rule -- that is what the
`name_similarity` measurement above just confirmed -- so it grows one dispatched card at
a time and always will. The other half does: **does this host put unrelated
organisations behind a path or a subdomain?** That is answerable for any candidate.

It is also the *dangerous* half. A publisher produces one bogus company row; `pypi.org`
would collapse every Python package's author onto a single one, which is rung 1 doing
its job to data that should never have reached it -- the `teamtailor.com` case this
project already paid for.

That half was half-enumerated: `vercel.app`, `netlify.app`, `github.io`, `herokuapp.com`
and `readthedocs.io` were listed, while `fly.dev`, `js.org`, every package registry and
`doi.org` were not -- and the gaps were arriving through the evidence resampler fetching
`pypi.org/project/altastata` and a DOI that redirected into a Nature paper `nature.com`
was already blocked against. Finished in one pass, with the bound pinned beside it:
`traccia.ai`, `sslcommerz.com`, `brainstation-23.com` and a `.com.bd` domain must still
resolve, because a wrong entry here silently deletes every lead on that host.

**A competitor's blog is a third shape and nothing catches it.**
`ebuildersecurity.se/en/cyber-news/ryde-data-breach-...` was fetched as company evidence:
a Swedish security vendor's news post about somebody else's breach. `not_a_competitor`
reads `industry` and `display_name`, and the extraction describes **Ryde** -- the
breached company -- so the competitor rule never sees a competitor. The TechCrunch defect
pointed at a rival.

**`enqueue_stale_scores` took a `limit` and neither caller passed one.** Ninth instance
of built-wired-never-connected, and this one had its own evidence sitting in the query:
the `ORDER BY` puts genuinely new triggers first, recalibrations behind them and angle
repairs last, which **only means anything with a limit** -- take every row and the order
decides nothing but the sequence in which the whole corpus is queued. The comment above
it states the problem outright ("a config edit makes the whole corpus stale at once, and
at ~18 s a lead that is hours of queue -- long enough that a funding round found this
morning would sit behind it") and then nothing bounded it. `REPROSE_LIMIT` existed for
`--reprose` only, which is the path that needs it least.

It cost a real outage. Adding `not_nonprofit` moved `calibration_version`, one
`reconcile --force` put **2389 score jobs** in front of a worker doing ~13 s a job on a
box powered six hours a day, and every completing enrichment enqueues another -- so
`pending` held at exactly 2947 across two readings while `done` climbed by 61. Four to
seven days in which no newly harvested lead could reach a card.

`DEFAULT_RESCORE_LIMIT` is 50, same number and same reasoning as `DEFAULT_RESTALE_LIMIT`:
at 30-minute timer intervals that is ~100/hour, which the worker keeps up with, and the
ordering means a genuinely new trigger sorts to the front of every pass. The test is on
the **call sites** rather than the function, read out of `cli.py` with `ast`, because the
function was never the part that was broken.

**And `--force` conflates two things that cost differently.** It re-runs the arithmetic
*and* re-decodes the prose, when a compliance-rule change moves only the first. 3100
prose calls at ~18 s to apply a veto that rejects a handful of companies and repair
perhaps fifty angles is the wrong trade, and there is no flag for "re-score without
re-prosing". Recommending `--force` after a veto change was a mistake for that reason,
not because the rescore was unnecessary.

**The queue drained and nothing was lost.** 2026-09-21, two days after
`DEFAULT_RESCORE_LIMIT` shipped: `pending` 2947 -> **28**, `done` +2839, `in_flight` 0,
and **`dead` unchanged at 32** across the whole run. The bound was the fix -- reconcile
had been re-queuing the corpus every 30 minutes faster than the worker could drain it.

**And the cards it produced showed a worse defect than the backlog.**
`CallFirst · callfirst.app` and `Gleamit · gleamit.app`, two unrelated consumer phone
apps, both reached Tier B at 55 with **byte-identical trigger sets**: T10_VENDOR_PRESSURE
0.70, T5_COMPLIANCE 0.70, T8_HYGIENE_GAP 0.80, all "0d ago". Two different companies
cannot honestly produce the same three triggers at the same three confidences.

`extractor.py` explained it in one line: when the model named no trigger, **the
Harvester's `targets` stood in.** `hn_pentest_pressure` searches "SOC 2" and declares
`[T10_VENDOR_PRESSURE, T5_COMPLIANCE]`, so every page it surfaced that the model declined
to label got both -- **the highest-intent trigger in the taxonomy, asserted by a config
row.** A card would have told CallFirst "you have been asked by a customer for a pentest
report" on the strength of a page about blocking social media apps.

**The evidence gate did not catch it, and the reason generalises.** `trigger_codes =
claimed if evidence_ids else []` asks whether *any* snippet verified, never whether a
snippet supports *this* trigger -- evidence and claims are two lists joined many-to-many,
so the literal-match rule proves only that the quote is real. For a model-named trigger
that is tolerable: it read the page and named both. For a fallback **nothing read the
page at all**, so the one check standing between a template's intent and a claim about a
stranger was structurally incapable of noticing.

The fallback is gone. A page the model cannot label now has no trigger and the lead is
dropped by "no evidence, no lead" -- the correct outcome, and what the fallback was
quietly preventing. `0.7` confidence is hardcoded in the Resolver for every trigger, so
the matching `0.70`s were a constant, not a coincidence: **the same tell as `832 of 833`
and `single_source` at 96%, this time visible on the face of a card.**

**A test dated by a literal failed again, for the third time, and not from this change.**
`test_re_reading_a_page_does_not_re_date_what_the_company_did` pinned `decays_at =
2026-09-20` as "comfortably in the future"; on 2026-09-21 the seeded trigger was
*expired*, the Resolver took its other branch, and the suite went red on a day nobody
touched the code. Both dates are relative now. Confirmed independent by stashing the
change and watching it still fail -- after `test_crtsh_growth_separates_recent_from_total`
and the health test that asserted a cool SoC.

**The card is the first thing a human reads and it was written for the machine.** Three
defects, all in what the Discord embed *says* rather than in what reached it:

- **`triggers.confidence` is provenance, not probability, and the card printed it as a
  number.** Exactly two values are ever written -- 0.7 by the Resolver for what a 4B
  read off a page, 0.8 by the Enricher for a public record it looked up itself, whose
  own comment said so. Neither varies by company. Rendered `T1_AI_SHIP 0.70`, that is a
  constant wearing a measurement's clothes, and it reads as "70% sure about *this*
  claim". **The same tell as `single_source` at 96% and `832 of 833`**, this time on the
  face of a card. `PAGE_READING_CONFIDENCE`/`PUBLIC_RECORD_CONFIDENCE` name the two, and
  the card prints "read off their page" or "public record".
- **The evidence label was the `source_id`**, so the field read `company_site ·
  dns_public` and the operator could not see whose page they were about to open. That is
  the Findcheap defect on the card the human sees *first*: the worklist learned to
  prefer their own domain and to mark a borrowed one, and **the fix stopped at the call
  list.** The card labels by host now and marks a platform URL inline. Only a platform
  URL -- `crt.sh` and `dns.google` are not their page either and are honest citations,
  and a warning on every card is one nobody reads.
- **A derived trigger was dated.** `T8_HYGIENE_GAP · 0d ago` on a domain whose DMARC has
  read `p=none` for years, because `observed_at` is when *we* looked. `DERIVED_TRIGGERS`
  has existed since the prose learned this; the card never asked.

And `T10_VENDOR_PRESSURE` meant nothing to the person deciding whether to send. `means`
was built for exactly that and reached only the prose prompt -- **the position the codes
themselves were in before `means` existed.** A row now reads end to end:
`` `T10_VENDOR_PRESSURE` a customer has asked them for a pentest report · read off their
page · 3d ago ``.

`CardData.triggers` was a bare `(code, confidence, when)` tuple, and the anonymity is
most of why: a positional triple whose middle element is a constant about provenance is
one nobody re-reads. It is a `TriggerLine` with named fields, and
`test_nothing_writes_a_trigger_confidence_as_a_bare_number` parses both writers with
`ast` and fails on a float literal in a `triggers` INSERT -- the write site, not the
constants, because a literal is how a third value enters the column with no phrase for
it. Every new test was checked against the old renderers first.

`scripts/preview_card.py <domain>` is the sibling of `preview_angle.py`, and the reason
is the same one this file keeps writing down: **all three card defects were obvious in
one rendered card and invisible in `_fmt_triggers`.** Before it, seeing a card meant
waiting for a score job to reach the front of the queue and a dispatch to fire -- which
on a drained queue never happens at all, so a format change could not be checked on the
box it was deployed to. It renders the real embed through the real `build_card` and
posts nothing: the webhook carries a transport that raises on any request, **and**
`webhooks` is non-empty, because `{}` tests falsy and `__post_init__` reads the
configured secrets instead. A tool for *reading* cards must not be one keystroke from
sending one.

`test_the_card_preview_renders_the_real_card` drives the script's own `main()` and
compares against `build_card`, because `preview_angle.py` -- built for exactly this --
stopped rendering at all the day `{proof}` was added, and that was found by running it
rather than by a test.

**Writing its test leaked a connection, and 3.13 named the wrong test four times.**
`test_egress.py::test_the_domain_budget_survives_a_new_client` on one run,
`test_the_configured_cap_applies_without_anyone_registering_a_guard` on the next three,
each passing in isolation, 3.11 green throughout. **Identical to the three unclosed
`Store` connections**, and the tell is the same: *the failing test moves between runs*.

The cause was not what I first said it was. I blamed the script's unclosed
`httpx.AsyncClient`, fixed that, and the suite stayed red -- the warning names
`sqlite3.Connection`, which I had not read. `PYTHONTRACEMALLOC` pointed at the *rig's
own* store, opened in the fixture: the test patched `store.close` to a no-op so `main()`
could not close a store the rig still needed, and **`monkeypatch` undoes after `rig`
tears down**, so the rig's `store.close()` called the no-op and closed nothing. The
no-op was unnecessary in the first place -- `Store.close` clears `_conn`, so the next
read reopens. Third time in this file that a confident explanation was written before
the row was read, after `apple.com` and the second worker; the traceback cost one
command.

**The first five cards rendered through the preview showed three defects the preview
was built to find, and the worst one was that the guard withheld the compliant text
and shipped the other.**

Every one of the five logged `card_prose_withheld_free_claim` against its English
angle -- correctly: they were written under the old free-everything wording and their
offer is `ai_llm_assessment`, a $2k-8k engagement. So the English field was dropped
and the card went out carrying **only** the Bengali, which said
`আমি একটি মুক্ত পরীক্ষা প্রস্তাব করছি` -- the same promise, in the one language
`_FREE_CLAIM` could not read. **A guard that covers one language on a card that
carries two is not a guard**, and the failure direction is the cruel one: it removed
the safe text and kept the dangerous text.

- **`\b` is meaningless in Bengali, so the obvious patch silently does nothing.**
  Vowel signs are category Mc/Mn and are not word characters, so `\bবিনামূল্যে\b`
  never matches the word itself -- it *ends* in one -- while `\bমুক্ত\b` matches
  happily inside `মুক্তিযুদ্ধ`. Word boundaries give the false negative **and** the
  false positive. The terms are substrings on purpose, and the asymmetry is the whole
  argument: a wrong match costs a card its angle, a miss puts a price commitment in a
  prospect's inbox.
- **The Bengali angle is now withheld entirely, behind `DISPATCH_BENGALI_ANGLE`,
  default off.** This file has said "do not send a Bengali card until a native reader
  has approved the wording" since the first batch was read, and nothing implemented
  it. A rule in a document is a preference; **a rule in the code is a rule** -- the
  fourth time that sentence has been written here, after `means`, the offer slugs and
  the recency guard. A flag rather than deleting the field, because the honest fix is
  a human-written template with slots and this is the line that ships it.
- **The prompt asks for Bengali "only when country is BD" and all five companies are
  American.** `country` is NULL for 91% of the corpus, so the condition has nothing to
  test against and a 4B fills the field regardless. Same shape, same lesson.

**`arxiv.org` rendered `⚖️ Compliance: VETO` on a Tier A card at score 74 and nothing
refused to send it.** `compliance_passed` was read, printed and never acted on: the
gate quarantines a vetoed lead while `_upsert_lead` still stores the tier the
arithmetic computed, and every dispatch predicate was about *tier*. The card said the
right thing in a field nothing read.

`_blocked` asks three genuinely different questions -- the stored verdict ("was this
allowed when we scored it"), and the quarantine and suppression tables ("may I write to
them *now*"). The tables change without moving a lead row: `suppressed_domains` is
deliberately outside `calibration_version`, so a suppressed company keeps its tier
forever and no rescore is ever coming. `worklist` already joined both live and says so
in its own comment; **the Dispatcher is the other reader of the same question and
joined neither**, which is how a suppression stopped the operator's call list and not
the Discord card.

And it is asked on **both** routes. `send_digest` is the other path to Discord and Tier
C is the larger population, so a gate covering only the per-lead stage would have left
most of the corpus unguarded -- the `digest_pages` shape again, from the gate side.
Against the old code that test reports `digest_sent pages=1 sent=1` for a vetoed lead.

**Nothing covered any of this, because every renderer test builds `CardData` directly**
and the four defects all live in `_card_data` and `prepare`. 968 tests passed over a
card that was shipping a free $2k-8k engagement in Bengali.

**`cindra reconcile --reprose` reported `queued 0` and would have done so forever.**
I recommended it as the repair for the angle backlog; it could not see a single one of
the leads it exists for.

`_upsert_lead` writes `prompt_version=excluded.prompt_version` **unconditionally**,
while `outreach_angle` is preserved when the incoming one is empty. Both halves are
deliberate and both are right: the angle survives a run where the model was
unavailable, and the stamp moves so a lead whose prose *fails* stops asking rather
than being re-queued on every reconcile forever. Together they mean a row can hold an
angle from one build and a stamp from another -- so **`prompt_version` records the
build that last touched the row, not the build that wrote the angle**, and there is no
way to recover the second fact from the first.

`--reprose`'s entire predicate was `prompt_version != prose_version()`. The 2947-job
rescore that drained on 2026-09-21 stamped every lead current while keeping its old
angle, so the override matched nothing -- permanently, until `prose_version()` itself
changes. **One column answering two questions, and the unconditional write destroyed
the one the override needed.**

Nothing else could reach them either, which is the part worth remembering: the offer
wording that made those angles wrong moves **neither** hash. `offers` is outside
`ScoringConfig.fingerprint` on purpose ("it changes prose, never a number") and
`prose_version()` hashes prompt files and the token constants. Three mechanisms, none
of which moved -- the same shape as `single_source` inspecting only the top trigger,
where every part worked and nothing owned the question.

`leads.angle_version` (migration 0009) is stamped by the **same `CASE` as the angle
itself**, so it moves exactly when the angle does. `prompt_version` keeps its meaning
and the loop prevention built on it is untouched. NULL on every existing row is what
makes the backlog reachable on the first pass and what makes successive passes walk
forward: a rewritten angle carries the current version and drops out of the next
selection.

`test_the_stamp_that_reprose_reads_moves_only_with_the_angle` drives the real Scorer
twice -- once with a model, once without -- and reads the columns back. Against the old
code it fails with `assert '97545c08d79b25a1' == 'older'`, which is the production
defect exactly. **Its predecessor hand-wrote `prompt_version=prose_version()` into a
seeded row**, a pair the pipeline produces only by the bug, so it passed against broken
code. Sixth instance, after `discovered_by`, `enqueue_stale_extractions`, the HN mock,
the free-offer flag and `test_a_rescored_corpus_reports_current`.

**And the preview showed an unsendable card as though it were sendable.** `arxiv.org`
renders a complete Tier A card at 74 with `Compliance: VETO` in a field that looks like
every other field; the Dispatcher now refuses it and nothing told the reader that.
`preview_card.py` prints `### WOULD NOT BE DISPATCHED -- compliance veto` above the
card, because an instrument for deciding what to send has to answer the question it is
being asked.

**`queued 0` had a second way to mean nothing is wrong, and the message invited it.**
`--reprose` reports what a pass *newly* enqueued; run it again before the worker drains
and the same rows are selected, every dedupe key already exists, and it prints 0 --
which is exactly what the defect above printed for a week. "re-run to continue" was
advice to produce that second run.

`reprose_backlog` prints beside it: `42 queued ... 871 lead(s) still carry an angle
from an older build`. Same discipline as `no_job_lost` printing the unreachable count
beside the lost one and `throughput` printing the hours it was measured over -- **one
number cannot tell "already queued" from "nothing to do"**, and which it is decides
whether you wait or go looking for a bug. It is also the size of the job: ~18 s of
decode a row, so a corpus-wide backfill is hours on this box, and the operator should
get that number before the eighth pass rather than after it.

The count and the selection come from **one** `_stale_rows`, because a count that
drifted from the work the command queues would be a confident wrong number -- and a
confident wrong number is how `832 of 833` was read as a finding about the corpus.
`test_the_backlog_and_the_selection_cannot_disagree` asserts the predicate has exactly
two readers, by name, out of the source.

**The guard withheld the text the config was rewritten to produce, and it silenced
98% of the corpus.** Measured 2026-09-22 on the Pi:

| offer | leads | angle says "free" |
| --- | --- | --- |
| `ai_llm_assessment` | 242 | **238** |
| `watch` | 38 | **37** |
| `snapshot_free` | 119 | 47 (allowed) |

**275 of 280 paid-offer leads**, and not one of them a real defect. Tavus's stored
angle, read out of the database rather than guessed at:

> I'd like to run **a free first attack-surface Snapshot**, and an AI/LLM security
> assessment after it covering prompt injection, data leakage, agent tool abuse and
> the MCP tool surface **($2,000-8,000, 2-5 days)**

That is the config phrase reproduced faithfully, price intact, nothing given away.

**Two commits did this to each other and each was right alone.** `offers` deliberately
names the free first Snapshot *inside* the paid phrase, so the ask stays small without
giving the engagement away. The dispatch guard was deliberately narrowed to key on the
lead's own `recommended_offer`, because "is anything free anywhere" stopped
discriminating the moment one genuinely free offer existed. Together: the config puts
"free" in the text and the guard withholds the text for containing it. **98% incidence
is the shape of a constant, not a discriminator** -- the fifth time that tell appears
here, after `single_source` at 96%, "no escalation backend" at 100%, `832 of 833`, and
the trigger confidences on the face of a card.

**The price is the discriminator.** Allowing every "free" on a paid offer hands the
original defect back -- *"I'd like to run an AI/LLM assessment for you, free"* is
exactly what this guard exists to stop. What separates the two is not the word: it is
whether the price survived. A paid phrase always names one, the honest angle carries
it, the dangerous angle drops it. `_free_claim_is_backed` asks the config for the
phrase it actually handed the model and then requires a currency amount in the output;
it fails closed when the phrase promises nothing free, because a "free" there is
invented and an invented one has no excuse.
`test_every_paid_offer_names_a_price_the_guard_can_find` is the load-bearing check --
a paid phrase with no price would make every angle for that offer unpublishable,
silently, exactly the way the corpus just went quiet.

`test_the_real_angle_from_the_corpus_is_publishable` uses Tavus's stored text verbatim
and fails against the old guard with the production log line,
`card_prose_withheld_free_claim matched=['free']`.

**And the backlog was never real, so `--reprose` was the wrong prescription twice.**
The angles were already correct; re-prosing ~900 leads would have spent ~4.5 hours of
decode rewriting correct text into identical correct text and watching it be withheld
again. The observation that settled it was cheap and I nearly skipped it: the 42 jobs
ran, `done` climbed by 193, and the warning was byte-identical on all five cards. **A
repair that changes nothing visible is evidence about the diagnosis**, not a reason to
run it again -- and the previous note in this file, recommending exactly that, is the
mistake it should be read as.

**The guard fix half-worked, and the remaining half was rule 3 of the prompt --
wrong for the third time, each time as the repair for the last.** Two of five cards
came back with an angle, three did not. The two that passed reproduce the offer text
verbatim, price intact; the three that failed dropped the price:

> I'd like to run an AI/LLM security assessment covering prompt injection, data
> leakage, agent tool abuse and the MCP tool surface, and a free attack-surface
> Snapshot first **if they would rather start small**.

No price anywhere, the paid engagement named *first*, "free" trailing after it. Anyone
scanning that reads the assessment as free -- which is the original defect, produced by
omission rather than by assertion. **The guard was right to withhold it.** (Also
second person to third in one sentence, the Pamir defect again, and an invented clause
the offer text does not contain -- both artifacts of paraphrasing instead of quoting.)

Rule 3 said **"Use the offer text exactly as given. Never write 'free' ... Every
Cindrasec service is paid."** while the offer text it hands the model *begins* with "a
free first attack-surface Snapshot". Two contradictory orders, and the corpus split on
which one it obeyed:

| the model obeyed | outcome | leads |
| --- | --- | --- |
| "use the offer text as given" | price survives, card publishes | **158** |
| "never write free / all paid" | restructured, price dropped, withheld | **117** |

That is not a model being sloppy, it is a coin flip between two instructions that
cannot both be followed. And the cause is the one this file keeps naming: the config
was corrected to record that the first Snapshot genuinely is free, and **the prompt was
never updated to match it.** One decision in two files, with the two halves shipped a
week apart.

Rule 3 now says: reproduce the offer text exactly, its price *and* any free step it
names; add no claim about money the text does not make and remove none that it does.
`test_the_prompt_does_not_forbid_what_the_offer_text_contains` asserts a blanket
prohibition on free claims cannot coexist with a config that makes one -- checked
against the running config rather than a literal, because the flag is a founding-cohort
promotion and closing the cohort must *relax* the rule rather than break the test. The
reverse check is the quieter half and the one that would be lost first:
`test_the_prompt_requires_the_price_the_dispatcher_checks_for`, because a prompt that
stopped asking for the price would silently withhold the corpus again.

**A test was holding the prompt at the corrected conclusion, and that is worse than a
stale test.** `test_the_prompt_no_longer_hardcodes_free_around_the_offer` asserted
`'Never write "free"' in prompt`. It was written while the author believed nothing
Cindrasec offers is free; the config was then corrected, the offer text began naming a
free Snapshot, and **this assertion kept rule 3 forbidding the word**. Anyone who tried
to resolve the contradiction would have gone red here and assumed they were wrong.
Second instance of a test encoding a belief that later turned out false, after
`test_only_the_snapshot_is_free` encoded the author's memory -- and the first where the
encoded belief actively prevented the repair. What it uniquely guards, that the
*hardcoded* free wrapper is gone, is kept; the question it had no business restating is
now asked against the running config in one place.

**The blast radius was measured before anything was built**, which is the only reason
the prompt was fixed rather than the guard loosened: 158 of 275 paid leads already
publish, so the product was never blocked -- the top cards work today, and 117 angles
need re-prosing at leisure rather than 900 in a panic.

**The ordering worry was killed by the column added the day before.** Tavus came back
from an overnight re-prose opening with 150 characters of pitch before any reason, and
the suspicion was that tightening rule 3 had raised the offer's salience against rule
7's "open with the trigger". `angle_version` answers it directly: **4 leads on the new
build, 1 opening with the ask; 393 on the old, 27 -- 7%.** The eight most recent angles
all open with the observation. One unlucky decode, not a regression, and the
measurement cost ten seconds against a prompt edit that would have invalidated the
corpus. **A column added to make a reconciler work turned out to be the instrument for
judging a prompt change**, which is the argument for stamping provenance even when
nothing is asking yet.

**Those same eight rows carried a real defect, and it came out of the config.**
`snapshot_free.means` read *"**their** first external attack-surface and exposed-secrets
Snapshot"*, and rule 2 slots that straight into `I'd like to run X for you` -- so 4 of 8
freshly written angles read "You published a mail-authentication policy with gaps in it.
I'd like to run **their** first external attack-surface Snapshot." Second person to
third inside one sentence: the Pamir defect, straight out of a config phrase.

**It was latent until rule 3 was tightened**, which is the part worth keeping. "Reproduce
the offer text exactly, do not paraphrase" is correct and stays; before it the model
rewrote that clause and fixed the pronoun on the way past. The tightening did not break
anything -- it stopped a repair that was silently covering for the config, and a defect
being quietly repaired by a model is one nobody can see. `offers` is prose-only and
outside both hashes, so nothing re-proses on this change; with 4 leads affected that is
`--reprose` territory rather than a mechanism.

`test_no_offer_phrase_speaks_about_the_reader_in_the_third_person` checks every offer
against both currencies. **A prompt rule and a config phrase are one decision**, and the
other three phrases were already pronoun-free, so this was one line against a rule that
had no check at all.

**And the overnight dead letter was the thermal mechanism working, not failing.**
`extract.candidate: LLM inference is paused by the thermal governor` at 02:09, with
three siblings at 02:08-02:09 that recovered. `MAX_THERMAL_PAUSES` is 12, so that job
was deferred twelve times before the ladder ended -- the documented "past that the
governor is not having a spell, it is the steady state". Worth writing down because a
`dead` counter ticking 32 -> 33 reads as a fault, and `cindra status` now prints the
date and state beside it precisely so the answer takes one command.

**The best contact was chosen by the alphabet, and the docstring above it said
otherwise.** `_best_contact` broke ties among role accounts with `ORDER BY ... email`,
so `abuse@ < billing@ < hello@ < legal@ < security@` -- while the docstring two lines
up singles out `security@` as the one role account that is *good*, because RFC 9116
makes it the mailbox the company nominated for exactly this conversation. **The comment
named the principle and the SQL encoded the alphabet.** That is how ThunderPhone's best
contact came out `legal@`, noted on the first call list and left unfixed.

The bottom of that ordering is not merely a worse hit rate. `legal@`, `abuse@` and
`dmca@` are complaint desks: an unsolicited commercial mail there is the fastest route
to a hostile reply, and at a company with a real abuse desk it may be filed as precisely
the thing that desk exists to log. `support@` and `careers@` are the milder version --
read by someone who cannot act on it.

`mailbox_rank` is a lookup on the local part, ranked in Python because a `CASE` over
forty of them in SQL is a lookup table written in the wrong language and a domain has a
handful of contacts. **Ranked, never filtered:** a company that publishes only `legal@`
is still reachable, and the worklist marks it `[!] complaints/wrong desk` rather than
dropping the lead -- the same call as showing a borrowed evidence URL and marking it.
Unlisted sorts *between* the good desks and the wrong ones, because unknown beats a desk
we know is wrong and loses to one we know is right.

**`null` is a name that survives every `IS NOT NULL` filter in the system.** The literal
four-character string reached a near-miss list as `null · bopbook.com`, and
`row["display_name"] or row["canonical_domain"]` passes it straight through because it
is truthy. Three readers -- the worklist, the card and the prose prompt -- and the
prompt is the one that matters: `display_name` is handed to the model, so the opening
line becomes "null published a mail-authentication policy with gaps in it".

`display_name_or_domain` is derived at read time rather than repaired in the column, the
`band_from_open_roles` and `country_from_domain` shape, so editing the list applies to
the whole corpus at once. The list is deliberately short: "test" and "company" are both
real company names, and this project has already killed bare "media" (a social-media
platform is a prospect) and bare "foundation" (so is a "Foundation Health"). **A
placeholder here has to be a word nobody would trade under.**

**`tests/golden/` and `mcp_servers/` never existed, and a testing rule depended on one
of them.** The file map above -- the first thing anyone reads to orient -- listed both
for the life of the project, and "Never change a prompt without re-running the golden
fixtures" was therefore an instruction that could not be followed, and was not, when
`outreach_angle.md` changed the day before. The rule now describes what actually guards
a prompt change, which is a set of structural checks and two preview scripts, **none of
which looks at what a real model returns.**

The command block had the same drift in the reverse direction: `cindra suppress` and
`cindra worklist` are named repeatedly in the prose here while the block anyone reads
for the list of commands had neither. Both blocks are now read by tests against the
repository and the real Typer app, in both directions and with no exemption list --
because an exemption list is a second place to register a command and therefore a second
place to forget one, which `auth_tokens_for` already settled by resolving tokens by
convention. **A map nobody checks is a map that describes the project as it was
imagined.**

**The `why:` line cited a trigger by weight and the prose above it argued a different
one.** Recorded on the first call list and left open: Matcha's row read
`why: T3_HIRING_SEC` over an angle describing a mail-authentication gap, so **the link
the reader is invited to click did not support the sentence directly above it.**
`_top_trigger` returns the heaviest live trigger, which answers "how much is this lead
worth" -- and the `why:` line has to answer "what is this card about". One ordering was
serving both questions, the same shape as `prompt_version` answering two.

`_trigger_the_angle_argues` reads the angle instead, matched against the `means`
phrases -- the words the model was actually handed, since the Scorer passes `means` and
never the code. Distinct content words rather than a substring, because the model
paraphrases; **the subject only, cut at "I'd like to"**, because every offer phrase
names "security", "report" and "assessment" and matching the whole angle would hand T3
or T10 every card in the corpus. A constant wearing a discriminator's clothes, for the
sixth time.

Two distinct words and a strict winner, otherwise the weight still decides. **The
asymmetry is what made it shippable before it could be measured**: a wrong
reclassification cites the wrong trigger, which is exactly and only what the weight
ordering does unconditionally today, so the floor is the current behaviour.
`scripts/why_line_agreement.py` is the measurement -- agreed / reclassified / no
opinion, with the angle printed under each move, and a denominator of leads that
actually had more than one citable trigger. **A high "no opinion" share means the
matcher is inert rather than safe.** Run it on the Pi before trusting the mechanism.

The line also printed the bare code. `why: T3_HIRING_SEC` is a slug shown to the person
deciding whether to send -- the position every trigger code was in before `means`
existed, and the Discord card was taught this two days ago while the call list was not.

**`digest_summary` is the tenth built-wired-never-connected, and it was sitting in the
same module as the first.** `digest_pages` existed and was tested while nothing called
it; `digest_summary` was written directly beneath it, with its rationale in its own
docstring -- *"a digest that only reports what was dispatched cannot tell you the day
the pipeline started rejecting everything"* -- and never called by anything, not even a
test. A morning with no Tier C rows reads identically whether nothing scored, the
credits ran out at 09:00, or the worker has been down since Tuesday.

Found by asking the whole package a mechanical question -- which functions are defined
and never referenced anywhere in `src/`, `tests/` or `scripts/` -- rather than by
reading code. Forty-two names came back and almost all were Typer commands and event
handlers registered by decorator; this was the one with a reason to exist.

It now reads `metrics.snapshot()` rather than a dict assembled for it, because a
hand-passed dict is a second place to compute "how many leads are live", which is the
exact thing `snapshot`'s own docstring says it exists to prevent. Posted as `content`
on the **last** page only: no extra message, cannot be mistaken for a lead, and a
footer under every page of a long digest is one nobody reads.

**The rationed resources were not on `/metrics` at all.** Absolute rule 3 gives cloud
spend a hard daily cap persisted in SQLite, and nothing exported it -- so the endpoint
could tell you the queue was empty and not that it was empty because the credits ran
out at 09:00. `cloud_usd_24h` and `api_units_24h` are gauges now, on the same rolling
window `BudgetGuard.used` asks about rather than a calendar day.

The summary is read once *before* the first POST. Each page's rows are logged only
after that page is sent, so a late read would count part of its own digest and not the
rest; the line describes the corpus the digest was assembled from.

**"FRING" was wedged into the middle of a Bengali name and nothing looked at it.**
`hasinhayder.com` extracted as `লার্ন উইথ হাসিন হাFRINGদার` -- decode damage, not a
transliteration -- and would have reached a prospect's inbox exactly as written.
Bengali does not use ASCII letters mid-word, so **a single whitespace-delimited token
carrying both scripts is corrupt whatever produced it**, and `looks_corrupted` falls
back to the domain the same way a `null` name does.

Scoped to one token and to named Indic ranges, both deliberately. `ব্রেইন স্টেশন 23`
and `টেকনেক্সট Ltd` are ordinary Bangladeshi company names that keep their script and
their Latin part in separate tokens, and digits are not letters. "Everything non-Latin"
would take `楽天Ichiba` away from a company writing its own name -- the same trap that
killed bare "media" and bare "foundation".

**`LAUTANTOTO · templatecookie.com` is the shape this does not catch**, and the test
saying so is there for the same reason
`test_the_nonprofits_the_academic_rule_deliberately_misses` is. An Indonesian gambling
brand on a Bangladeshi template company's domain means the site is spammed or parked,
and a card would open by addressing them as a casino -- but the string is well-formed
text in one script, indistinguishable by shape from any invented brand. That needs the
domain's history or a reputation source, not a string rule.

**Built-wired-never-connected now has a detector, because ten instances were all found
the expensive way.** `digest_pages`, `extend_lease`, `open_roles`, `discovered_by`,
`full_name`, the heartbeat `exiting` flag, `_facts`, `GITHUB_TOKEN`, the
`enqueue_stale_scores` limit and `digest_summary` -- every one surfaced through a card
that reached a prospect, a column that was NULL for months, or a report reading
`(unknown) 201`. The question they all answer is mechanical: *which functions are
defined in `src/cindraleads` and named nowhere in `src/`, `tests/` or `scripts/`?*

Decorated definitions are excluded or the signal drowns -- a Typer command, a Pydantic
validator and a discord.py handler are each registered by their decorator and
referenced by nothing, correctly. That leaves thirteen, six of them stdlib overrides.
The other seven are in `_KNOWN_UNCONNECTED` with a reason each, and **a new orphan
fails the suite**. It is not necessarily a bug; it is a question that has to be
answered the day it appears, while the author still knows the answer.

The second half is the one that rots: a name that gets wired up or deleted must leave
the list, or the list becomes another thing claiming something untrue about the
repository -- the file map defect, one directory over.

`missing_trigger_weights` was in that scan's output and turned out not to be dead at
all: `test_every_taxonomy_trigger_has_a_weight` **restated its one line instead of
calling it**, so the guard read as unused to every scan and the predicate existed
twice. The seventh duplicate-inside-the-detector, after `preview_angle.py` carrying its
own copy of the `format()` kwargs the `ast` check had just been written to protect.

**The matcher measured the config and not the prose, and the script shipped with it
said so on its first run.** 107 leads, **49 reclassified (46%)** -- and every single
move went from a three-word `means` phrase to a four- or five-word one: T1_AI_SHIP
("announced an AI feature or assistant", 3 content words) lost to T11_STACK_RISK
("publish code using an LLM agent framework", 5), T8 (4) and T7 (5), ten times out of
ten in the printed sample. Most angles name two or three triggers, so counting distinct
matched words was a vote for whichever phrase is longest. **49 of 49 in one direction
is the shape of a constant**, the sixth appearance of that tell, and Tavus at 85 --
the top lead in the corpus -- cited a repo framework under a sentence quoting their
product announcement.

Order was what the question was always about: the `why:` line sits under the opening
sentence, so it has to name what *that sentence* is about. Ranked by the earliest
position a phrase word appears, count only breaking ties. Replayed against the eight
real angles from the report, seven revert to the trigger the angle opens with and
**matcha.fm -- the case the mechanism was built for -- still moves.** Rare and right
rather than frequent and arbitrary.

`_angle_subject` had a second defect underneath it: it truncated at the ask rather
than removing it, and for the ~7% of angles that *open* with the ask the cut index is
0, which `if cut > 0` read as "no ask found" and handed back the whole string. So
Tavus's offer text was matched as the prospect's own words, and `ai_llm_assessment`
names "agent tool abuse" -- "agent" being a word in T11's phrase. It removes the ask
*sentence* now.

**Shipping a mechanism with the instrument that judges it is what made this cheap.**
The asymmetry argument was sound and the mechanism was still wrong; only the
measurement could say which. One run, ten seconds, no card sent.

**The call list served text the Dispatcher had already refused.** In the same output:
rows 2 and 3 of the top eight carried an angle offering a $2k-8k engagement with
"free" attached and **no price** -- byte-identical to what `_free_claim_is_backed`
withholds from a card. `worklist` printed `outreach_angle` raw.

**A card is something you read; a worklist row is something you copy**, so this was
the more dangerous of the two routes and the only one with no guard on it. Same shape
as `digest_pages` and `_blocked`, from the third side: the guard was written for the
per-lead card, extended to `send_digest` when that gap was found, and the one path
with a human and a clipboard on the end of it was never asked. `angle_withheld_reason`
is now the single predicate and `_publishable` is a logging wrapper over it.

Shown rather than blanked, under `[!] NOT SENDABLE AS WRITTEN -- <reason>`: the
operator may want to rewrite it by hand, and a blank line would read as "no angle
written" and hide that there is one and it is wrong.

**`--reprose` had a limit and no ordering worth having, which is the
`enqueue_stale_scores` lesson one override over.** Measured 2026-09-22: **871 leads
carry an angle from an older build and ~117 of them are unsendable** -- and three of
the operator's top eight were among them. The selection was ordered by how the
*score* went stale, so a 50-row pass rewrote roughly 43 correct angles and 7 broken
ones and the call list kept its `NOT SENDABLE` rows for a week. **An ORDER BY only
means anything with a limit**, and here the limit existed while the ordering that
would make it useful did not.

SQL cannot judge an angle -- that needs the dispatch guard and the running config --
so the reprose path fetches the whole candidate set, `_is_unsendable` ranks it, and
the limit is applied after. Cheap: it is the same full fetch `reprose_backlog`
already does, over four short columns. **Ranked, never filtered:** an angle that is
only worded by an older build is still worth refreshing eventually, and a predicate
that dropped it would make the backlog count stop describing the backlog.

`reprose_backlog` returns both numbers now, for the same reason `no_job_lost` prints
the unreachable count beside the lost one. **871 alone reads as a corpus-wide rewrite
with hours of decode behind it and gets put off**; 871 with 117 beside it says the
repair that matters is a seventh of that and the first pass reaches it.

**The ordering test passed against the deployed code on its first run**, because the
two seeded leads tied on every flag and SQLite returned them in insertion order -- it
proved nothing and would have shipped looking like a check. It fails now with
`assert ['fine.io'] == ['broken.io']`, and it does so because the *sendable* lead is
seeded with the newer trigger so the old `newest DESC` tiebreak puts it first.
**Seventh instance of a test that supplies the input the code expects**, after
`discovered_by`, `enqueue_stale_extractions`, the HN mock, the free-offer flag,
`test_a_rescored_corpus_reports_current` and `test_the_stamp_that_reprose_reads...`.

**The first real `--reprose` pass queued 50 unsendable-first, and both predicted
numbers were wrong: 1008/214 against the 871/117 written above.** Neither is explained
here, because this file has twice recorded a confident explanation written before the
row was read -- `apple.com`, which was not Apple, and the second worker, which was two
process lifetimes. `scripts/withheld_angles.py` is the read: both reasons
`angle_withheld_reason` can give, split by offer, with rows under each.

It asks one thing the reconcile line cannot. **A withheld angle stamped by the
*current* build is one `--reprose` will rewrite into the same refusal** -- that cell is
a prompt problem, not a backlog one, and the two are indistinguishable in a single
count. The script is scoped to every stored angle rather than the stale ones for the
same reason: "the guard refuses this today" and "this was written by an older build"
are different populations, and the gap between them is the finding.

**And `_is_unsendable` re-read `scoring.yaml` for every row, which I shipped two hours
earlier.** `_free_claim_is_backed` loads the config when it is not handed one, and both
callers run over the whole candidate set -- so one `cindra reconcile --reprose` against
this corpus did ~2000 YAML parses. Measured: **759x slower than the hoisted call**, ~13
seconds of parsing per scan on a box whose entire problem is that it is slow.

`test_every_caller_hands_the_unsendable_check_a_config` reads the call sites with `ast`,
the same shape and the same reason as `DEFAULT_RESCORE_LIMIT`'s test reading `cli.py`:
the function is correct and its default is deliberate, so a caller that stops passing
the argument breaks nothing visible and no assertion would otherwise notice. **It only
gets slower, which is the kind of regression this project has no other detector for.**

**Read 2026-09-22, 1019 leads with an angle, and the shape is good news:**

| | leads | share |
| --- | --- | --- |
| sendable | 803 | 78.8% |
| promises free without naming the price | 201 | 19.7% |
| names our internal taxonomy | 15 | 1.5% |

**Of 19 angles written by the current build, 18 publish and 1 does not.** Against 785
of 1000 on the old builds, so the rewritten rule 3 is producing publishable prose at
~95% and the withheld population is almost entirely legacy. That is the first time
`--reprose` has been the right prescription: **215 of the 216 withheld angles carry an
older stamp and are reachable**, and the one that does not is a single decode, not a
prompt problem.

The 15 taxonomy leaks are the pre-`means` regime and read worse than their codes
suggest -- `rosebud.ai` says *"You published T1_AI_SHIP, T8_HYGIENE_GAP, and
T3_HIRING_SEC on your careers page. I'd like to share your AI LLM assessment research
pipeline"*, and `deerflow.tech` says *"I'd like to share your careers page lists."*
**Nothing leaked**: `jetbrains.com` still stores the original hardcoded defect verbatim
-- *"I'd like to run an AI/LLM assessment for you, free, under a signed RoE"* -- and
both routes refuse it. The worst text in the corpus is exactly what the guard catches.

**The earlier 117 is not comparable and is not explained here.** It was measured over
275 paid leads on a corpus of 833; this is 201 over 1019. Whether the *rate* moved
needs the denominator, and guessing at it is the mistake this file already records
twice.

**Decode spent on a lead that can never reach a card is spent twice over.**
`arxiv.org` sits at the top of that report at Tier A 74 -- compliance VETO, refused by
the Dispatcher since `_blocked` shipped -- and `--reprose` sorts unsendable angles to
the front, so it is first in line for ~18 s that produces nothing. The report counts
them with the real `_blocked` rather than a second copy of the predicate, borrowed the
way `preview_card.py` borrows `read_lead`. **Counted rather than assumed: one such lead
is noise and fifty is a wasted pass**, and which it is decides whether the ranking
needs a third key.

Its test found two defects the script would have carried to the Pi: `_blocked` reads
`lead_id` for the quarantine lookup and the SELECT did not have it, and the first
version nested double quotes inside a double-quoted f-string -- **3.12+ grammar, which
runs on the Pi's 3.13 and is a `SyntaxError` on the 3.11 floor.** The dev box is the
one that catches that, which is the inverse of the usual direction and worth knowing.

**13 of 216, so the sort key was not built -- and asking found the real defect one
level up.** The question was whether `--reprose` needs a third key to deprioritise
leads the Dispatcher refuses anyway. Measured: **12 compliance vetoes and 1
quarantined**, 6% of the withheld set and about four minutes of decode in total. That
is noise, and a third key plus lifting `_blocked` out of the Dispatcher is not worth
four minutes. **The distribution killed the mechanism, which is what the script was
shipped to let it do** -- same outcome as the CT-certificate veto and the
`name_similarity` rule.

**But 12 vetoed leads carrying a stored angle is 12 model calls that should never have
happened.** `prepare` calls the model; `commit` runs the gate. So compliance came
*after* prose for the life of the project, and the module docstring's first paragraph
says the opposite in bold -- *"Only after both is a model asked to write the rationale
and the outreach angle"*. The Scorer spent ~18 s each writing prospect-facing copy
about government bodies, competitors and universities it had already decided it must
not contact, and spent it again on every rescore.

**The score-safety half always held**, which is why this went unnoticed: `commit`
re-reads the facts and recomputes `score()` from database state, so nothing the model
produces can reach the number. What was false is the *ordering* the docstring names --
**a docstring describing a property its own last line does not provide**, which is the
`ComplianceGate.fingerprint` defect exactly, found the same way and for the second
time. Reading a docstring against its own code remains the cheapest audit available.

The gate now runs in `prepare` as well, **advisory and never authoritative**: `commit`
still asks inside the transaction and that answer is the only one stored, because
suppression changes without a lead row moving and the two can legitimately disagree.
`_lead_facts` builds the gate's input once, since two constructions are two chances to
hand the same rules different facts. `test_a_vetoed_lead_never_reaches_the_model`
counts the calls -- the count is the whole claim -- and fails against the old code with
`assert 1 == 0`.

**`queued 3` is the message working, not a fault.** The second `--reprose` pass
enqueued 3 because 47 of the previous 50 were still in the queue under their existing
dedupe keys, and the backlog printed beside it moved 214 -> 211. That is precisely the
"`queued 0` has a second way to mean nothing is wrong" case the two-number line was
added for: **the pair says "waiting", where either number alone reads as "stuck".**

**Skipping the model for a vetoed lead left it camped at the head of every repair
pass.** The fix one commit earlier is right -- `prepare` must not spend ~18 s writing
prospect-facing copy for a company the gate refuses -- but it means no angle is ever
written, so the `CASE` preserves `angle_version`, and `--reprose` selects that row on
every pass **for ever** while ranking its broken angle *first*. 13 such leads is a
quarter of a 50-row pass, permanently, with real repairs behind them.

The earlier measurement said those 13 were "about four minutes of decode, therefore
noise", and that arithmetic was answering the wrong question. **The cost is not decode,
it is slots in a bounded pass, and it does not end.** Worse, `reprose_backlog` reported
them as unsendable after every pass with no command in the system able to reduce the
number -- the `dead_letter` shape exactly, where an append-only count held `/healthz`
degraded over four jobs buried by bugs already fixed. **A number that can never fall is
one the operator learns to skip.**

`_needs_repair` is "the guard refuses this angle **and** the Dispatcher would send the
lead". Ranked last rather than filtered out of the stale set, because "carries an angle
from an older build" stays true of them and the first number is meant to describe the
corpus.

`_blocked` was a method on the Dispatcher, so the third reader had to build a
Dispatcher it had no use for -- `withheld_angles.py` did exactly that, with a transport
that raises on any request. `block_reason` and `blocked_subjects` are module-level now,
the sets read once per scan rather than per row (the `_is_unsendable` 759x lesson), and
the report no longer constructs a sender to ask a question.

**The test that found this first proved nothing, and passed.** It asserted the blocked
lead *left* the backlog; it did, because `commit` recomputes `recommended_offer`, so
the hand-set `ai_llm_assessment` came back `snapshot_free` and the same angle stopped
being a free claim the guard refuses. **The fixture was overwritten by the pipeline,
which is the eighth instance of a test whose input the pipeline does not produce**,
after `discovered_by`, `enqueue_stale_extractions`, the HN mock, the free-offer flag,
`test_a_rescored_corpus_reports_current`, the `angle_version` stamp and the reprose
ordering. What settled it was a twenty-line probe that ran the real Scorer twice and
printed the row back -- and it showed the row still sitting in the stale set with
`prosed = 0`, which is the actual defect. **Reading the row cost one command; the test
would have shipped a conclusion that was backwards.**

**54 of 55 prose failures in one day were thermal pauses, and the backlog stopped
moving because of it.** Read 2026-09-22 after the queue drained: 73 `lead_scored`, 55
`scorer_prose_failed`, of which **54 are `LLM inference is paused by the thermal
governor`, every one at `pauses: 1`, `will_retry: true`, `gave_up: false`.** Nothing was
lost and nothing is broken -- that is the governor doing its job, and `cindra health`
read 56.5 C nominal an hour later. What it costs is the repair rate: a 50-row
`--reprose` pass wrote about six angles, because three jobs in four were deferred rather
than decoded.

**A prose failure is not a stage failure, so `dead` stayed 33 and `failed` stayed 0 --
the counter shape this file already records** ("a retry that completes successfully is
invisible to everything built to catch a loop"). The only place the rate is visible is
the JSONL log, and `grep` calls that file **binary** because two unclean shutdowns put
13k NUL bytes in it; `grep -a` is the workaround and is worth knowing before concluding
a log is empty.

**Then `--reprose` queued 2 rows out of a 50-row selection, which has two readings the
command cannot tell apart.** Either 48 jobs are still in the queue -- wait -- or 48
dedupe keys belong to jobs that **already ran and wrote no angle**, in which case those
rows sort to the front of every pass for ever and this command will never queue them
again. `enqueue` matches `dedupe_key` across completed jobs, which is exactly what makes
a rescore idempotent and exactly what makes the second case permanent. **Same slot-leak
shape as the vetoed leads one commit earlier, arriving by a different route.**

`scripts/reprose_selection.py` is the read: the real selection, the real key, and the
state of whatever job holds it. `score_dedupe_key` and `stale_selection` exist because
the report has to build the *same* key and the *same* ranking as the command -- a key
computed in two places is the defect this project keeps paying for, and its test drives
the real `enqueue_stale_scores` and then the script's own `main()`.

**The test caught a column that does not exist before the Pi did.** The script read
`jobs.state`; the column is `status`. Same class as `withheld_angles.py` reading a
`lead_id` its SELECT did not have -- an instrument that crashes on the box is one you
stop reaching for, and both were caught by driving the script rather than by reading it.

**It read `48 done, 2 would be queued` on the first run, so the second reading was the
true one.** `--reprose` was queuing 2 a pass and would have queued 2 for ever: those 48
rows keep their angle, sort to the front of the next pass, and collide with the same
completed key again. Nothing in the system could have said so -- `queued 2` is also what
"the worker is busy" looks like, which is why the read was built rather than argued.

**`--force` is the escape only because "a job ran but achieved nothing" is normally
undetectable. On this path it is detectable.** The row was returned by the reprose
predicate, which states exactly that the lead still carries an angle from an older
build; the selection *is* the evidence `--force` otherwise needs a human to supply. So
`--reprose` now nonces past a key held by a **finished** job -- `done` or `dead` -- and
the operator does not reach for a flag that also re-enriches the corpus.

**Narrow on purpose: `pending` and `in_flight` still dedupe.** That is the other reading
of a low `queued`, and noncing past it would put a second copy of an ~18 s decode into
the queue that is already the bottleneck -- turning "re-run once the queue drains",
which this command's own message invites, into a way to multiply the backlog.
`test_work_already_waiting_is_not_queued_twice` is that bound, and it passes against the
old code as well, because it pins behaviour that must *not* change.

**The card printed the offer as a slug, one column from the fix that exists for
exactly that.** A digest row read `` `T1_AI_SHIP` announced an AI feature or assistant ·
ai_llm_assessment · riffn.io ``, and another said `· gig ·`. The trigger code was given
its `means` phrase two days earlier so the person deciding whether to send could read
the row; **the field immediately beside it was left alone** -- the position every
trigger code was in before `means` existed, for the third time, now one column over.

`means` is the wrong text here and that is why this is a new field rather than a reuse:
it is a sentence with a price range in it, written to be slotted into prose, and eight
of those do not fit in one digest message. `label` is required at load like `means`,
because the failure is silent -- the row renders and the slug comes back -- and it
degrades to the slug when the config cannot be read at all, the call `_trigger_means`
already makes. `offer` stays the slug on `CardData`, because every guard keys on it.

`offers` is outside `ScoringConfig.fingerprint` and outside `prose_version`, so this
changes no score and re-proses nothing.

**`description` reaches the card and the prose prompt with no guard on it at all.**
Riffn's reads *"allowing voice-based,实时"* -- Chinese spliced into the middle of an
English sentence the model wrote itself, the `হাFRINGদার` family in a second column.
`looks_corrupted` exists for this shape and is wired only into
`display_name_or_domain`, and it tests named Indic ranges, so it would not fire here
even if it were called. Not fixed: a description may legitimately name a non-Latin
product, and the rule that is safe for a model's own English summary is not obviously
the rule that is safe for a company's name. Recorded rather than patched, the same
call as the nonprofit half of `not_academic`.

**`pauses: 1` on 51 of 52 failures is the finding; the thermal message is not.**
Read 2026-09-23: 52 `scorer_prose_failed`, 51 of them `LLM inference is paused by the
thermal governor`, **every single one at `pauses: 1`, `will_retry: true`,
`gave_up: false`** -- and not one `pauses: 2` anywhere. A retry that had actually come
back and paused again would log 2. So the retries had not run: `PROSE_RETRY_SECONDS` is
20 minutes, and the whole measurement was taken inside that window. **A constant across
51 of 52 observations is a claim about the measurement**, for the seventh time in this
file, and here it was the one fact that mattered -- the work was waiting, not lost.

**And a retry carries no dedupe key, which turned my own fix into a duplicate
generator.** `commit` hands the retry back as a follow-on and the worker enqueues
follow-ons without a key (`cli.py`), deliberately: a retry is not the same logical work
as the job that scheduled it. Two commits earlier `--reprose` learned to nonce past a
**finished** key, which was right on its own evidence. Together: the first attempt
pauses on heat and completes, the key reads `done`, and the next pass queues that lead
again beside a retry that is still twenty minutes out. Three passes in an afternoon is
`done` +282 while the backlog moved 3.

`outstanding_score_domains` closes it by asking the question the key cannot -- *is a
score job for this domain pending or in flight, whatever its key* -- read once per pass
and applied **before** the limit, because a lead that needs nothing from this pass must
not hold one of its fifty slots. The `pending`/`in_flight` half of `_SPENT` was the
right instinct and it was looking at the wrong thing: the retry has no key to be seen
by.

**A thermal pause was terminal for every repair job, and `will_retry: true` in the log
said otherwise 51 times.** `commit` scheduled the prose retry only `if not
_has_angle(conn, lead_id)` -- and a `--reprose` lead **has** an angle by definition, a
wrong one from an older build, which is the entire reason it was selected. So the pause
asked for a retry and the guard dropped it. That is why there was never a `pauses: 2`,
why `pending` read 0 minutes after a 50-job pass, and why the same fifty domains sat at
the head of every pass while the backlog moved by the three that happened not to pause.

**The log is written in `prepare` and the decision is made in `commit`**, so
`will_retry: true` was a claim about `_is_recoverable` and the ladder, not about
anything being enqueued. I read that line twice and concluded "nothing is lost". One
decision in two places, in the one shape that makes a measurement lie rather than
merely fail.

`_has_current_angle` asks the question that was always meant: does this lead have the
angle *this build* would write. `angle_version` moves only when an angle is actually
written, so it separates "the prose arrived while the retry waited" -- the 94-second
no-op the guard exists to prevent, still prevented -- from "the prose is old and wrong",
which is the case the repair path is made of.

**Its first test passed against the broken code, for the ninth time.** The `UPDATE`
seeding the stale angle ran before the lead existed, because `commit` is what creates
the row, so it hit zero rows and the guard fell through to "no angle at all". Seeding
through the real Scorer first is what makes it fail against the old code, with
`assert []` beside the production log line. And `_seed_lead_with_angle` had the same
flaw one level down -- it wrote an angle with a NULL `angle_version`, a pair the
pipeline cannot produce, which is exactly what made two older tests go red against a
correct change.

**`cindra explain` told the operator to retire the South Asia strategy, and its own
table two screens up disagreed.** Read 2026-09-24: `gh_orgs_bangladesh` 18 hits, 0
candidates, **2 dropped** and `gh_orgs_dhaka` 18/0/**1**, both flagged *"returns nothing
usable ... Every hit was a platform URL with no company site behind it. Lower the weight
in icp.yaml, add a site: filter, or retire them."* The discovery table in the same report
credits the pair with **29 companies and 9 sendable leads at a 40% hit rate** -- the
templates that exist because South Asian companies were 1.6% of the corpus against an
ICP target of 40%. One report, two opposite verdicts, and the advice was attached to the
wrong one.

**The sentence was false on the face of the row it described**: 2 of 18 is not "every
hit". `is_barren` required only `dropped_platform > 0`, so **one platform URL among
eighteen hits flipped a working template into the retire bucket** -- and `is_exhausted`'s
own docstring says "*all* hits dropped means the query returns URLs with no company
behind them" while its last line asks `== 0`. Third instance of a docstring describing a
property its own code does not provide, after `ComplianceGate.fingerprint` and the
Scorer's ordering.

**The discriminator was in the Harvester's loop, uncounted.** Every hit is exactly one
of three things -- a candidate, a platform drop, or `if self._seen(conn, target):
continue` -- and only the first two were recorded, so both verdicts were inferring the
third from the drop share. `already_seen` is in the metric now and the verdict is a
comparison of two recorded numbers: junk outnumbering already-seen is barren, the
reverse is exhausted.

**`already_seen` is `int | None`, and a window containing one run that predates the
count is unknown rather than zero** -- `evidence.reachable`, `SecurityTxt.present`,
`ThermalWindow.measured` and `growth` returning `None` for a body it could not read, for
the fifth time. Summing a recorded run with an unrecorded one produces a number that
*looks* recorded, and the advice on the other side of this predicate is "delete a
source". A row that cannot answer prints its numbers and no verdict.

**And the test defending the old behaviour described a run the Harvester cannot
produce**: 40 hits, 12 dropped, 0 candidates, nothing already seen -- i.e. 28 company
URLs that somehow did not become candidates on the same pass, when a hit with an
extraction target we have not seen becomes one immediately. **Tenth instance**, and the
first where the impossible fixture was what kept the wrong rule in place: its stated
argument ("a partial drop rate is the template's fault") cannot occur, so it could only
ever have been defending the defect.

**A reaction on the Tier C digest recorded a verdict against an arbitrary one of its
eight leads.** `send_digest` writes the *same* `discord_message_id` for every lead on a
page -- that is what a digest is -- and `lead_for_message` asked for `ORDER BY
dispatched_at DESC LIMIT 1`, so a thumbs-up on the roll-up was attributed to whichever
lead the loop happened to insert last. Silent, unrepeatable, and pointed at a lead the
operator was not looking at.

Its own docstring says the other two unattributable cases "must be dropped rather than
guessed at" and then the last line guessed. **Fourth instance of a docstring describing
a property its own code does not provide**, after `ComplianceGate.fingerprint`, the
Scorer's prose-before-compliance ordering and `is_exhausted`. Reading a docstring
against its own last line remains the cheapest audit in this project and keeps paying.

A wrong verdict is worse than a missing one here, which is why this is a refusal and
not a best guess. Feedback is the only ground truth the Critic has, it is scarce --
`judged: 0` on the last report -- and one misattributed thumbs-down argues to
down-weight whatever the *other* lead was scored on. The refusal names the digest size
and the two routes that do work: react to a per-lead Tier A/B card, or use the `cindra
feedback <lead_id> good|bad` line the worklist prints under every row. It is logged at
`info` in the store rather than left to the bot, which files an ignored event at
`debug` -- **a human deliberately reacting and getting nothing is not a debug event.**

**`no_silent_unit` failed a box on which every timer was working, and the criterion was
grading the window.** Read 2026-09-23 over 6 h: `FAIL no_silent_unit ... silent: digest`
on a Pi whose digest timer was enabled, loaded and had posted that morning. The check
asked whether a unit beat inside the *operator's* window -- and `digest` fires daily at
08:30, `maintenance` at 03:20, so **neither can beat in a six-hour evening window.** A
correct system failed by construction, and the only reason `maintenance` did not fail
with it is that `Persistent=true` fired its missed run at boot.

Fourth member of the family that retired `get_throttled == 0x0` (asserting a heatsink),
narrowed `no_job_lost` (charging an unreachable prospect to the software) and gave
`throughput` a running-hours denominator (dividing by a grid with load shedding): **a
criterion a correct system cannot satisfy is grading something other than the
software.**

The number it should have used already existed and already had a reader.
`HEARTBEAT_UNITS` maps each unit to `max_silence_hours` -- 36 for the daily pair, 6 for
hourly harvest -- and `/healthz` has judged against it since Phase 7. **One decision in
two files with only one of them reading the number**, for the eighth time, after the
prose bound against its budget, `WatchdogSec` against the lease, `MAX_STAGE_SECONDS`
against `TimeoutStopSec` and `ENRICH_DEADLINE_SECONDS`. The question is now the same on
both sides: is this unit's last beat older than its own budget, looking as far back as
it takes rather than stopping at the window edge.

The boot exemption follows the `no_job_lost` discipline exactly -- **positive evidence,
never absence of it.** A box up for less than a unit's budget has not given that timer
its turn, so the answer is *unknown*: `unjudged_units`, which reports `n/a` and does
**not** pass, the same rule `throughput` follows under `MIN_THROUGHPUT_HOURS`. Unknown
uptime buys nothing, because a platform that cannot prove it was off must not get the
widest excuse. Both lists print with their budgets (`digest (36 h)`), because a bare
`silent: digest` reads as "systemd is broken" and sent a reader looking in the wrong
place for an evening.

`uptime_seconds` moved to `metrics.py` beside `boot_id` -- same kind of `/proc` fact,
and now two readers rather than two copies -- and `assess_run` calls it at the top
rather than taking it as an argument, because **a parameter no caller supplies is the
shape this project has paid for ten times.**

**And every silence test in the suite had just become a claim about the test machine.**
Reading real uptime means the verdict depends on how long the laptop or the CI runner
happened to have been switched on: green on a box up a week, red on one booted that
morning, with nothing in the diff to explain it. An autouse fixture states the uptime.
Third instance, after the health test that polled the real SoC and the two tests pinned
to literal dates -- **green locally is a claim about the laptop.**

The old predicate is not argued against here, it was run: same database, both
predicates, a healthy box with the hourly timers minutes old and the daily pair 9 and 14
hours old. Old says silent on both dailies, new says silent on neither.

**`covered_hours` dropped a beat's worth, and the line reporting it contradicted
itself.** Read 2026-09-24 over a window in which the worker never once stopped:
*`0.0 Tier A+B/day over 6.0 h running of 6 h elapsed ... under 6 h running, too short
to judge`*. Six is not under six. Both halves were wrong and neither was the other's
fault.

The arithmetic: `covered_hours` summed *intervals between* beats, so n beats yield n-1
intervals, and the window edges eat another. A perfect 60-second cadence through
`--hours 6` scored **5.97** against a 6.0 floor and could never clear it -- exactly the
"criterion a correct system cannot satisfy" family, at one specific input. **A beat is
not a point**: it says "alive now, due again in `WORKER_HEARTBEAT_SECONDS`", so it
attests the interval it *opens*, bounded by that promise and by the window.

Both edges are credited and both on positive evidence. The trailing sliver is capped at
one beat and at `now`; the leading one is credited **only** when a beat outside the
window sits close enough to the first beat inside it to be an ordinary beat -- so a
worker that started two hours ago is credited 2.0 h of a 6 h window and not a second
more. Without that, a fix for an under-count becomes a rate whose denominator includes
darkness, which is what `covered_hours` was introduced to remove.

`WORKER_HEARTBEAT_SECONDS` moved from `cli.py` to `config.py`, the `MAX_STAGE_SECONDS`
treatment: the worker sets the cadence and `acceptance` reconstructs coverage from it,
so a second copy is the same drift again.

The printout was the other half and it is the part that cost the reading. `5.97` printed
as `6.0` **inside the sentence explaining why 5.97 was too small** -- rounding a number
in the clause that justifies a comparison against it is how a true statement is made to
read as a bug. Two decimals now, and the shortfall named outright.

**Exact equality is still unreachable and that is not worth engineering.** A perfect run
now measures 6.0 h minus the microseconds between the last beat and the read. A floor
equal to the window is a demand for 100% coverage; the answer is a longer window, which
the line now says. **Asking for `--hours 6` against a 6 h floor was my advice and it was
the wrong advice** -- the code made it look like a fault, but nothing about that boundary
was ever going to work.

**`cindra explain` told the operator to wait for a rescore that can never run, and the
arithmetic for why was sitting in `cindra status` on the same screen.** Read
2026-09-24: *"7 of 1071 lead(s) were scored by a DIFFERENT calibration ... The worker
is re-scoring them"* -- above `ready now: 0, deferred: 0, failed: 0`. Nothing was
queued and nothing would be.

This report counts `FROM leads`. `enqueue_stale_scores` selects `FROM companies JOIN
triggers WHERE t.active = 1 AND t.decays_at > now`. **So a lead whose triggers have all
decayed is stale here and invisible there, permanently** -- the shape this file already
records one consumer over ("not stale, *invisible*"), arriving in the report that tells
the operator what to do about it. `cindra status` printed the proof beside it:
**1071 leads scored, 1064 companies with >= 1 live trigger, 7 stale.** The difference
is exact, and it is a floor rather than a backlog.

The banner now prints both numbers -- the `no_job_lost` and `reprose_backlog`
discipline -- and only claims a rescue for the leads the reconciler can actually reach.
The Critic reads the same flag and had the same wrong advice in its own caveat, so it
got the same split: recommending `cindra reconcile` for leads that command provably
cannot touch is the `--reprose queued 0` mistake made by the report instead of by the
command. `_domains_with_a_live_trigger` asks the membership question the same way the
reconciler asks it, because a second copy of the predicate would agree with whichever
one it was copied from.

**And the penalties table printed a rule deleted from the config a month ago.**
`no_contact: 3 lead(s) ( 0%)` -- removed from `scoring.yaml` on 2026-08-18. The Critic
was taught to check the running config first *because of this exact key*, and the fix
stopped there: `explain` is the report the Critic reads and the operator reads before
it, and it had no idea the rule was gone. Counted still, because those leads really did
pay it, and marked `[retired -- not in scoring.yaml]`, because **the only honest action
on a retired penalty is a rescore and a config edit would target a key that is not
there.** `evidence_expired` is exempt by name: the Scorer writes it without
`scoring.yaml` ever computing it, so its absence is design rather than history.

**`already_seen` decided the verdict and was printed nowhere.** Added two commits
earlier to tell a barren template from an exhausted one, fed straight into
`is_barren`/`is_exhausted`, and left out of the table -- so `hn_who_is_hiring` rendered
as `139 hits, 0 candidates, 0 dropped` and the operator was left with exactly the
question the count exists to answer. **Eleventh instance of built-wired-never-connected**,
this time between a field and the only place a human would read it. `-` in that column
means the window contains a run from before the count existed, which is also why no
verdict is offered beside it.

**Re-enrichment is not the reachability lever, and one query said so before a day of
decode was spent on it.** `reachability` is zero on **739 of 1071** leads and the
counterfactual puts Tier B at 325 against 117, so it is far the largest number in the
report. The obvious move was `cindra reconcile --force`, which re-queues enrichment.

Measured 2026-09-24, leads with no contact row at all, bucketed by `companies.enriched_at`:

| | leads |
| --- | --- |
| never looked | **0** |
| looked, found nothing | **739** |
| ...of those, enriched by the current contact loop (>= 09-15) | **739** |

**All of them, by the build that already has the markup-`mailto:` reader, security.txt
first, and the legal-obligation pages.** So `--force` would have spent hours of decode
on a box with twelve minutes of nominal per six hours and found nothing. Fifth
mechanism killed by asking for the distribution first, after the CT-certificate veto,
the `name_similarity` rule, the `--reprose` third sort key and the `open_roles`
threshold.

The first query alone would have been *wrong*, and that is worth keeping: `enriched_at`
records **that** we looked, never **which build** looked -- there is no
`enrichment_version`, so the `prompt_version`/`angle_version` distinction has no
equivalent here. The date bucket is the only discriminator available, and it only works
because the contact-loop change has a known ship date.

**What it is instead: nine paths against a budget of six.** `CONTACT_PATHS` is eight
long and security.txt is fetched first, so a company yielding no address anywhere
spends its whole per-domain allowance and **`/about`, `/team` and `/legal` are never
requested at all** -- the three paths the list's own comment says are "where a named
human appears", unreachable for precisely the 739 companies that would need them.

Sharpest instance of one-decision-in-two-files yet, because **the comment directly
above `fetch_budget_per_domain_24h: 6` records the identical contradiction in its own
fix**: *"the master prompt said <=2 requests/domain/day but listed 5 paths to fetch,
which cannot both hold."* It does not hold at nine against six either. Second time this
family has recurred inside the fix written for it, after `ComplianceGate.fingerprint`.

`test_the_contact_paths_that_cannot_be_reached_are_the_ones_we_think` pins the split
rather than asserting it away: a tenth path or a lower budget moves a path across the
line and fails there. **The budget is a politeness number tied to the passive-only
promise, so raising it is a human's call, not a silent commit** -- and which paths
deserve the six slots is a question the corpus can answer, by joining the 289 existing
contacts through `contacts.evidence_id` to `evidence.url` and counting the path each
was found on. Run that before moving either number.

**And `public_web_policy.paths` is read by nothing** -- parsed into a tuple by the
registry, never consulted by `_enforce_public_web_policy`, which enforces robots, the
budget and the interval and not the list. Six of the eight paths the Enricher requests
are absent from it. **Twelfth built-wired-never-connected**, and the one with the
sharpest edge: nothing is breached -- every path is a page the company published, and
the three real controls do run -- but it reads as a boundary in the file that documents
our posture, and a compliance surface describing behaviour we do not have is what
someone would cite.

It cannot simply be wired up: `company_site` also re-fetches stored evidence URLs during
`cindra maintain`, and those are arbitrary paths no allowlist could enumerate.
Separating "discover on their site" from "re-read this exact URL" is the real fix and is
not written. `obey_crawl_delay` is the same shape one field over -- declared, defaulted
True, and consulted nowhere, with only `min_interval_seconds` actually holding. Both are
recorded with their size by
`test_the_declared_path_allowlist_does_not_describe_what_we_fetch`, which fails the
moment either list drifts, including if someone enforces the allowlist without
reconciling the two.

**The query that was supposed to settle which path deserves a fetch slot returned
`homepage or other | 443` and nothing else, and the constant was the code.**
`extract_contacts` was handed `source_url=f"https://{domain}/"` for every address
whichever page produced it, because `SiteFindings.text` is the concatenation of every
page fetched and the per-page fact was dropped before that call. **443 of 443** is the
eighth appearance of that tell in this file, and here it meant the measurement could
not have come out any other way.

Two costs. `DiscoveredContact.source_url` exists, is stored, and is joined through
`contacts.evidence_id` to `evidence.url` -- so **every contact in the corpus cites a
page that need not contain the address**, which is the Findcheap defect one table over.
And it made "which of the nine paths actually finds contacts" unanswerable from the
corpus, which is exactly the question a six-fetch budget across nine paths needs
answered.

**The loop already knew, and threw it into a log.** It calls
`log.info("site_contact_path", ...)` at the moment an address appears, and the comment
directly above that line cites `companies.discovered_by` as the precedent -- while
committing the defect `discovered_by` was built to prevent. journald is volatile on
this box, so the one place the fact existed is gone by the next reboot.

`SiteFindings.email_sources` carries it now, for the addresses that have an honest
answer: a `mailto:` in a page's markup, and the security.txt `Contact:` line. An
address parsed out of concatenated prose genuinely has no single page and keeps the
homepage as the weakest true citation rather than being assigned one it may not appear
on -- the same three-valued discipline as `evidence.reachable` and `already_seen`.
Attribution is applied *after* `extract_contacts` rather than by calling it per page,
because it ranks every address together on purpose: "which addresses may reach a lead
card" is a compliance question and must have one answer.

`test_a_contact_cites_the_page_it_was_actually_found_on` drives the real fetch loop and
fails against the old code with `assert 'https://acme.io/' == 'https://acme.io/contact'`
-- the production constant. Driven end to end rather than by constructing
`SiteFindings`, because the fact crosses the loop that fetches it, the dataclass that
carries it and the writer that stores it, and **a field threaded through three stages
needs a test that drives all three.**

**The corpus cannot be repaired by this.** Those 443 rows keep the homepage; only
contacts found after the next enrichment carry a real page, and `enriched_at` means
nothing re-runs for 30 days. So the path-yield question stays open until the column
fills -- which is the `discovered_by` shape a third time, and the reason the number is
recorded rather than argued.

**Nine leads were judged by hand and the Critic printed the same report it prints for
zero.** 2026-09-24, the first real verdicts this project has ever had -- five good, four
bad, typed after reading each card -- and the output was byte-identical to the
`judged: 0` run apart from the count. **The operator did the one thing no code change
can do and got nothing back.**

The table existed. `_trigger_proposals` computes judged/good per trigger code to decide
whether to propose, and then drops it. So `judged: 9` above no proposals has three
readings the report cannot distinguish: every trigger is performing at the corpus rate,
no trigger has `MIN_JUDGED_PER_TRIGGER` verdicts yet, or the rates are close but inside
the band. **Which one it is decides whether to judge more leads or stop** -- and read as
"judging changes nothing" it would end the only ground-truth loop here. Same shape as
`queued 0`, the append-only `dead_letter` count and `silent: digest`: one number cannot
tell two states apart, and the fix is always to print the other one.

It is printed now, with the thresholds, because a rate without the line it is compared
against is the `silent: digest` problem restated -- that one was fixed by printing
`digest (36 h)` and this is the same edit one report over. Rendered against the real
shape:

    Corpus precision is 56% ... a trigger needs 4 judged leads before it is argued
    about at all, then a rate below 33% to be lowered or above 80% to be raised.

    | trigger             | judged | good | rate |                |
    | T1_AI_SHIP          |      8 |    4 |  50% |                |
    | T7_SURFACE_SPRAWL   |      2 |    0 |   0% | needs 2 more   |
    | T8_HYGIENE_GAP      |      2 |    2 | 100% | needs 2 more   |

Every row the proposal loop `continue`d past is in it, which is the half that matters:
**a trigger one verdict short is the operator's next task and it was invisible**, and
indistinguishable from one performing exactly at the corpus rate.

**And the dominant trigger can never be argued about, which the table now says out
loud.** `T1_AI_SHIP` is on 666 of 1956 live triggers and on nearly every judged lead, so
its rate *is* the corpus rate and the comparison is a number against itself --
constant-wearing-a-discriminator's-clothes, for the ninth time, and detected rather than
left for the reader to notice. A row covering every judged lead prints "cannot differ
from the corpus". Learning anything about T1 needs a different question -- does *adding*
it change the rate -- and that is a design change, not something to build on nine
verdicts.

**`full_name` is closed, and it was budget arithmetic rather than a missing parser.**
Six readers, zero writers, **443 contacts and 0 names**: `has_named_contact` is +10 of
the reachability component, `_recipient_name` hands it to the outreach prompt as
`recipient`, and the worklist sorts and displays on it. Every angle opened cold and
that bonus had never once fired. Fifth built-wired-never-connected and the last one
still open.

The pages that carry a name are `/about` and `/team`, and they were positions seven and
eight against a budget of six -- **never requested at all**, for any company, ever. No
parser could have helped.

**Three files were deciding one thing.** `sources.yaml` set the budget, `PublicWebPolicy`
defaulted to a *different* one, and `enricher.py` held the path list -- so the shipped
config said 9 while a registry built without the key got 6, and a test rig silently
exercised a configuration the product does not have. `CONTACT_PATHS`,
`SECURITY_TXT_PATH` and `FETCH_BUDGET_PER_DOMAIN_24H = len({...})` live in `config` now,
the `MAX_STAGE_SECONDS` treatment for the third time. **The budget is the length of the
list**, derived rather than written beside it, so they cannot drift a fourth time.

The approved deviation moved with it and that is deliberate, not a loosened rule: the
count of a company's own published pages we read is not what makes this passive. A fixed
list of conventional paths, >= 3 s apart, robots honoured, no authentication, once per
rolling 24 h -- those are the lines, they are asserted, and they did not move.

**Anchor text is the only honest route to a name.** `<a href="mailto:x">Sarah Chen</a>`
is the page saying whose address it is, in markup the company wrote -- not an inference
about an address. The address route was tried against the real corpus and reverted at a
**54% false-positive rate**, and `human_name` fails closed on everything ambiguous: two
to four tokens, every one capitalised (which is what rejects "get in touch" without a
list), a stopword veto per token for "Contact Us" and "Security Team", no digits, no
`@`. A missing name costs a greeting; a wrong one greets a stranger as "Hi Cyber,".

**Latin-only, and recorded rather than hidden.** "Is this token capitalised" has no
meaning in a script without case, so `হাসিন হায়দার` cannot be judged by this rule and
must not be accepted by it -- accepting it would accept `যোগাযোগ করুন` ("get in touch")
too. That is 40% of the ICP's geography opening cold until a rule exists that can read
the script, and `test_a_name_in_a_script_without_case_is_not_guessed_at` says so, the
same way the nonprofit half of `not_academic` is recorded.

**And "an address in hand" stopped being the finish line.** The early break rested on
`site.text` having exactly one consumer, which was true until a later page could attach
a name to an address an earlier one published. It is "an address *and* a name" now, and
everything the old break protected still holds: the budget is the ceiling and the
SPA-digest check breaks on a repeated body. That check is also what caught the first
version of the end-to-end test, which served byte-identical HTML for `/` and `/contact`
and so never reached `/team`.

**Three hand-written queries in one session, three wrong, and the fix is not a fourth
query.** Asked "which leads should I judge next so the Critic can argue", I composed SQL
over `leads` from memory. It returned `arxiv.org` at Tier A 74 -- compliance veto,
refused by the Dispatcher since `_blocked` shipped -- plus `jetbrains.com`, whose stored
angle is the original hardcoded free-offer defect, and `schneier.com`, a security
consultancy. **A stored tier is not a dispatch decision**, which this file already
records, and the query did not know it. The corrected version then named
`suppressed_domains`, which is not a table: it is `suppression_list`, keyed by
`kind = 'domain'`, and `leads.compliance` is JSON read through
`compliance.get("passed", True)` rather than a string column.

`scripts/judge_next.py` borrows `blocked_subjects`, `block_reason`,
`MIN_JUDGED_PER_TRIGGER` and `_trigger_means` instead of restating any of them, the way
`withheld_angles.py` borrows the guard and `reprose_selection.py` borrows the dedupe
key. **A report that split the rows differently from the code would send the operator
to judge leads the system will never send** -- the verdict would be real and the lesson
drawn from it would be about a card that cannot exist, which is a worse failure than no
report at all.

Its test drives the script's own `main()`, because `withheld_angles.py` reached the Pi
reading a `lead_id` its SELECT did not have and `reprose_selection.py` read a
`jobs.state` column that is called `status`. **An instrument that crashes on the box is
one you stop reaching for**, and both were caught by running them rather than reading
them.

**And its first real run printed `null · culture.sbs`.** The script written to stop
restating predicates the code already owns restated `display_name_or_domain` as
`name or domain` -- and the literal four-character string is truthy, which is the entire
reason that function exists and why the worklist, the card and the prose prompt all
call it. Fourth reader, and the only one that got it wrong, in the commit arguing for
borrowing. **The lesson does not transfer by being written down**; it transfers by
there being one function and no second way to spell it.

The test asserts the *rendered output*, not the helper, because the helper was never
broken -- the caller was, and a test on `display_name_or_domain` would have passed
against the defect.

**Three of four reconcilers were bounded, and the unbounded one is the one `--force`
turns into a corpus-wide pass.** `enqueue_stale_extractions` has `DEFAULT_RESTALE_LIMIT`,
`enqueue_stale_scores` has `DEFAULT_RESCORE_LIMIT`, `enqueue_unextracted` selects
stranded candidates and is self-limiting -- and `enqueue_unenriched` took every row its
predicate returned, which under `--force` is **every company**. The comment beside its
call site read "Bounded, because *unlike the three around it*..." and was false of the
line directly beneath it. Fifth instance of a comment describing a property its own
neighbour does not provide, after `ComplianceGate.fingerprint`, the Scorer's ordering,
`is_exhausted` and `lead_for_message`.

**It read as cheap because the cost is downstream.** The enrich stage runs no model, so
a job looks like a few HTTP fetches -- but `commit` always returns a `score.company`
follow-on, and a score job may decode ~18 s of prose. ~1100 companies is therefore hours
of inference arriving behind nine fetches per company at >= 3 s apart, queued by a timer
that fires every 30 minutes. **That is the 2389-job outage exactly**, from the one
reconciler that never got the fix that ended it -- and it was about to be run, because
`reachability` is zero on 778 of 1141 leads and is the largest number in `cindra explain`.

Bounded on work **outstanding** rather than work added, the `enqueue_stale_extractions`
pattern: a pass that finds the budget full adds nothing instead of adding another 50
every half hour. The jobs carry a `backfill` flag so the next pass can see them, and the
Resolver's own follow-on deliberately does not -- a freshly resolved company must never
be what the bound is counting, or 50 new leads in a day would silently stop the
reconciler for that day.

**`--force` nonces the dedupe key, so the key cannot be what stops a duplicate.** The
liveness check against `pending`/`in_flight` is what does, and it has to be
parenthesised against the unforced predicate: `AND` binds tighter than `OR`, so pasting
`enriched_at IS NULL OR enriched_at < ?` in front of it would read as `enriched_at IS
NULL OR (enriched_at < ? AND NOT EXISTS ...)` and queue a second copy for every company
never enriched at all -- which is the entire first wave.

`outstanding_reenrichments` has exactly two readers, the bound and the line `cindra
reconcile` prints, because `0 for enrichment` is both "nothing to do" and "the budget is
full and the worker has not drained it". Same two-state problem as `queued 0`, the
append-only `dead_letter` count and `silent: digest`, and the same fix: print the other
number.

**And an existing test was pinning the duplicate.**
`test_forcing_twice_in_a_day_is_not_swallowed_by_the_dedupe_bucket` left the first job
*pending* and asserted a second pass queued another -- while its docstring argues about
"today's **completed** job", which is the state `--force` exists to get past. The
scenario in the fixture was not the scenario in the argument, and the behaviour it
pinned was the duplicate. It marks the job `done` now, keeps what it uniquely guards,
and still passes against the old code because the nonce behaviour did not move.

**`Smithery · smithery.ai` reached Tier B 64 on a call list, cited by somebody else's
MCP server listing.** The evidence URL is `smithery.ai/servers/silly-geese/estonian-mcp`
and the card reads "Smithery announced an AI feature or assistant four days ago" -- a
registry read as the company. The `teamtailor.com` shape in the one category this
project harvests hardest: `gh_mcp_servers` is a live template pointing straight at it,
and every server on that registry would have merged onto one row.

This is the half of `PLATFORM_HOSTS` with a **closed** membership rule -- does the host
put unrelated organisations behind a path or a subdomain -- and AI model and MCP
registries were simply absent from it, though `huggingface.co` had been blocked on
exactly this reasoning. Added with the registries beside them and the shared-apex hosts
the earlier pass missed: `workers.dev`, `deno.dev`, `web.app`, `firebaseapp.com`,
`azurewebsites.net`, `hf.space`, `gradio.app`. **`itch.io` was named in a maintenance
pass -- `reactorcore.itch.io`, a game host -- and never added**, which is the
half-a-change this list keeps paying for one dispatched card at a time.

Adding a host is still half a change: `suppress_platform_companies` in `cindra maintain`
re-runs the rule over the rows the old list already produced.

**The dispatch silence was correct, and reading it cost nothing because the commands
own the predicates.** 0 dispatched in 72 h against 204 candidates harvested in 7 days
read as a broken pipeline. `cindra digest --dry-run` answers it in one line --
`pending below Tier B: 0`, with 21 compliance vetoes and 1 quarantine logged as
`digest_skipped` -- and `cindra worklist` shows 66 reachable Tier A/B leads that were
all dispatched before 2026-09-26. **Nothing is broken: no new lead has crossed a tier
floor in five days**, which is the discovery and reachability problem the report
already names, not a dispatch fault. The ad-hoc SQL that would have been written to ask
this is the third thing `judge_next.py` exists to stop.

**A card said the same thing twice in one sentence.** ThunderPhone, Tier B 69, top of
the call list: *"ThunderPhone announced an AI feature four weeks ago; you published
code using an LLM agent framework four weeks ago; **you announced an AI feature four
weeks ago**."* Clauses one and three are the same claim.

`_trigger_phrases` emitted one phrase per `triggers` **row**, and the table has no
uniqueness constraint on `(canonical_domain, code)` -- so two live rows for one code,
different evidence and the same claim, hand the model the identical sentence twice. One
phrase per *code* now, freshest sighting winning because the phrase carries an age;
before this even *which* date appeared was whatever the weight sort happened to leave
first, since equal codes tie.

**Not in `prose_version`, deliberately.** Moving that hash invalidates ~1150 angles for
hours of decode on a box running 1.7 h a day, and this is a quality defect rather than
an unsafe one -- nothing false is claimed, no price is wrong, no guard would withhold
it. `--reprose` territory, the same call as the `snapshot_free` pronoun fix.

**Three defects still open on that same call list, all in prose and none of them
mechanical.** Recorded rather than fixed, because each needs a measurement first:

- **Third person then second, still.** ThunderPhone opens "ThunderPhone announced" and
  LDBD "LDBD announced", then both switch to "you". The Pamir defect, which was closed
  in the *config* phrases (`test_no_offer_phrase_speaks_about_the_reader_in_the_third_person`)
  and never in what the model does with `display_name`.
- **1 of 5 rows is clean** (`Sim · sim.ai`), which is the number that matters and the
  one to re-measure after a `--reprose` pass rather than argue about.

**An angle offered an engagement the config never gave that lead, and reading the
prompt is what found it.** I had called `Site Tell` a dropped-price defect. The
rendered prompt says otherwise: its offer is `snapshot_free` and the text handed to
the model is *"your first external attack-surface and exposed-secrets Snapshot free as
a founding-cohort client, with a verified report, a walkthrough call and a re-check
two weeks later"* -- the whole offer, with nothing paid in it and so no price to drop.
The stored angle opens *"I'd like to run an AI/LLM security assessment covering prompt
injection, chain-of-thought attacks, and model hallucination for your chatbot."*

**A fabricated engagement, not a mispriced one.** Rule 3 says add nothing to the offer
text; a prospect replying yes has been promised work nobody quoted. And no guard can
see it: the offer *is* `snapshot_free`, so the free claim is backed and
`_free_claim_is_backed` passes correctly, while `ai_llm_assessment` never appears as a
slug for the leak guard to match. Same family as the original hardcoded-free defect --
a commitment about money in writing -- arriving by the one route every existing guard
is blind to.

`scripts/invented_offers.py` counts it before anything is built, the call that killed
the CT-certificate veto, the `name_similarity` rule, the `--reprose` third sort key,
the `open_roles` threshold and re-enrichment as the reachability lever. **The
distinctive tokens are derived, never listed**: each offer's markers are the words no
*other* offer's phrasing uses, so "snapshot", "attack-surface" and "free" -- which the
paid phrase deliberately shares with the free one -- can never produce a match.
`test_an_offer_the_two_phrases_share_is_never_distinctive` is that half, because a
marker present in every paid angle would be `single_source` at 96% in a new costume.

A guard here withholds an angle, so a wrong match costs a card its text. That is the
trade `_free_claim_is_backed` makes, and the reason it keys on the price rather than
on the word.

**Its first run flagged 274 of 1141, and that was the instrument being wrong.** Three
sample rows settled it in the time it took to read them: `matterhaul.com`,
`jigjoy.ai` and `mcpscore.dev` each reproduce their `snapshot_free` text faithfully
and matched `ai_llm_assessment` on **`ai`** and **`agent`** -- words from the
T1_AI_SHIP and T11_STACK_RISK `means` phrases, which sit in the same prompt and appear
in nearly every angle an AI-company corpus produces. `as` was in `snapshot_free`'s
marker set. The report was asking *"does this angle mention AI"*, and at 24% of a
corpus selected for shipping AI that is a constant, not a discriminator -- **the tenth
appearance of that tell here, this time in the measurement I had just written to
settle a question.**

The derivation subtracted what other *offers* share and nothing else. It now subtracts
everything the model is handed beside the offer: the other offers, every trigger
`means`, every `ai_surface` phrase. Replayed against the three false positives, each
resolves to its own offer alone, and `getsitetell.com` still names the engagement
nobody gave it. An offer left with no markers prints as undetectable rather than as
clean.

**Corrected, it reads 195 of 1064 -- 18.2% -- and every sample row is real.**
`getsitetell.com`, `agentgrid.sh`, `pentad.ai`, `kr-asia.com`, `cactuscompute.com`, all
the same shape: a lead offered `snapshot_free` whose angle pitches *"an AI/LLM security
assessment covering prompt injection, chain-of-thought attacks, and model
hallucination"* -- or memory compaction, or model input validation, or toolchain
injection. **None of those scope items appears in any offer text in `scoring.yaml`.**
The model is handed a free Snapshot and the fact that the prospect shipped an agent,
and manufactures a paid engagement with invented contents and no price.

One in five angles promises work nobody quoted. That is not noise, and it is the same
class as the original hardcoded-free defect: a money commitment in writing to a
stranger.

**Which half to build is decided by one column, and the report now prints it.** A
withheld angle **this build would write again** is a prompt problem -- the guard
refuses it and `--reprose` rewrites it into the same refusal, which is the "wrong
prescription twice" trap already recorded above. One from an older build is a backlog,
and a guard plus a repair pass is the whole fix. The line reads `N written by THIS
build, M by an older one`, the same two-number discipline as `reprose_backlog`.

(`kr-asia.com` in that list is KrASIA, a publisher -- its angle opens *"Spun announced
a funding round"*, a third company. The TechCrunch shape again, found by a report
looking for something else.)

`test_a_trigger_phrase_word_is_never_an_offer_marker` fails against the old derivation
naming `ai`, `agent`, `llm`, `mcp` and `security`, and an older assertion in the same
file had to go with it: it pinned `llm` as a marker, which was true when written and
is exactly the word that produced the 274.

`pypi.org` also reached that run at **Tier B 65** with a stored angle -- a host in
`PLATFORM_HOSTS` whose company row predates the block, so it keeps a tier nothing will
send. The report borrows `block_reason`/`blocked_subjects` and skips those, counting
them beside the total: prose on a card that cannot exist is the thing `judge_next.py`
was built to stop recommending.

**And `description` carried `to improve可信`** -- Chinese spliced into an English
sentence the model wrote, on a second company after Riffn's `实时`. It reaches the
prose prompt as fact. Still recorded rather than patched for the reason already given:
a description may legitimately name a non-Latin product, and `looks_corrupted` tests
Indic ranges and would not fire here anyway. Two of two previewed is a sample worth
writing down, not a rate.

**`201 written by THIS build, 0 by an older one` -- so the guard was the wrong half
on its own.** Read 2026-10-02, 201 of 1083. The prompt is producing these now, and a
guard alone would silence a fifth of the corpus while `--reprose` rewrote every one of
them into the same refusal: the "wrong prescription twice" trap, foreseen by the split
and avoided by it.

**100%/0% is also the shape this file calls a constant nine times, and here it is
half of one.** `prose_version()` has not moved since 2026-09-22 and `--reprose` ran
several passes since, so nearly every angle in the corpus is current-stamped and the
column could not have reported much else. It does not change the conclusion -- zero
older-build means there is no legacy population to blame -- but the split added less
than its wording suggests.

**Rule 3 governs money, and the model was not making a money claim.** It reproduces
the price when there is one and it adds none when there is not; what it does is name a
*service* the offer text never mentions. Nothing in the prompt said the offer text is
the complete list of what we propose, so *"I'd like to run an AI/LLM security
assessment covering prompt injection, chain-of-thought attacks, and model
hallucination"* against a free-Snapshot offer broke no rule that was written.

Sharper still: **the prompt contains that exact sentence as its own worked example and
diagnoses it as a price defect** -- "names the paid engagement first with 'free'
trailing after it". A model reading that learns to fix the ordering, not to stop
inventing the engagement. Rule 3 now says the offer text is the complete list: name no
assessment, review, engagement, check or deliverable it does not name, and no scope
item it does not list; a prospect having shipped an agent is a reason to write, never a
licence to propose work nobody quoted.

**Both halves, because a rule in the prompt is a preference** -- the sixth time that
sentence is written here, after `means`, the offer slugs, the free-offer flag, the
recency guard and the Bengali field. `NAMES_ANOTHER_OFFER` is the code half, and the
prompt edit moves `prose_version`, so the corpus re-proses through `--reprose` at 50 a
pass with the unsendable ones ranked first. The 201 lose their angle until they are
rewritten, which is correct: they promise unquoted work, and that is the same trade
`_free_claim_is_backed` already makes.

**The derivation moved into `scoring.py` before the guard could use it.** The report
measured the problem and the guard acts on it, so two copies of the marker set would
be the defect this project keeps paying for -- `preview_angle.py`'s `format()` kwargs,
`missing_trigger_weights` restated in its own test, `display_name_or_domain` spelled
out a fourth time. It is a `cached_property` on `ScoringConfig` rather than a free
function, because every caller runs it over a whole corpus and the tokenising walks
every offer, trigger and surface phrase -- the `_is_unsendable` 759x lesson taken one
step earlier. `functools.cached_property` writes through `__dict__`, which a frozen
dataclass permits.

**`offer` is keyword-only with no default, and that is the guard on the guard.** Give
it one and a caller that forgets compares the angle against nothing -- thirteenth
instance of built-wired-never-connected, pre-empted rather than discovered. Making it
required is what found the fourth call site: `scripts/withheld_angles.py` failed the
moment the suite ran, with `TypeError: missing 1 required keyword-only argument`.
`test_every_caller_of_the_angle_guard_names_the_lead_s_own_offer` asserts the *property*
-- no default, and every `ast`-visible call passes it -- rather than counting readers,
because a hand-maintained count is how that same check went wrong before.

**The heaviest trigger in the taxonomy has not been written for 78 days, and the test
that allowed it argued from a count the deleted mechanism had produced.** Read
2026-12-08, after two quiet months:

```
last T1_AI_SHIP written    2026-09-21T11:16:07Z
8e86e8b committed          2026-09-21T11:43:34Z   "a template's targets became claims about the page"
```

**666 rows all-time, 0 live, 0 written since** -- while T10 was written yesterday, T11
and T3 on 12-05, and the corpus roughly doubled in between (1083 stored angles then,
1754 now). Twenty-seven minutes is not a coincidence: the fallback that put the
Harvester's `targets` on a page the model declined to label was the thing producing
`T1_AI_SHIP`, and `icp.yaml` names it on seven templates. **Deleting the fallback was
right** -- it asserted claims about strangers that nothing had read -- and it removed
the only producer of a weight-30 trigger, which took 78 days to surface because the
666 existing rows kept scoring until the last 60-day window expired.

That is the answer to the two-month dispatch silence. Last dispatch 2026-09-26, five
days after the heaviest trigger stopped being written, against a Tier A counterfactual
that already needed `trigger >= 81` on a corpus mean of 35. "No new lead has crossed a
tier floor" was correct and the cause was two stages upstream of scoring.

**The exemption is the sharpest instance of the pattern this file keeps recording.**
`test_every_optional_field_is_named_in_the_prompt` held `trigger_codes` exempt because
an enum "carries its own semantics through the schema", on the stated evidence that it
*populates at scale -- 248 T1_AI_SHIP triggers*. Those 248 were fallback-written. **The
evidence for the exemption was the defect**, and the exemption outlived its own
evidence by 78 days, silently. Same tell as `single_source` at 96% and `832 of 833`: a
corpus count read as a claim about the world when it was a claim about the mechanism.

Three facts underneath it, each checked rather than argued: `required` is
`['display_name']` and nothing else, so every optional property is legal to omit and
the shortest legal completion is what a low-temperature sampler takes;
`prompts/extract_company.md` names no trigger code and defines none, so thirteen bare
identifiers arrive with nothing to go on; and the first probe showed the model going
straight from `ai_surface` to `evidence_snippets` with **no `trigger_codes` between
them** -- the *omitted* branch, which the probe's own docstring calls a schema bug no
prompt wording fixes. `country: null` in the same object is what makes that reading
safe: the model does emit an optional key when it engages with one.

**Not fixed in that commit, and the reason is the confound.** The probe reported a full
1493 of 1500 chars and returned `ai_surface: []` -- on a page whose URL is an AI-feature
announcement. `extract_text` had spent the budget on the site's navigation and industry
list, so that run cannot tell *will not name it* from *was never shown it*, and naming
thirteen codes moves `prompt_version` and re-extracts 2658 companies at ~64 s a page:
weeks of decode on a box that runs a few hours a day. **Measure before prescribing** --
the same discipline that killed the CT-certificate veto, the `name_similarity` rule and
re-enrichment as the reachability lever, and the same mistake `--reprose` was prescribed
for twice.

`scripts/probe_extraction.py` grew `--fields` and `--show-text` instead, because it
could not be pointed at the field that needed it: `PROBED_FIELDS` was the literal pair
`("description", "industry")` and `_minimal_schema` reached into
`control[name]["anyOf"]`, which a list property does not have -- so the one instrument
built to tell an omitted key from an explicit null raised `KeyError: 'anyOf'` before
reaching the model. **An instrument that crashes on the box is one you stop reaching
for**, after `withheld_angles.py` read a `lead_id` its SELECT lacked and
`reprose_selection.py` read a `jobs.state` that is called `status`. `--show-text` is
the other half: a character count cannot tell a full budget of the article from a full
budget of the navigation menu, and that difference is the whole question.

`_verdict` now reports `EMPTY` as well as `OMITTED` and `null`, because a list has a
third way to say nothing and every log in the pipeline flattens all three into one.
The `minItems: 1` variant **must never ship**: a grammar that forces a trigger is
8e86e8b rebuilt one layer down, and the evidence gate cannot catch it -- `trigger_codes
= claimed if evidence_ids else []` asks whether *a* snippet verified, never whether a
snippet supports *this* trigger. It belongs in a probe, where the only question is
whether the model can produce the field when it has no way out.

**The same morning's other three readings, for the record, and two of them are the
mechanism working.** `cindra maintain` reported zeros across the board and every one is
honest: all 666 T1 rows read `active = 0`, so `expire_decayed_triggers` had already
done its work, and `retire_unevidenced_leads` selects `tier != 'REJECT'` with no live
trigger and found none -- every lead that outlived its evidence is already retired. So
the 260-angle gap between 1754 stored angles and the 1494 `--reprose` can reach is the
already-retired population, correctly out of scope rather than unreachable work.

`dead_letter` is closed history again: 25 of the 49 new rows are two episodes (13 on
10-22, 12 on 10-27, both schema failures), the rest scattered network faults, and
**exactly one since 2026-11-03.** Not a rate, and not the Phase 3 gate.

**What is a live defect is the evidence resampler: 38 of 40 inconclusive, and only 3
fetches attempted.** It can retire a trigger only on a *known* dead URL, so at 5%
answers `retire_unevidenced_triggers` is structurally inert -- the third mechanism here
measured as near-constant. The documented cause is the shared per-domain budget:
`FETCH_BUDGET_PER_DOMAIN_24H` is the length of the contact path list, and the contact
loop spends it before the nightly re-check gets a slot. Count the refusal reasons
before touching either number; the budget is a politeness line tied to the
passive-only promise and raising it is a human's call.

**CI went red with no commit behind it, and the tempting one-line repair would have
deleted the mechanism that found the unclosed connections.** Both matrix entries on
5e48d9f failed identically at `exit code 3` -- an `INTERNALERROR` during
`pytest_configure`, before a single test was collected, so there was no test report to
read and nothing in the diff to blame:

```
pytest.PytestDeprecationWarning: The configuration option
"asyncio_default_fixture_loop_scope" is unset.
```

The dependency ranges are open (`pytest>=8.2`), **CI resolved pytest 9.2.0 where the
local venv had 9.1.1**, and 9.2.0 raises a configure-time warning that 9.1.1 swallowed.
`filterwarnings = ["error"]` then promotes it like any other. Nothing was wrong with
the code; a release landed between two runs. **Green locally is a claim about the
laptop** for the third time, after the health test that polled the real SoC and the
3.13 `ResourceWarning` -- and the first where the difference was a *transitive version*
rather than an interpreter, which no amount of testing on the right Python would catch.

Reproduced before being described, because this file already records asserting a
limitation that one command disproved: `pip install pytest==9.2.0` and the local suite
failed with the identical traceback. **Identical on both entries is the tell** that it
is the environment and not the diff, the same shape as `832 of 833` and the trigger
confidences -- a number or a failure that does not vary cannot be about the thing that
varies.

The fix is `asyncio_default_fixture_loop_scope = "function"`, and the choice of value
is the interesting part. The warning offers `fixture-scope` to preserve today's
behaviour; **the setting governs nothing that exists** -- the suite has no async
fixtures at all, and both module-scoped fixtures are plain sync functions -- so every
value is behaviourally identical right now. Given a free choice, take the one
pytest-asyncio is moving to, answered once rather than pinned to a deprecated spelling
and revisited when the default lands. `pytest` is deliberately **not** pinned: an open
range that catches a deprecation on the day it ships is what the 3.13 matrix entry is
for, and pinning would trade a loud failure now for a silent one later.

`test_the_suite_still_fails_on_every_warning` guards the *other* repair.
`ignore::pytest.PytestDeprecationWarning` is one line, works, and removes the teeth
from 1083 tests -- the 3.13 `ResourceWarning` that found three unclosed `Store`
connections is only visible because an unraisable warning is an error. So it asserts
`filterwarnings == ["error"]` exactly, with no escape hatches, and fails against that
patch with `Left contains one more item`. It deliberately does **not** assert the
asyncio option is present: if that were removed the suite could not collect, which is
its own unmistakable signal. What needs a test is the quiet repair that leaves every
test green while making none of them able to fail -- the same reason `make gate` sends
real SIGKILLs and the Critic's no-apply rule is checked by hashing `config/*.yaml`.

Verified against CI's exact install rather than a local one, which is how the first
`mypy` reading was wrong twice over: a dev box with `selectolax` present turns a
skipped import into a real attribute check, and one with `numpy` in site-packages
fails on a stub that needs 3.12 syntax. CI installs `.[dev]` and nothing else, and in
a venv built that way: 1083 passed on 3.11 and 3.13, ruff clean, mypy clean over 49
files. **The venv is part of the claim.**

**One call answered it, because the same object held the controlled comparison.** Probed
2026-12-08 against tavus.io with the AI claim plainly in the 1498 chars fed to the model
("Build real-time, lifelike AI agents that can see, hear, respond", the model names,
Griffin passing a video Turing test):

```
control    trigger_codes=OMITTED   ai_surface=['public_chatbot', 'agent_with_tools']
required   BACKEND ERROR ReadTimeout
minimal    trigger_codes=['T10_VENDOR_PRESSURE', 'T10_VENDOR_PRESSURE']
```

**`ai_surface` and `trigger_codes` are both optional arrays of identifiers in one
schema, filled by one call off one page — and rule 8 defines `ai_surface`'s four values
while nothing defined the thirteen codes.** The defined one came back right. The
undefined one was not emitted at all. That is the whole argument, with the page, the
prompt, the grammar and the decode held constant.

And forced, it is worse than silent: `T10_VENDOR_PRESSURE` is *"a customer has asked
them for a pentest report"*, the highest-intent trigger in the taxonomy, claimed twice
about a page that says nothing of the kind. **It was never declining because nothing
applied.** The exemption's premise — that an enum carries its own semantics through the
schema — is disproved directly rather than by inference from a corpus count.

Rule 12 defines all ten page-observable codes. `PageTriggerCode` is the other half and
it is the mechanical one: `T0_INBOUND`, `T7_SURFACE_SPRAWL` and `T8_HYGIENE_GAP` are
**absent from the grammar**, so the model has no legal output that claims one. They come
from mail we received and from DNS and certificate lookups; the last two are
`DERIVED_TRIGGERS` and print undated on a card precisely because `observed_at` is when
*we* looked, so a page sighting of one would arrive dated — the defect that rule exists
to prevent, arriving through the enum. **A rule in the prompt is a preference; a rule in
the code is a rule**, for the seventh time, after `means`, the offer slugs, the
free-offer flag, the recency guard, the Bengali field and the invented-offer guard.
The Resolver filters stored codes against the full `TriggerCode` and never re-validates
an extraction, so narrowing costs no already-written row — checked, not assumed.

**The duplicate needed no fix and that is why it was checked.** `_write_triggers`
already iterates `dict.fromkeys(codes)`, so `T10, T10` collapses to one row. Reading it
cost one command; "fixing" it would have been a commit against a defect that does not
exist.

**The prompt's own header told the next person to re-run fixtures that have never
existed.** *"Changing this file invalidates the golden fixtures. Re-run them (Phase 3)
before committing"* — `tests/golden/` is the directory CLAUDE.md's file map was corrected
for claiming, and the same instruction was sitting in the file it governs. Third
location. `test_every_path_in_the_file_map_exists` reads this document and nothing read
that header.

**`required` is the variant worth waiting for and it is the first to die.** It is the
largest grammar of the three, so on a warm Pi: control 97.8 s, minimal 139.5 s, required
`ReadTimeout` at the backend's 180 s. That ceiling is right for production — a stage
that slow is one the worker should give up on — and wrong for a deliberate experiment,
so the probe takes `--timeout` at 600 s and production's 180 does not move. Losing the
forced variant is losing the answer to "can it fill the field when it has no way out".

**Second finding from the same raw object, recorded and not fixed: `description` and
`industry` were both OMITTED.** Not null — absent, on a company whose card is the
strongest in the corpus and whose empty `description` this file has already noted twice
after two fixes. Both *are* named in the prompt, so naming is not sufficient here; the
discriminator is plausibly the page, since tavus.io's 1498 chars are mostly a navigation
menu while the earlier rtrvr.ai probe filled both. One page is not a rate, and
`--show-text` now exists to settle it on the next few.

**And the backfill cannot reach the corpus, which is the half this commit does not
fix.** `enqueue_stale_extractions` filters on `(co.description IS NULL OR co.industry
IS NULL)` **and** an older `prompt_version`. That predicate was written for the
description defect, and it is the wrong one here: a company that has both columns will
never be re-extracted and so can never gain a T1_AI_SHIP. Not widened on a hunch —
widening it to "no live page trigger" is ~2658 companies and weeks of decode, which is
the 2389-job outage shape. Size it first:

```sql
SELECT SUM(description IS NOT NULL AND industry IS NOT NULL) AS both,
       SUM(description IS NULL OR industry IS NULL)          AS reachable,
       COUNT(*)                                              AS total
FROM companies;
```

If `both` is small the existing predicate already covers the corpus and nothing more is
needed. If it is most of it, the predicate needs a second arm and the bound stays at
`DEFAULT_RESTALE_LIMIT`.

**Rule 12 worked on the first read, and the same run produced a false claim that
would have re-priced the card.** Probed again on tavus.io, same page, same 1498 chars:

```
control   126.3s  trigger_codes=['T1_AI_SHIP', 'T9_MARKETPLACE']
required  147.4s  trigger_codes=['T1_AI_SHIP', 'T9_MARKETPLACE']
minimal   143.1s  trigger_codes=['T1_AI_SHIP', 'T9_MARKETPLACE']
```

`control` is the shipping schema, unforced, and it went from **OMITTED to T1_AI_SHIP**.
`description` and `industry` filled in the same object. Thirteen bare identifiers were
the whole defect, and 666 rows of a weight-30 trigger stopped being written for 78 days
because nobody had told the model what any of them meant.

**`T9_MARKETPLACE` is wrong, and it is wrong in the one way that costs money.** The
page is an API platform, a pricing link and a Book Demo button; it contains no brief, no
bounty and no RFP. Three variants of three agreed, so it is stable rather than a
sampling fluke, and the likeliest cause is the identifier fighting its own definition:
"MARKETPLACE" reads as *they have one*.

What makes that unacceptable is `recommended_offer`, which short-circuits to `gig` on
T9 **ahead of every other code** -- the reasoning being that a marketplace brief means
the prospect has already written down that they want to buy. So a false T9 does not add
28 points to a score, it **re-quotes the engagement**, and every money guard keys on the
offer: `_free_claim_is_backed`, `offer_phrase`, the invented-offer markers. A homepage
with a Pricing link would have changed the price in a prospect's inbox with nothing
downstream able to object.

**Removed from `PageTriggerCode` on measurement, not principle.** Its designed source is
`serp_marketplace_pentest` in `icp.yaml` -- a SerpAPI query, **commented out**, with a
note saying restoring it as written would only spend credits -- and `TRIGGER_DECAY_DAYS`
gives it 14 days, the shortest in the table, because a posted brief goes stale. It has
**zero live triggers and has never had one.** So the honest case has produced nothing in
the life of the project and the false case produced itself on the first probe: the
`inferred_band_from_open_roles` asymmetry exactly. It stays in `TriggerCode`, so
restoring the marketplace template needs no migration -- and that is the fix if the
signal is wanted, rather than widening what a homepage may claim.

**Two of three codes excluded for one reason and one for another, which is why the
test spells the set out.** A fifth exclusion has to be named in
`test_a_model_reading_a_page_cannot_claim_a_derived_trigger` rather than silently
shrinking the taxonomy a model may use.

**And the reverse half of the prompt check is what stopped the obvious mistake.**
Removing T9 from the schema while rule 12 still defined it would leave the prompt
*teaching a code no legal output can hold* -- an instruction to produce something
impossible, which is a new way to waste decode and confuse a model. The forward check
(every accepted code is defined) could not see it. The reverse (nothing defined is
refused) fails with `rule 12 defines codes the schema will not accept:
['T9_MARKETPLACE']`, which is exactly what I would have shipped. **The quieter half of a
two-way check is the one that catches the next change**, after the `format()`-kwarg
check and `test_the_prompt_requires_the_price_the_dispatcher_checks_for`.

**Second finding, same object: `description` came back severed.**

> "Tavus builds real-time, human-like AI agents that can see, hear, respond, and
> interact in lifelike ways, offering no-code tools for developers and personal AI '"

160 characters exactly, cut mid-phrase, ending on a dangling quote mark. The field is
no longer omitted -- it is now *populated and visibly broken*, and it is printed on the
Discord card and handed to the outreach prompt as fact. Nothing false, and it reads as
broken to the person deciding whether to send.

`maxLength` becomes a grammar rule and **cuts rather than waiting**, which this file
already records from a field bounded at 20. Rule 10 said "one line" and named no number,
so the model wrote to the end of its sentence and the grammar took the knife. The prompt
names the bound now, and `test_the_prompt_names_the_character_bound_the_schema_enforces`
asserts it is the *same* number -- the `test_the_bengali_bound_is_the_one_the_budget_was_sized_for`
shape, so raising `maxLength` without re-reading the prompt fails loudly instead of
quietly reintroducing a severed line. **Not raised**: re-tuning those bounds against
field accuracy is the Phase 3 item, and a short complete line beats a long cut one today.

**The backfill can reach the corpus after all, and the query said so in one line:**
`both 1881 | reachable 785 | total 2666`. So `enqueue_stale_extractions`' existing
predicate covers 785 companies and **1881 are outside it** -- the opposite of what the
`description`-shaped predicate needed, and the reason that number was asked for before
a second arm was written. Those 1881 hold both columns and will never be re-extracted,
so they cannot gain a T1_AI_SHIP. The predicate needs the second arm after all; it is
not written here, and the bound stays at `DEFAULT_RESTALE_LIMIT` when it is.

**Known hardware gaps:** root is on microSD (no NVMe present), and sustained
inference reaches ~80 C with the fan at ~6000 RPM. Two unclean shutdowns have already
put 13k NUL bytes in the JSONL log; `PRAGMA integrity_check` on the database still
returns `ok`, which is luck rather than design. journald is volatile on this box, so
nothing survives the reboot you would want to investigate.
