---
title: Project Update
date: 2026-08-04
tags: [vendor-onboarding, customer-onboarding, core-location, transshipment, data-quality]
aliases: [2026-08-04-project-update]
status: reference
source: conversation (2026-08-04)
related: [[2026-08-03 Project Update]]
---

# Project Update

## Reason

Two onboarding threads today — a new customer and, discovered mid-run
via a real pipeline failure, three vendors that had never been added to
the database. Both threads surfaced the same underlying issue: CSV
conversion tables drifting out of sync with the database after
DB-only inserts, confirmed on both the vendor and customer sides. A
reusable onboarding checklist was built to close that gap going forward.

## Customer onboarding

A new customer (id 841) was onboarded across `core.customer`,
`customer_location`, `customer_discharge_port`, `customer_freight_terms`,
and `customer_payment_terms`. `customer_inland_transport_mode` was missed
on the initial pass and only caught when the comprehensive verification
query returned an empty terminal-details column — closed out
immediately after.

A verification query joining all six related tables for a single
customer was built and saved as
`03_Database/Validation/01_Customer_Data_Update_Write_Verification.sql`,
reformatted for `psql` (`\x on`/`\x off`) and extended with
`STRING_AGG` to safely handle a customer having more than one terminal
function without silently multiplying rows.

Confirmed the real-name-to-id mapping for this customer already existed
correctly from prior tooling (the Excel add-in) — no correction needed
there.

## Vendor onboarding, discovered via a real pipeline failure

`run_phase1_obfuscation.py` failed on the `load_port` step with 3
unmapped `GONDERICI` values. Investigation traced this to `core.vendor`
missing those three vendor_ids entirely — not merely missing their load
ports, as the error message alone suggested.

Three new locations (in Bilecik, Kırklareli, and Manisa provinces) were
inserted first, as their own transaction, with real `location_id` values
read back from Postgres rather than trusting supplied values that turned
out not to match the database's actual identity-sequence position (a
gap of roughly 23 IDs between what was supplied and what the sequence
would actually produce). All three vendors were then onboarded across
all five vendor-side tables, following the same decoy-identity model
documented below.

## CSV/database drift — confirmed on both sides

Regenerating the vendor load-port conversion table directly from the
database (rather than hand-patching in the three new vendors) surfaced
a wider gap: **7 vendors total** were missing, not 3 — four more had
been onboarded in earlier sessions without the conversion table ever
being regenerated afterward. All were added back in one pass.

The same failure mode recurred hours later on the customer side: the
next full pipeline run failed on `discharge_port` with the new customer
id unmapped, despite `core.customer_discharge_port` already having the
correct row. Both `ConversionTable-CustomerDischargePort.csv` and the
customer-location equivalent had the same drift. Both regenerated
directly from the database, pipeline copies and master copies alike.

## Transshipment gap — same root cause as the 2026-07-30 batch

The next pipeline run failed a third time, now on `transshipment`, with
4 new load/discharge port pairs unmapped. All four involved ports that
already existed individually — the gap was in the specific *pair* never
having occurred together in shipment history before. Hubs were assigned
following the same approach as the original 28-route batch (varied
across carrier-alliance networks, route-only, no deep research
warranted for obfuscated data). The transshipment conversion table grew
from 95 to 99 rows.

## Final state — fully verified

`run_phase1_obfuscation.py` completed cleanly: 1736 rows, 0 errors.
Output was independently cross-checked against every conversion table
involved (load port, discharge port, final destination, transshipment)
— 0 mismatches across all 1736 rows. Both newly-onboarded parties
(the new vendor batch and the new customer) were confirmed present and
correctly obfuscated in the real output, not just assumed from the log.

## Documentation

New procedure document:
`03_Database/Procedures/01_Vendor_and_Customer_Onboarding_Checklist.md`
— required information, step-by-step insert procedure, the
identity-column gotchas already encountered this project, the
verification query shape, and every failure mode hit today. Updated
live as each was discovered rather than batched at the end; now at 8
procedural steps and 6 documented pitfalls.

The core obfuscation workflow was confirmed and documented precisely:
every `core.vendor`/`core.customer` row is a fictional decoy identity —
name, location, port, terms, and (once a contact-details table exists)
contact information — with no relationship to the real party it stands
in for. The real party's name is recorded only in the relevant
name-to-id conversion table. **Specific real-name-to-decoy-id pairings
are treated as confidential and are not written into documentation,
commit messages, or ADRs** — this rule was applied retroactively today
to correct an earlier draft of this same documentation that had
included one such pairing as an illustrative example before the
sensitivity was flagged.

## Open items

- [ ] No `customer_contact` table exists yet — contact details are part
      of the intended decoy model but currently unsupported. Needed
      before contact information can be part of any future onboarding.
- [ ] The onboarding checklist's Step 7 (transshipment pair check)
      cannot be verified proactively — it only ever surfaces as a
      pipeline hard-fail. Worth considering a standalone query that
      checks all existing load/discharge port combinations for a given
      vendor/customer against the transshipment table before running
      the full pipeline, if this keeps recurring.
