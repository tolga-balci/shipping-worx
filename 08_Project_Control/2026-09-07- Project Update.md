---
title: Project Update
date: 2026-09-07
tags: [air-obfuscation, milestone, housekeeping, monthly-summaries, core-carrier, data-quality]
aliases: [2026-09-07-project-update]
status: reference
source: conversation (2026-09-07)
related: [[2026-09-04 Project Update]]
---

# Project Update

## Reason

First session in a few days. Closed out two carried-over items from an
offline session (status stage confirmation, documentation-merge
verification), wrote comprehensive monthly summaries for July and
August, performed a substantial housekeeping pass across both
`02_Processing` and `06_Datasets` (introducing a new `99_Archive`
structure), and closed out the Air Phase 1 pipeline's last real gap —
`MNG HAVAYOLLARI VE TASIMACILIK` needed onboarding to `core.carrier`,
surfacing a real schema constraint along the way. **Air Phase 1
obfuscation ran to completion today.**

## Carried-over items from the offline session (2026-09-03) resolved

`status_code_id` 590's stage placement — confirmed already correctly
set to stage 4 in the database, no action needed. The Batch 2
documentation-merge question was investigated properly rather than
assumed: found that `Weekly_Plans`/`Tasks` subdirectories no longer
exist at all, and confirmed via `2026-06 Monthly Update.md`'s own
"Status Flag" section that 2 of the 5 originally-holdover files (the
Week 01/Week 02 design-track documents) were genuinely merged in as
"Part 2" of that summary. The other 3 (`Week 01 - Task List.md` and two
`Week 00-*` files) couldn't be verified either way — no trace found
anywhere in the current structure, and no access to the original
content to search for where it might have gone. Confirmed by Tolga as
stale and correctly gone. The two previously-flagged stray files (`,`
and `column`) in `08_Project_Control` were also confirmed removed.

## July and August monthly summaries written

Read all 11 July and 14 August daily updates in full before writing
either summary, rather than rely on recollection, given these become
permanent historical documents. Both follow the same structure as the
existing June summary. July covers Phase 0's completion for both
modes, the directory restructuring, `core.carrier`'s first build, and
the start of Phase 1's port/location/routing layer. August covers
`KARSI POZISYON NO`/`MB/L NO`, two rounds of onboarding that surfaced
real CSV/database drift, ADR 014's full withdrawal, the
`shipper`/`consignee` rename (11 tables, ~65 constraints), vessel/
`SEFER NO`/status/staff obfuscation, and Ocean Phase 1's completion as
a genuine milestone, followed by Air's from-scratch buildout in the
month's final third.

## Directory housekeeping — `99_Archive` established, real drift caught along the way

At Tolga's request, audited `02_Processing/obfuscation/` against
`06_Datasets/Company Data/` for sync, then extended the review to both
directories' full contents. Created a new `99_Archive/` structure
mirroring the original parent paths (`99_Archive/02_Processing/...`,
`99_Archive/06_Datasets/...`) so archived material stays easy to look
up later. No file-delete capability exists on the filesystem
connector — anything meant to be deleted was moved to archive instead
and flagged as a candidate for Tolga to remove permanently himself.

Found and archived: 4 old-named conversion tables in both locations (8
files) that were never actually removed after the 2026-09-04 Ocean
rename; 2 files matching nothing in `config.py` (a legacy Office Script,
a one-time data-prep export); 5 further superseded draft conversion
tables only ever present in `Company Data`, never promoted to the
working copy. A large secondary pass moved `DatabaseTable-*` files and
several reference documents into their own archived subfolders
(`Database Import Completed/`, `Work Completed/`), deleted (moved)
explicitly-temporary and clearly-obsolete files, and handled one real
naming collision correctly (moving an old `Vendor Account Data.xlsx`
out before renaming a different file into that same name).

Separately reviewed `02_Processing` itself: `database/` confirmed
genuinely stale (SQLite legacy artifacts explicitly removed back on
2026-07-17, plus early draft dimension CSVs already superseded by the
real database and `Company Data` originals) and fully archived, with
Tolga confirming the folder itself shouldn't exist at all given
`03_Database/` is the established dedicated location. `sources/`
initially misjudged as an empty legacy relic — Tolga corrected this
directly: it's the live symlink structure and stays untouched.
`scripts/`, `logs/`, `phase0_output/`, `phase1_output/`, and `docs/`
were all confirmed clean or appropriately unused-but-referenced.

A full content comparison (not just filename presence) of all 17
conversion tables shared between the two directories surfaced two
genuine, previously-undetected drifts: `ConversionTable-ERPStaffName.csv`
was missing one row in the master copy (a corrupted-text
duplicate of an existing real person), and `ConversionTable-
ERPVendorName.csv` was missing 6 rows entirely, with the master copy
untouched since 2026-08-20 despite ongoing work in the working copy.
Both fixed by syncing the master to the working copy, treated as
authoritative since it's what the live pipeline actually reads.
Confirmed with Tolga that the Turkish-character mismatches themselves
(missing leading letters, etc.) are correct by design, not something to
clean up — the raw Air/Ocean source files genuinely contain that
corrupted text, so the conversion table has to match it exactly.

## Air Phase 1's last gap closed — `MNG HAVAYOLLARI VE TASIMACILIK` onboarded

A real hard-fail on the new `air_carrier` step. Researched MNG Airlines
properly before proposing anything: confirmed via multiple independent
sources that its real IATA numeric prefix is `716`, matching the exact
format already used for the other 5 airlines in `core.carrier`.
Separately verified `KURYE`→`DHLC` was already correctly in place from
earlier work — no issue there, just confirming before assuming.

The first insert attempt failed on a real check constraint
(`chk_iata_code_only_when_not_scac`) — investigated the actual schema
and the 5 existing airline rows rather than guess at a fix, and found
`core.carrier` has a separate `iata_code` column (holding the 2-letter
designator, e.g. `AA`, `QR`, `TK`) distinct from `carrier_code` (the
numeric IATA prefix). Corrected the insert with `iata_code = 'MB'` and
committed successfully; conversion table updated in both copies to
match.

Tolga separately shared DHL Group's 2023 press release confirming its
acquisition of **MNG Kargo Yurtiçi ve Yurtdışı Taşımacılık** — a
genuinely different legal entity from MNG Airlines despite the shared
"MNG" branding (one is an air cargo carrier, the other a Turkish
parcel/e-commerce delivery company now part of DHL eCommerce). Saved
as a standing design note: if `MNG KARGO` or similar wording referring
to the parcel company ever appears as a raw value in future data, it
must not be conflated with today's `716` airline entry.

## Milestone

**Air Phase 1 obfuscation ran to completion today** — the last known
gap (a missing carrier onboarding) is closed, alongside Ocean's own
clean run from 2026-09-04. Both pipelines are now fully operational
against real production data.

## Open items

- [ ] `core.cargo_status` universal mode-separation redesign — the
      per-mode-column conversion table and dedicated
      `apply_air_status_obfuscation()` are still not built, though the
      one blocking confirmation (`status_code_id` 590's stage) is now
      resolved.
- [ ] `02_Processing/database/` — now empty, needs a manual folder
      deletion (no tool capability for this).
- [ ] Several files in `99_Archive` are genuine delete candidates
      (the legacy SQLite file and its duplicate, a dated source export,
      both `TEMP-*` files, `Contact Data.xlsx`) awaiting Tolga's
      permanent removal.
- [ ] Fact table — still no formal schema.
- [ ] Contact data — deferred until Phase 5 or explicit request.
