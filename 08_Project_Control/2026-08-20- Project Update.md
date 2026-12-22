---
title: Project Update
date: 2026-08-20
tags: [air-obfuscation, core-airport, core-location, core-consignee, data-quality]
aliases: [2026-08-20-project-update]
status: reference
source: conversation (2026-08-20)
related: [[2026-08-19 Project Update]]
---

# Project Update

## Reason

Continued Air onboarding: closed out the vendor gap, built the airport
table, resolved one Chicago agency's carrier code, added 7 more
real international locations (correctly declining 4 more that don't
have their own UN/LOCODE), and began reviewing a much richer consignee
dataset that surfaced a real correction needed and a new open
question.

## Vendor gap closed

4th `shipper_id` confirmed (`2274`). All 4 (`7902`, `4915`, `6538`,
`2274`) verified unused before mapping — none appeared as a value
anywhere in the existing vendor conversion table. All 4 real vendor
names added to `ConversionTable-ERPVendorName.csv` (both copies).

## Airport table built — corrected a real header-swap in the source

Before building anything, verified the pattern across all 56 rows
rather than trust the source file's column labels: `IATA_Code` and
`ICAO_Code` were consistently swapped (the column labeled `IATA_Code`
held 4-letter `LT`-prefixed values — real ICAO format — and vice
versa). Built `core.airport` with correctly-labeled columns rather
than propagate the mislabeling. Also switched `latitude`/`longitude`
to proper `NUMERIC` decimal-degree columns rather than the source's DMS
text format, more directly usable by BI/mapping tools. All 51
referenced `location_id`s verified to exist before building. 56 rows
inserted and independently verified, including confirming multi-airport
cities (Istanbul, Antalya, Balıkesir, Çanakkale, Muğla) correctly share
one `location_id` each.

## One Chicago agency resolved

Researched rather than guessed: confirmed via multiple independent
customs-record sources that the group's real SCAC is `OERT` — which
already existed in `core.carrier`, but under a different-sounding name
(`ORIENT EXPRESS CONTAINER (HK) CO.`). Flagged this ambiguity rather
than assuming either way; Tolga confirmed both are the same corporate
group (OEC Group was founded in Taiwan as Orient Express Container;
the Hong Kong and Chicago entities are regional branches of the same
parent). Reused the existing code — no new `core.carrier` row needed,
just a new `ConversionTable-ERPCarrierName.csv` entry.

## 7 more real locations added, 4 correctly declined

Researched real UN/LOCODEs for 11 requested locations. Confirmed 7 are
genuine places with real codes (Valparaíso `CLVAP`, Gdańsk `PLGDN`,
Bangkok `THBKK`, Johannesburg `ZAJNB`, Madrid `ESMAD`, Milan `ITMIL`,
Monterrey `MXMTY`) and inserted them. The other 4 (`Pomeranian`,
`Gauteng`, `Lombardy`, `Nuevo León`) are administrative regions, not
specific places — UN/LOCODE doesn't assign them their own code; each
only appears in their capital city's *subdivision* field (confirmed
directly for two of the four). Recommended against creating separate
rows for these, the same reasoning as the `Tekirdağ`/`Niğde`
corrections yesterday — later confirmed by a much richer dataset (see
below), which turned out to use these region names as ordinary
address/state fields, not as distinct locations at all.

## Rich consignee dataset review — one real correction needed, one new gap surfaced

Reviewed a detailed 10-row consignee dataset (full address, freight
terms as Incoterm codes, transport mode, payment terms, two named
contacts per company) against all 6 existing consignee-related tables.
Confirmed nothing structurally missing for the fields those 6 tables
already cover — `freight_term_id` values all resolve to real
`core.incoterms` rows, `KRPUS`/`DEMUC` and their `location_id`s already
exist.

**Real correction needed**: the three decoy names proposed yesterday
(`Crestwood Trading`, `Harborlight Distributors`, `Silverline
Procurement`) were confirmed as correct, but assigned *different*
`consignee_id`s (754, 214, 125) than originally proposed (85, 606,
970) — meaning yesterday's `ConversionTable-ERPCustomerName.csv`
entries now point at IDs that were never created and need correcting.
Not yet applied — flagged, pending the open question below.

**Clarified, not an error**: every one of the 10 rows has
`consignee_location` and `consignee_discharge_port` pointing at the
identical `location_id`. Raised as a question rather than assumed;
confirmed by the richer dataset itself, which has exactly one physical
address per consignee — there's nothing else to point the second table
at.

**New gap surfaced**: the richer dataset includes contact names,
phone numbers, emails, and ZIP/postal codes — none of which have
anywhere to live in the current schema. This maps directly onto
`customer_contact`, an item logged as deferred much earlier in the
project ("revisit only if CRM data comes into scope"). That data has
now effectively arrived. Awaiting Tolga's decision: build
`core.consignee_contact` now, or continue deferring and populate only
the existing 6 tables for this batch.

## Open items

- [ ] Fix `ConversionTable-ERPCustomerName.csv`'s three entries to
      point at the corrected `consignee_id`s (754/214/125, not
      85/606/970).
- [ ] Decide on `core.consignee_contact` (new table) vs. continuing to
      defer contact/ZIP data.
- [ ] Build the full consignee transaction across all 6 tables once
      the above is settled.
- [ ] `YURT DISI ACENTE`'s carrier_code entries for the remaining
      genuine third-party agents (still only one resolved).
- [ ] Air status stage assignments not yet confirmed.
- [ ] `SAVANNA CREST TRADING` (existing consignee, id 841) needs its
      6-table data backfilled — Lagos already exists in `core.location`
      (id 321), so this is straightforward once the contact-table
      question is settled.
