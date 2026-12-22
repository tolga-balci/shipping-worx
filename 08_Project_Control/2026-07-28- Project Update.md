---
title: Project Update
date: 2026-07-28
tags: [port-obfuscation, core-location, data-quality, postgresql]
aliases: [2026-07-28-project-update]
status: reference
source: conversation (2026-07-28)
related: [[2026-07-20 Project Update]]
---

# Project Update

## Reason

Follow-on to the load_port obfuscation work from 2026-07-20: verifying
`ConversionTable-PortLoadDischargeTransship.csv` coverage against
`core.vendor_load_port` and `core.customer_discharge_port` ahead of
building the `VARIS LIMANI` (discharge_port) obfuscation step, and
resolving data-quality issues surfaced along the way.

## What was done

**CSV coverage check.** `ConversionTable-PortLoadDischargeTransship.csv`
was confirmed to be a complete, exact match (67 of 67 routes) against
`history.shipments_archive` — every `load_port`/`discharge_port`/
`transshipment_port` triple with recorded shipment history is already
present in the CSV.

**Gap analysis.** Of 29 distinct `vendor_load_port` locations and 23
distinct `customer_discharge_port` locations, several had no matching
route in the CSV. Cross-checking against `shipments_archive` narrowed
this to genuine gaps — locations with vendors/customers assigned but
zero shipment history:

- Load ports: Evyap (6 vendors), Tampa Bay (1), Trabzon (2), Yarımca (3),
  Yılport (4)
- Discharge ports: Los Angeles (1 customer), New York (2), Osaka (1),
  Port Botany (2)

**Naming inconsistencies resolved.** Two of the apparent gaps turned out
to be naming mismatches rather than missing data, confirmed via matching
LOCODE against the archive:

- `core.location` location_id 12 was `New Ark` (LOCODE `USEWR`); archive
  and CSV use `Newark`. Corrected in `core.location`.
- `core.location` location_id 323 was `Shenzen` (LOCODE `CNSZX`); archive
  and CSV use `Shenzhen`. Corrected in `core.location`.

**Transshipment typo corrected.** The Aliağa → Vancouver route had
`transshipment_port` recorded as `Pusa` (35 rows) instead of `Pusan`.
Scope confirmed as isolated to this single route before any change.
Corrected in both `ConversionTable-PortLoadDischargeTransship.csv` and
`history.shipments_archive` — the latter treated as a deliberate ADR_003
exception (frozen archive), with the row count verified via the read-only
`mcp_reader` role both before and after the `UPDATE`.

**Carrier list captured.** Unique `HAT ADI` values pulled from
`Ocean-20260719.xlsx`: MSC, CMA CGM LINE, OOCL, TURKON LINE, ZIM LINE,
HAPAG LLOYD, OCEAN NETWORK EXPRESS LINE, MAERSK LINE, MEDKONLINES. Noted
this is a narrower, vessel-operator-only list than `mother_carrier_name`
in `shipments_archive`, which mixes actual carriers with freight
forwarders — relevant because transshipment routing follows the carrier's
network, not the forwarder's.

## Anomaly flagged for later review

`history.shipments_archive` shows Chicago, Houston, Newark, and Sydney
used historically as `discharge_port`, but none of the four currently
exist in `core.customer_discharge_port`. Not addressed today — separate
from the load_port/discharge_port gap-filling task in progress.

## Open items

- [x] Build the `VARIS LIMANI` (discharge_port) obfuscation step —
      completed 2026-07-30, along with `final_destination` and
      `transshipment` in the same session. See the 2026-07-30 update.
- [x] Once `VARIS LIMANI` obfuscation runs, identify which of the 5
      load_port / 4 discharge_port gap locations above have live
      shipments, then research carrier-specific transshipment ports for
      those routes only (using the 9-carrier list captured above) —
      completed 2026-07-30. 12 of the 29 unmapped routes that surfaced on
      the first live Phase 1 run did involve these exact gap locations
      (Evyap, Yarımca, Yılport, New York, Osaka, Port Botany), confirming
      the prediction here. Carrier-specific research was explicitly
      descoped on 2026-07-30 (obfuscated data doesn't warrant it) in favor
      of route-only hubs deliberately varied across carrier-alliance
      networks. See the 2026-07-30 update for the full route list and
      hub assignments.
- [x] Review whether Chicago, Houston, Newark, and Sydney should be added
      to `core.customer_discharge_port` given historical usage in
      `shipments_archive` — **resolved 2026-07-30, not a gap.** All 5
      customer/port combinations involved (104->Chicago, 952->Houston,
      678->Newark, 264->Sydney, 554->Sydney) already have a different,
      current discharge port on file (New York, Los Angeles, New York,
      Port Botany, Port Botany respectively). This is expected ADR_003
      Type-1 "latest only" behavior — the dimension correctly holds only
      the current relationship; the archive correctly retains the full
      history including superseded ports. No backfill needed.
