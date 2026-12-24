# 2026-12-24 Project Update

Covers 2026-12-22 evening to 2026-12-24. Third-person; Tolga is the project owner. The 2026-12-22 note holds the Phase 0 deduplication story and run 20.

## State At A Glance

| Area | State |
|---|---|
| Phase 0 and 1 | Ocean last run 2026-12-22 (2,572 shipments loaded, 2,552 with a `shipment_key`). Air last run 2026-12-22 (52 rows) |
| Fact tables | Ocean FCL 2,412 rows, ocean LCL 162 rows, 2,552 ocean shipments, air 52 rows. Every stored row has a `shipment_key` |
| Loaders | Both stop when a stored shipment has no match in the new files, in a dry run too (SHWX-00105, ADR 020 section 7) |
| Load history | 22 runs in `metadata.etl_runs`. Run 21 (ocean) and run 22 (air) are dry runs |
| Public repository | Work since 2026-12-17 went in through pull requests #90 to #112. `AGENTS.md` and `CLAUDE.md` stay local |

## SHWX-00105: A Load Stops When A Stored Shipment Has No Match

A load replaces only the shipments named in its files, so a shipment that left the export used to stay in the fact tables unnoticed. Decisions of the project owner, 2026-12-24:

| Question | Decision |
|---|---|
| Rows without a `shipment_key` | Not loaded. The load lists them |
| Dry run | Fails the same way as a real load, and is recorded as a failed dry run |
| Report | Names each unmatched stored shipment, the match rule, the closest shipment in the new files and which of the three parts differ |
| Air loader | Follows the same steps |
| A shipment that changes both position and `shipment_key` | Cannot be matched. The stop is accepted |

Match rule: the same `shipment_id`, or the same booking year, `shipment_key` and cargo number. A new shipment with the same year, key and cargo number replaces the stored one under a new position number. There is no way past a stop: the source data is fixed and the pipeline run again.

Built in PR #112 (merged 2026-12-24): changes in `shipment_load_helpers.py` and both loaders, 9 new scenarios in `test_ocean_load_replace.py` (28 in total) and the new `test_air_load_match.py`. The Run Guide and ADR 020 section 7 are updated.

## The 20 Shipments Without A Key

20 stored ocean shipments (19 FCL rows, 2 LCL rows) had an empty `shipment_key`. Under the new rule they are not loaded, so the first load after the change would have stopped on them. The script `03_Database/Procedures/13_Remove_Ocean_Shipments_Without_Key_2026-12-24.sql` removed them. It was tested on a throwaway cluster, run by Tolga in pgAdmin and committed. A read-only check afterwards matched the expected counts: 2,412 FCL rows, 162 LCL rows, 52 air rows, no row without a key.

Cost: these 20 shipments (about 0.8% of 2,572) are not in the fact tables until the source data carries a `shipment_key` for them. One of them (`20251256910774`) had been restored on 2026-12-22.

## Dry Runs After The Change

| Run | Mode | Result |
|---|---|---|
| 21 | Ocean, files of 2026-12-22 20:37 | Passed. 19 FCL rows and 2 LCL rows without a key listed as not loaded. No unmatched stored shipment. Would delete 2,412 and 162 rows and insert the same counts |
| 22 | Air, file of 2026-12-22 20:37 | Passed. 52 rows, nothing unmatched |

The air dry run printed "deleted" and "inserted" where the ocean one says "would delete" and "would insert". Logged as SHWX-00113 and fixed in a separate pull request.

## SHWX-00119: Power BI Colour Palette

A colour palette for the Power BI report was proposed, checked for colour blindness and logged as SHWX-00119, a child of SHWX-00068, and applied to the report as a theme.

| Role | Hex |
|---|---|
| Ocean FCL | `#1F5FA8` |
| Ocean LCL | `#12A0A0` |
| Air | `#C98412` |
| Banner and headers | `#0B2E4F` |
| Text | `#4A5560` |
| Neutral status | `#6B7480` |
| Page background | `#F3F5F7` |
| Cards | `#FFFFFF` |
| Good | `#3A9D5D` |
| Bad | `#9E1B32` |

The first proposal failed the check on good against bad (green and red), so both status colours and the three series colours were changed. On a white background the revised series colours pass, and so does good against bad. Status colours must not share a chart with series colours and need an icon or text. The neutral colour, the page background and text contrast were not tested. The theme file is `06_Datasets/PowerBI Theme/Shipping-Worx Theme.json`.

Three flag colours were added to the theme afterwards, for the region columns:

| Region | Flag colour | Hex |
|---|---|---|
| TUR | Turkey red | `#E30A17` |
| CAN | Canada red | `#D80621` |
| AUS | Australia blue | `#00008B` |

The two reds cannot be told apart (ΔE 2.4, at least 15 needed), so they are not to share a chart without the region code as a label. Both are also close in meaning to the red used for Bad.

## Open Items

Open tickets: SHWX-00067 (recurring restore drills) and 00068 (parent ticket for the Power BI work). Not decided: pruning old local `shwx-*` branches. The tracker is the source of truth.
