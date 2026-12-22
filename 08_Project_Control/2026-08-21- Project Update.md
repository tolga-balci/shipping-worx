---
title: Project Update
date: 2026-08-21
tags: [core-consignee, core-location, core-cargo-status, air-obfuscation, backup]
aliases: [2026-08-21-project-update]
status: reference
source: conversation (2026-08-21)
related: [[2026-08-20 Project Update]]
---

# Project Update

## Reason

Weekly backup and restore confirmed successful. Closed out the
consignee decoy pool (including a real inland-vs-port design mistake
caught along the way), settled the Air status stage assignments, and
made real progress toward the Air Phase 1 pipeline build without
starting the build itself.

## Weekly backup and restore

Confirmed successful.

## Consignee decoy pool — inland-vs-port correction

Tolga caught a real design mistake in the original consignee batch:
several decoy companies had their own inland business city reused as
if it were their discharge *port* (e.g. Johannesburg standing in as
its own seaport, when Johannesburg has none). Reviewed his corrected
data and verified all 6 corrections make real-world sense before
building anything: Dubai → Jebel Ali, Johannesburg → Durban, Munich →
Bremerhaven, Madrid → Valencia, Milan → Genoa, Monterrey → Altamira —
each researched and confirmed as a genuine, logical nearest seaport,
not assumed. `Jebel Ali` and `Valencia` already existed in
`core.location`; 4 new ports (`Durban`, `Bremerhaven`, `Genoa`,
`Altamira`) researched, verified, and inserted by Tolga.

Also caught a `location_id` typo in the same corrected table (`320`
given for `SAVANNA CREST TRADING`/Lagos, but `320` is actually Rio de
Janeiro — Lagos is `321`). Checked the database directly before
"fixing" anything: `SAVANNA CREST TRADING` (an existing consignee, id
841) already had every one of its 6 related-table rows populated
correctly with `321` — the typo was only ever in the message, never in
the database. Nothing needed correcting there.

## Contact data — considered, then explicitly deferred again

Tolga's rich consignee dataset included named contacts, phone numbers,
and emails with no existing table to hold them. Began building
`core.consignee_contact`/`core.shipper_contact` and populating the
former with the real data provided, including backfilling `SAVANNA
CREST TRADING`'s two contacts. Before committing, Tolga reconsidered:
populating this now would require generating/backfilling contacts for
every existing company too, with no current CRM implementation
timeline to justify the overhead. Removed both new tables and their
data from the transaction entirely. Saved to memory as an explicit,
sharper deferral (revisit only after Phase 5, or if Tolga specifically
brings it up) — supersedes the informal "revisit if CRM data comes
into scope" note from much earlier in the project.

## Full consignee transaction built

10 new consignees committed across all 6 existing tables (`consignee`,
`consignee_location`, `consignee_discharge_port`,
`consignee_freight_terms`, `consignee_inland_transport_mode`,
`consignee_payment_terms`), using the corrected location/port
assignments. Verified with a full joined query before commit —
location, discharge port, transport mode, freight term, and payment
days all confirmed matching exactly. Independently re-verified after
commit.

`ConversionTable-ERPCustomerName.csv`'s entries needed correcting to the final `consignee_id`s (754/754/214/125,
not the originally-proposed 85/606/970). Found the working copy had
already been fixed (likely directly by Tolga) but the master copy was
still stale — synced both to match.

## Terminology rename considered, declined

Tolga asked whether renaming "vendor"/"customer" to "shipper"/
"consignee" throughout file names, conversion tables, and the codebase
would be a huge undertaking. Read through the actual codebase rather
than estimate: found 6 files with vendor/customer in the name, 8+
directly-named constants in `config.py`, matching functions in
`obfuscation_engine.py`, and — critically — a real landmine: "customer"
isn't uniformly legacy terminology. ADR 014 already established
"customer" (`MUSTERI ADI`, via `core.customer_view`) as its own
distinct role within the *shipper* pool, genuinely different from
"consignee" (`ALICI`). A blind rename would have silently conflated
two different concepts. Tolga decided to leave everything as-is; the
finding saved to memory in case this is revisited later.

## Air status — stages renamed, statuses finalized

Renamed both affected stages to be mode-neutral, since the existing
names were Ocean-specific: `core.cargo_stage` stage 3 "Port and
container operations" → "Cargo Operations and Documentation"; stage 4
"Post-sail operations" → "Post-Departure Operations". Confirmed a
mode-based `status_code_id` range convention going forward (Ocean
100–399, Air 400–599, Ground 600+ if it happens), refined through a
short back-and-forth on gap spacing — settled on Tolga's own values
(480/490/500/520), deliberately placed in the upper part of Air's band
to leave 400–470 free for earlier-stage Air statuses not yet defined.
Saved the full convention to memory.

Caught a real commit-verification mismatch mid-session: after Tolga
shared what looked like a completed transaction, an independent check
showed nothing had actually landed in the database. Flagged directly
rather than assumed correct — turned out to be a miscommunication
(Tolga was sharing the pre-commit verification per the usual pattern,
not confirming an actual commit). Re-confirmed and verified once the
real commit happened.

## Air Phase 1 readiness — audited, not yet built

Attempted to start the actual Air Phase 1 build; postponed at Tolga's
request in favor of a readiness audit, to leave things ready to start
cleanly next time. Found several items previously believed complete
were not: the 6 `HAVAYOLU` rows and 4 new Air status rows had only
ever been added to `core.carrier`/`core.cargo_status`, never to the
conversion tables the pipeline actually reads. Also found
`ConversionTable-DischargePortRegion.csv` didn't cover most of Air's
real discharge cities.

All three closed out today: `HAVAYOLU`'s 6 carrier rows and the 4 Air
status rows added to their respective conversion tables (both copies).
`ConversionTable-DischargePortRegion.csv` extended with values Tolga
provided for `Atlanta`, `Boston`, `Chicago`, `Columbus`, `Dubai`,
`Jeddah`, `Philadelphia`, `Riyadh` (both copies, including a
previously-undiscovered master copy under `06_Datasets/Company Data`).

Four genuine design questions remain open before the pipeline itself
can be built — not data gaps, but decisions: the `MAWB NO` mechanism
(not yet discussed at all), `YURT DISI ACENTE`'s hybrid override/
fallback mechanism (a genuinely new kind of step, nothing like it
exists yet in `obfuscation_engine.py`), Air's own output-stage
column-rename file, and the runner script itself.

## Connector reliability

Both the Postgres and Filesystem MCP connectors dropped and needed
restarting multiple times today. No data-correctness impact — every
retry picked up cleanly — but worth noting as a recurring friction
point.

## Open items

- [ ] `HAVAYOLU` obfuscation step (mirrors `mother_carrier`, same
      reverse order-dependency with any `MAWB NO` step).
- [ ] `MAWB NO` mechanism — not yet discussed.
- [ ] `YURT DISI ACENTE`'s hybrid override/fallback step — needs a new
      helper in `obfuscation_engine.py`.
- [ ] `KARSI POZISYON NO` for Air — likely transfers directly now that
      the region file is complete, not yet confirmed.
- [ ] Air's output-stage column-rename file.
- [ ] `run_phase1_air_obfuscation.py` — not started.
- [ ] Fact table — no formal name or schema yet.
- [ ] Contact data — deferred until Phase 5 or explicit request.
