---
title: Monthly Update
date: 2026-08-31
tags: [shipping-worx, monthly-summary, phase-1, milestone, core-shipper, core-consignee, air-obfuscation]
aliases: [2026-08-monthly-update]
status: reference
source: synthesized from daily project updates (2026-08-03 through 2026-08-21)
related: [[2026-07 Monthly Update]], [[2026-09 Monthly Update]]
---

# ShippingWorx — August 2026 Project Update

## Status Flag

The month Phase 1 Ocean obfuscation was finished completely — every
field, every conversion table, the terminology rename from
`vendor`/`customer` to `shipper`/`consignee`, and the long-deferred
output-stage column rename, ending in a full referential-integrity audit
that came back clean. The Air dataset was then started from scratch in
the final third of the month, with its own decoy pools, location work,
and status vocabulary largely built out before month's end.

---

## Part 1 — What Was Actually Built

### KARSI POZISYON NO and MB/L NO, ADR 013, and persisted assignments (3 Aug)

The originally-specified region-code rule for `KARSI POZISYON NO`
(checking both load and discharge country) was verified against real
data and found to conflict on 54% of rows. Discharge-country-only was
tested and found to produce a perfect, non-overlapping partition across
all 10 discharge countries in use — documented as **ADR 013**: Shipping-
Worx is fundamentally import-based, so region reflects the landing
market, not the Turkish/German/Dutch/American load port every shipment
already shares. Both `KARSI POZISYON NO` (three-position rewrite) and
`MB/L NO` (carrier-code-plus-8-random-digits) were built on this basis.

A new requirement surfaced mid-build and was designed for immediately:
duplicate real values (multiple containers on one booking) need the same
assigned replacement, and that consistency has to hold across days, not
just within one run. Built `load_assignment_table()`/
`save_assignment_table()` — the one deliberate exception to the
pipeline's zero-I/O design — and two self-populating assignment files
that grow automatically as new real values appear, rather than needing a
manual update on every hard-fail. A real bug (an unnecessary
`.astype(str)` silently breaking every region lookup) was caught by
running the actual code against real production data in a sandbox, not
by re-reasoning about it. Verified extensively, including confirming two
independent runs produce byte-identical output — the actual point of the
persistence mechanism.

Separately, three new vendors were onboarded across all five
vendor-related tables, catching a wrong LOCODE and an identity-column
insert error (Postgres `GENERATED ALWAYS AS IDENTITY` columns can't be
explicitly set) along the way.

### Customer onboarding, and CSV/database drift confirmed on both sides (4 Aug)

A new customer was onboarded across six related tables (one table,
`customer_inland_transport_mode`, was missed on the first pass and
caught by an empty column in the verification query). A pipeline failure
during this same session traced to `core.vendor` missing three vendor
IDs entirely — not just their load ports, as the error message alone
suggested. Regenerating the vendor conversion table directly from the
database, rather than hand-patching, surfaced a wider gap: 7 vendors
total were missing, not 3 — four more had been onboarded in earlier
sessions without the conversion table ever being regenerated afterward.
The identical failure mode recurred hours later on the customer side and
was fixed the same way. A new procedure document, the Vendor and
Customer Onboarding Checklist, was written live as each failure mode was
discovered.

### ADR 014 investigated and withdrawn; `core.carrier` schema fix (5 Aug)

A carrier/agency-obfuscation initiative was scoped in detail — 35 real
`YURT ICI GEMI ACENTESI` values classified into carrier-owned-agency and
third-party-forwarder candidates — but withdrawn in full before anything
was written to a table or file. Net effect on the schema: zero.

Separately, four new `core.carrier` entries were added, three as
invented placeholders for real forwarders with no verified registry
code. This surfaced a real schema gap: a constraint originally designed
around exactly two verifiable categories (SCAC or IATA) had never
anticipated a third — invented placeholders. Rather than misrepresent
the three new rows as SCAC-verified, the constraint itself was amended
with an explicit, documented exception for `source = 'internal_placeholder'`.

### DHL consolidation, archive fixes, and the shipper/consignee rename (6 Aug)

Investigation into two ambiguous carrier codes (`DMAL`/`DZNA`, both
confirmed to have zero shipment history and dropped) led to a full DHL
consolidation: three previously-separate carrier codes sharing the
generic name "DHL" were resolved to "DHL GLOBAL FORWARDING"
(ocean) and "DHL EXPRESS" (air), with 34 archive rows migrated
accordingly.

The originally-planned `office_code`/`shipment_key` region rename (a
simple string substitution) didn't survive contact with real data — two
additional real values weren't accounted for, and the columns didn't
always agree with each other. Recomputed both directly from
`discharge_port` per ADR 013 instead; verified zero mismatches across
all 111,906 archive rows afterward.

The month's largest structural change: `core.vendor`/`core.customer`
renamed to `core.shipper`/`core.consignee` — 11 tables, every FK column,
and roughly 65 constraints, executed as one atomic transaction after a
backup-and-restore-test dry run. This followed from confirming a real
business distinction: `GONDERICI`/`FATURA KESILEN FIRMA ADI`/`MUSTERI
ADI` are usually but not always the same real entity (measured directly
at 97.9% agreement, with the 2.1% divergence a consistent third-party-
invoicing pattern, not noise) — meaning all three needed to keep
resolving independently against the shipper pool, while `ALICI`
(consignee) is a genuinely separate identity space.

### Documentation catch-up, and vessel obfuscation built ahead of a messy `SEFER NO` (7 Aug)

Closed out the DMAL/DZNA open item and propagated the shipper/consignee
rename into every document that hadn't caught up (ADRs, the onboarding
checklist, both saved validation queries) — plus two further archive
consistency fixes discovered along the way (`customer_id`/`vendor_id`
columns had never been renamed to match the tables they now pointed at;
`feeder_origin_etd`/`master_bl` renamed to match established naming).

`SEFER NO` (voyage number) was investigated first per the original plan,
but its real-world format proved too structurally inconsistent (at least
9 distinct patterns, some with a genuine direction letter, others with a
coincidental one embedded in an unrelated carrier prefix) for a reliable
per-character rule. Vessel name obfuscation was built instead — smaller,
cleaner, and independently identifiable via public AIS tracking. A key
discovery avoided duplicate work: the archive's own
`mother_vessel_name` already held decoy names from prior work: what was
actually needed was the forward-looking conversion table for the live
pipeline, built by combining and reconciling three existing draft
sources (287 real vessels, 0 collisions).

### `SEFER NO` and vessel gap-filling completed (10 Aug)

`SEFER NO` obfuscation was built after all: every digit randomized,
every other character left untouched, sidestepping the earlier
direction-letter ambiguity entirely rather than trying to resolve it.
Persisted cross-run, same pattern as `MB/L NO`/`KARSI POZISYON NO`. A
real file-format bug (the carrier-name conversion table had silently
become tab-delimited with no BOM) was caught and fixed mid-session.

Testing vessel obfuscation against real current data immediately
surfaced a significant gap: the table built a few days earlier (from the
historical archive) covered only 54 of 180 distinct vessels in a live
file — 126 missing, since which vessel serves a given voyage rotates far
more than the archive's historical window suggested. All 126 were
researched and added, with 2 genuine typos and 3 formatting variants
caught and mapped to existing decoys rather than duplicated.

### Cargo status/stage obfuscation, with a major data-quality correction (11 Aug)

`core.cargo_stage` (4 rows) and `core.cargo_status` (26 rows, explicit
gapped primary keys per direction) built from two reference files.
Before building the obfuscation step itself, cross-checking the
reference file's truncated status text against real production data
found only 2 of 11 exact matches — flagged explicitly rather than
building a lookup table known to fail on 82% of real values. The
reference file was corrected against real data across two rounds of
review, reaching 11/11 before `apply_status_obfuscation()` was built and
verified. A real-data validation joined the obfuscated output against
the new stage hierarchy, confirming a sensible business result: 88.9% of
active shipments were already at the post-sail/invoicing stage.

### Staff obfuscation, new locations, and a pre-built decoy pool (13 Aug)

`office_code` confirmed always blank in raw source and fully derivable
from `shipment_key`'s suffix — dropped from pipeline output, noted for a
future `GENERATED` column instead of being manually carried through.

Staff obfuscation designed with real HR-data implications in mind
(salary/training records planned for a later phase, needing a stable
`staff_id`): one shared `core.staff` table with two role-playing views,
confirmed necessary since 8 of 15 real staff appear in both roles across
different shipments. A `preferred_name_source` check-constrained column
plus a `GENERATED` `preferred_name` column handles staff who go by their
first vs. middle name. Decoys generated avoiding any real-name-component
reuse, catching two near-collisions before finalizing.

Separately: 4 missing locations added (with one further LOCODE
correction, `TRBOR`→`TRBNI` for Bornova), and — a first for the project
— 10 decoy shipper identities were pre-built at once specifically so
future vendors could draw from a reserve pool rather than needing a
fresh decoy crafted reactively each time. One proposed ID was caught
colliding with a real existing shipper before anything was built. A
vendor conversion-table drift was found and fixed (a `shipper_id`
pointing to a row that didn't exist in the database at all), 13 new
vessel decoys added with zero collisions, and one new transshipment
route added by matching an already-consistent pattern (all 5 other
Turkey→Vancouver routes used the same hub) rather than picking
arbitrarily.

### `YURT ICI GEMI ACENTESI` → real `core.carrier` codes (14 Aug)

Unlike every decoy-identity step so far, this field needed real
company/SCAC resolution, the same way `HAT ADI`/`MB/L NO` already
worked. Of 35 real agency values, 19 resolved via existing/cross-checked
entries; the remaining 13 were researched individually — 4 confirmed
via real-world corroboration, 2 genuine ambiguities resolved directly
by Tolga, and the rest built as documented invented placeholders. A
separate, serious drift issue was found and fixed while doing this: the
master copy of the carrier conversion table had been stuck at its
original 9-row state since the file was first created, never once
updated through weeks of subsequent carrier work.

### `discharge_port_agent`, operations/branch, and `core.job_type` (17 Aug)

`discharge_port_agent` built as a direct value copy rather than a
lookup — confirmed first that the raw discharge-agent field is ~98%
blank placeholder text, and that the actual business rule is simpler
than the raw data suggests (whichever entity handles the load port also
handles discharge). `core.branch`/`core.operations_group` built after
catching two real data issues (a branch code that didn't exist in the
reference table; one branch code silently representing two different
named entities). A new partial-substitution obfuscation mechanism was
built for `IS TIPI`/job type, the first departure from the pipeline's
otherwise-universal hard-fail policy — and a real type-upcasting bug
(replaced values silently becoming float while untouched values stayed
int) was caught and fixed during testing. `core.work_type` was renamed
to `core.job_type` mid-session after confirming "job" is the actual
freight-forwarding-industry term (CargoWise treats it as a standard
dimension), executed as a full-consistency rename across the database,
conversion table, and every code reference.

### Ocean Phase 1 completed — milestone (18 Aug)

A full referential-integrity audit — every obfuscated field checked
against its target `core.*` table's live data, for the first time all
together in one pass rather than individually — came back completely
clean. Auditing the column-rename mapping file surfaced a genuine,
previously-undetected gap: `HAT ADI` had only ever been used as a lookup
key (by `MB/L NO`), never itself obfuscated, despite `core.carrier`
existing specifically for this field. Built with a genuine reverse-order
dependency (must run after `MB/L NO`, not before, since `MB/L NO` reads
`HAT ADI`'s real text as its own lookup key) and verified precisely.

The long-deferred output-stage column rename was finally built —
deliberately not registered as a normal obfuscation step, since it
restructures the entire column set rather than replacing values within
existing ones. Hard-fails in both directions (unexpected column present,
expected column missing) were tested explicitly. A real production run
confirmed clean: 1,822 rows, 41 columns collapsed to 28, full
referential integrity holding under the final canonical column names.
**Ocean Phase 1 obfuscation was complete, end to end** — 17 obfuscation
steps plus the output-stage rename, with the real production output file
exactly matching what the eventual fact table would need.

### Air dataset started from scratch (19–21 Aug)

A full gap audit against the real Air Phase 0 output found real,
Air-specific problems worth solving fresh rather than assuming Ocean's
patterns transferred directly: several staff names were badly corrupted
Turkish text (missing letters, not just diacritics), Air's version of
the local/overseas-agent field held genuinely real company data (unlike
Ocean's, confirmed meaningless placeholder text), and Air's status
vocabulary shared almost no overlap with Ocean's despite reusing the
same conversion table.

Staff, vendor, and customer gaps were closed, with a genuine mistake
caught and fixed mid-build: an early attempt keyed new staff conversion-
table entries to the *corrected* real names rather than the actual raw,
corrupted text appearing in the source file, which would have
hard-failed on every real row. `core.location` picked up 34 new entries
across two batches — international destinations and Turkish provinces —
catching the same real mistake pattern twice along the way: a smaller
place (a terminal, a town) had been wrongly assigned its province
capital's own UN/LOCODE (`Asyaport`/`TRTEK` should have been Tekirdağ
city; `Bor`/`TRNIG` should have been Niğde city). Both corrected with no
downstream impact, since every conversion table only ever references
`location_id` numerically.

`core.airport` (56 rows) was built for Air's departure-side airports,
catching a consistent IATA/ICAO column swap across the entire source
file before building anything, and switching to proper decimal-degree
coordinates rather than the source's DMS text. one Chicago agency's
real SCAC code was researched and confirmed to already exist in
`core.carrier` under a related corporate name, once the ambiguity was
checked rather than assumed. Seven more real locations were researched
and added (with four further requested locations correctly declined,
since they were administrative regions without their own UN/LOCODE —
the same reasoning as the Tekirdağ/Niğde corrections).

A richer, more detailed consignee dataset — full address, freight
terms, transport mode, payment terms — was reviewed against all 6
existing consignee-related tables and found to need nothing structurally
new, though it surfaced one real correction (three decoy names had been
reassigned different IDs than originally proposed) and confirmed a
design question wasn't an error (identical location/discharge-port
values for all 10 new consignees, since the richer dataset showed
exactly one physical address per company). It also surfaced a new,
previously out-of-scope gap: contact names, phones, and emails with no
table to hold them — considered, partially built, then explicitly
deferred again once the real scope (backfilling every existing company,
with no CRM timeline to justify it) became clear.

Air's status vocabulary was worked out properly: two stage names were
renamed to be mode-neutral (no longer Ocean-specific wording), and a
mode-based `status_code_id` range convention was agreed (Ocean 100–399,
Air 400–599, Ground 600+ if it happens) and refined through discussion
to the final ID placement. A vendor/customer→shipper/consignee
terminology rename across the whole codebase was considered in detail —
research surfaced a real landmine (ADR 014's "customer" role is
genuinely distinct from "consignee," not just legacy naming) before the
rename was ultimately declined for now.

## Open Items Carried Into September

- `core.consignee_contact`/`core.shipper_contact` — explicitly deferred
  until Phase 5 or a specific request, despite real contact data having
  been provided for some new consignees.
- Fact table — still no formal schema, though several `GENERATED`
  columns are already earmarked for it.
- The Air Phase 1 pipeline itself (the actual `run_phase1_air_obfuscation.py`
  runner and remaining Air-specific obfuscation steps — `HAVAYOLU`,
  `MAWB NO`, `YURT DISI ACENTE`, load/discharge airport, `KARSI POZISYON
  NO`) — extensive data-side preparation complete, code not yet written
  by month's end.
- Vendor/customer→shipper/consignee terminology rename — considered and
  declined, findings saved in case it's revisited.
