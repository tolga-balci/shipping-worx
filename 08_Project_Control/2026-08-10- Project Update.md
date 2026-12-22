---
title: Project Update
date: 2026-08-10
tags: [phase1-obfuscation, vendor-onboarding, data-quality, transshipment]
aliases: [2026-08-10-project-update]
status: reference
source: conversation (2026-08-10)
related: [[2026-08-07 Project Update]]
---

# Project Update

## Reason

Picked up the two open items from 2026-08-07 (`SEFER NO` and vessel
name obfuscation) and built both, closing out the last two obfuscation
targets before the pipeline's output-stage rename and database import.

## `SEFER NO` (voyage number) obfuscation — built and verified

`apply_sefer_no_obfuscation()`: every digit character replaced with a
random digit, every other character left untouched — deliberately
sidesteps the earlier finding that some real formats have a genuine
trailing direction letter while others have a letter that merely
coincides with N/S/E/W as part of an unrelated carrier-prefix code,
with no reliable way to tell the two apart. Cross-run consistency via
a new persisted assignment table (`Assignments-SeferNo.csv`), same
pattern as `MB/L NO` and `KARSI POZISYON NO`.

Mid-session, a real bug surfaced: `ConversionTable-ERPCarrierName.csv`
had become tab-delimited with no UTF-8-BOM at some point (cause
unknown), breaking the `mbl` step with a `KeyError`. Diagnosed via raw
byte inspection and fixed — data content was unaffected, only the file
format was wrong.

A follow-up refinement was added: space characters in a real value are
replaced with `/`, matching customary voyage-number notation. Applied
**forward-only** — real values already assigned before this rule
existed keep their original form, confirmed explicitly by simulating a
pre-existing space-containing assignment and proving a later run didn't
touch it. One of the two real values affected (one of them) was
confirmed to be a vessel name that landed in this column by a
data-quality accident, not a genuine voyage number, and is expected to
self-correct in a future day's file rather than being fixed here.

Verified across a sandbox run and two real production runs: cross-run
consistency confirmed byte-identical, new-value auto-assignment
confirmed, and row-level correctness confirmed directly against the
actual persisted assignment file both times.

## Vessel name (`YUKLEME GEMISI`) obfuscation — built, and a real coverage gap found and closed

`apply_vessel_obfuscation()`: static, hand-curated conversion table,
hard-fail on any unmapped value — the same pattern as `vendor`/
`customer`, per the design agreed 2026-08-07 (vessels are a bounded,
slowly-changing entity set, not a per-shipment transactional
identifier).

Testing against real current data immediately surfaced a significant
gap: the conversion table built 2026-08-07 (covering the 238 vessels
in the historical archive) only covered 54 of 180 distinct vessels in
today's actual file — **126 missing**. The archive's historical window
understated the true day-to-day variety across carriers' full
operating fleets; which specific vessel serves a given voyage rotates
far more than the earlier archive-based estimate suggested.

Generated decoys for all 126, following the established logic (carrier/
line prefix preserved, distinctive remainder replaced with a same-theme
alternative). Caught and resolved 2 genuine typos and 3 formatting
variants within the missing set itself, mapping each to its existing
decoy rather than creating a duplicate. Verified zero decoy collisions
across the full 413-entry table, both internally and against the
pre-existing 287.

Verified thoroughly before and after writing to the project: row-level
correctness confirmed exactly (every output value matches its
conversion table entry, not just a set-level check — an earlier,
cruder check produced two false-positive "leaks" that turned out to be
one vessel's real name coinciding with a *different* vessel's decoy,
corrected before drawing any conclusion), zero unintended real-name
passthrough beyond the four designated functional placeholders, and
the full pipeline re-run against real production data with every
`YUKLEME GEMISI` output value independently confirmed to be a known
decoy.

## Tooling note

The file-transfer tool (`copy_file_user_to_claude`) went down mid-session
during verification of a real production output. Rather than skip
verification, the output (a large CSV) was reconstructed from chunked
plain-text reads under the tool's size limit and cross-checked exactly
as thoroughly as usual. This workaround only applies to text files —
binary files (e.g. `.xlsx`) still need the transfer tool working.

## Pipeline state

10 obfuscation steps now registered: `vendor`, `customer`, `vessel`,
`load_port`, `discharge_port`, `final_destination`, `transshipment`,
`karsi_pozisyon`, `mbl`, `sefer_no`. Both new steps have no order
dependency on any other step.

## Open items

- [ ] Output-stage column rename in `run_phase1_obfuscation.py` —
      deliberately the last step, built only once obfuscation is fully
      finalized and immediately before database import. With `SEFER NO`
      and vessel name obfuscation now both complete, this is the one
      remaining piece before that finalization.
- [ ] `load_port_agent`/`discharge_port_agent`/`transshipment_port_agent`
      — source columns confirmed, not yet wired into any obfuscation
      step.
- [ ] Fact table — no formal name or schema yet.
- [ ] `customer_contact` — deferred, revisit only if CRM data comes
      into scope.
