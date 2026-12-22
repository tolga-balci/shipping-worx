---
title: Project Update
date: 2026-09-08
tags: [core-cargo-status, script-rename, fact-table, adr-016, shipment-id, design-only]
aliases: [2026-09-08-project-update]
status: reference
source: conversation (2026-09-08)
related: [[2026-09-07 Project Update]]
---

# Project Update

## Reason

Closed out the `core.cargo_status` mode-separation question with a much
simpler resolution than originally planned, completed the Ocean script
rename from a few days ago, ran a full mid-day open-items check, and
spent the bulk of the day on a genuinely foundational fact-table design
decision — the `shipment_id` primary key — culminating in ADR 016.
Implementation was deliberately held back at Tolga's explicit
instruction; today's work is design and documentation only.

## `core.cargo_status` mode separation — resolved, simpler than planned

Tolga clarified a misunderstanding from the previous session: mode
separation is achieved entirely through the `status_code_id` *ranges*
themselves (100–390 Ocean, 400–600 Air) — no per-mode structural split
within the conversion table was ever needed. This reframed the earlier
invoice-issued status duplicate-key problem: rather than two separate status
tables (one per mode), Tolga proposed universalizing invoice-issued status
under one shared ID, reasoning that every transport mode ultimately
issues an invoice regardless of mode. Landed on `status_code_id` `950` —
a new "universal" band (900–999) that extends the mode-inference
capability (`100–399` → Ocean, `400–599` → Air, `900–999` → all modes)
rather than breaking it.

`DELETE FROM core.cargo_status WHERE status_code_id = 310` initially
appeared to succeed in Tolga's own session but hadn't actually taken —
caught via independent verification before accepting it, re-run
correctly the second time and reconfirmed. `ConversionTable-
ERPStatusCode.csv` updated in both copies (the invoice status 310 → 950) — no code changes needed, since Air already reuses
Ocean's shared status conversion table and function directly.

## Ocean script rename completed, then extended to two-digit phase numbers

Finished the `run_phase1_obfuscation.py` → `run_phase1_ocean_obfuscation.py`
rename from a few days ago: new file written (with two stale references
inside the old docstring corrected along the way — the "File:" header
and a note that mistakenly still said the Air runner "not yet built"),
cross-reference from the Air runner's own docstring updated, old file
archived. A follow-up archive request initially named the wrong file
(`run_phase1_air_obfuscation.py`, the active Air runner) — caught and
corrected before anything was touched; the intended old Ocean file was
archived instead. Verified with a real test run: clean, 1,931 rows,
invoice-issued status correctly resolving under its new `950` mapping.

Later in the day, Tolga proposed going further — two-digit phase
numbering (`phase00`/`phase01`) so alphabetical sort stays correct even
once double-digit phases exist. Scope confirmed as script filenames
only, not directories or `config.py` constants (noting along the way
that ingestion-phase output does, in fact, currently include a real
`.xlsx` file, correcting an assumption in Tolga's own reasoning that
didn't end up changing the actual scope). All 4 pipeline scripts
renamed (`run_phase00_ocean_consolidation.py`, `run_phase00_air_
consolidation.py`, `run_phase01_ocean_obfuscation.py`, `run_phase01_
air_obfuscation.py`), cross-references between them corrected, originals
archived. Confirmed ADR 015 already documents the underlying Phase 0/1
numbering-vs-original-charter discrepancy — nothing new to reconcile
there. Flagged, but did not fix (out of scope): real staleness found in
`run_phase00_ocean_consolidation.py`'s own docstring, still describing
pre-2026-07-19-restructuring paths.

## Mid-day open-items check

Full status review: both pipelines confirmed running cleanly end to end
as of yesterday's milestone. Genuinely open items identified — the fact
table (no schema yet), file-mover logic (designed in July, never built),
and real staleness in both `AGENTS.md` (dated June 5, describing a
directory structure and schema that no longer exist) and `README.md`
(same `core.customers`/`core.vendors` staleness) — flagged as a real
risk given `AGENTS.md` specifically is the instructions file, but left
untouched pending a decision on priority.

## Fact table primary key — the day's main work, resulting in ADR 016

Tolga raised the core problem: `cargo_id`/`position_id` reset to 1 every
year, so neither is safe as a primary key alone. What followed was an
extended, genuinely substantive design discussion:

- **Generated column vs. Python-computed**: initially proposed a
  database `GENERATED ALWAYS AS ... STORED` column; Tolga's pushback (a
  business-derived key should be able to change independent of schema
  migrations) led to reversing that recommendation — `shipment_id` will
  be computed in `obfuscation_engine.py` during Phase 1 and enforced via
  `UNIQUE NOT NULL`, not `GENERATED`. Confirmed this adds zero
  incremental migration risk versus any other integer PK design, since
  the expensive part (re-keying every dependent FK) would be identical
  either way if the business rule ever changed.
- **Surrogate vs. natural key**: full pros/cons comparison built at
  Tolga's request. Two of his stated priorities — environment-consistent
  values across dev/staging/prod, and the key itself serving as
  human-readable evidence of when/what a row represents — tipped the
  decision toward the business-derived key over a `SERIAL`/`IDENTITY`
  surrogate, a deliberate departure from the more commonly-recommended
  default.
- **`cargo_id` alone vs. `cargo_id` + `position_id`**: verified
  empirically against real Phase 1 output (`Ocean-20260908`, 1,931 rows)
  rather than assumed — `cargo_id` was 100% unique in the sample, but
  `position_id` was not (116 rows shared a `position_id` with a
  *different* `cargo_id`). Tolga confirmed directly that one `cargo_id`
  can legitimately have multiple `position_id`s, and the reverse is
  never valid — settled the design as `year + cargo_id + position_id`
  combined, the only option safe at the table's actual per-position
  grain.
- **Digit budget and type**: 4-digit year + 5-digit `cargo_id` + 5-digit
  `position_id` (14 digits total), `BIGINT`. Verified against the same
  real sample (`cargo_id` up to 13,594, `position_id` up to 11,830) and
  Tolga's ~30,000/year historical figure — comfortable headroom.
- **Column name**: `shipment_id`, deliberately distinct from the
  existing `shipment_key` column (a business-tracking value carried over
  from the source system) to avoid confusion between two genuinely
  different kinds of value.

Wrote up the full decision as **ADR 016** (`07_Documentation/
Architecture/`), covering `shipment_id` plus the two previously-deferred
derived columns from 2026-08-13 (`office_code`, `bi_operations_group_
code` — confirmed staying as ordinary database `GENERATED` columns,
since both are simple string operations with none of `shipment_id`'s
migration-coupling risk). First write attempt hit an MCP timeout;
verified the file hadn't actually landed before retrying, rather than
assume either outcome.

## Separately: full referential-integrity re-check of both Phase 1 outputs

Before any of the above, checked both Ocean and Air's real Phase 1
output (`Ocean-20260908`/`Air-20260908`) against every target `core.*`
table exhaustively — staff, carrier, shipper, consignee, location,
cargo_status, job_type, branch/operations_group. Zero orphaned values
found in either file. One real, forward-looking finding: several
integer-typed columns show up with a trailing `.0` in CSV exports (a
pandas float-upcasting artifact from any column containing nulls) — not
a referential problem, but something a future load step will need to
handle via pandas' nullable `Int64` type rather than a naive string
match.

## Implementation deliberately held back

Began drafting the `config.py` constants for `shipment_id` generation
(year-source columns, digit-ceiling guard, hard-fail policies matching
today's two confirmations — null dates hard-fail, digit overflow
hard-fails) but was explicitly told to hold off: **"keep this for
tomorrow morning and do not implement before discussing with me."**
Confirmed the in-progress edit was never actually applied (`config.py`'s
file-modification timestamp checked directly, still shows 2026-09-04) —
today's work is fully captured in ADR 016 as a design record, with zero
code or database changes made.

## Open items

- [ ] `shipment_id` generation function — designed (ADR 016), not yet
      built. To be discussed further before implementation, per Tolga's
      explicit instruction.
- [ ] `office_code`/`bi_operations_group_code` `GENERATED` columns — not
      yet built, same status as since 2026-08-13.
- [ ] Fact table DDL itself — not started.
- [ ] `AGENTS.md`/`README.md` staleness — flagged twice now, still
      unaddressed.
- [ ] File-mover logic (`processed/`/`failed/`) — designed in July,
      never built.
- [ ] `OCEAN_CARRIER_ALIAS_MAP`/`AIR_CARRIER_ALIAS_MAP` — designed in
      July, likely stale given how much carrier work has happened since;
      worth a gut-check before treating as live.
- [ ] Future load-step naming/structure (`run_phase02_*`, one shared
      script vs. two) — raised, not decided.
- [ ] Contact data — deferred until Phase 5 or explicit request.
- [ ] `99_Archive` cleanup — deferred to later phases per Tolga.
