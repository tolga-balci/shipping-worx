# 2026-12-24 Project Update

Covers 2026-12-22 evening to 2026-12-24. Third-person; Tolga is the project owner. The 2026-12-22 note holds the Phase 0 deduplication story and run 20.

## State At A Glance

| Area | State |
|---|---|
| Phase 0 and 1 | Ocean last run 2026-12-22 (2,572 shipments loaded, 2,552 with a `shipment_key`). Air last run 2026-12-22 (52 rows) |
| Fact tables | Ocean FCL 2,412 rows, ocean LCL 162 rows, 2,552 ocean shipments, air 52 rows. Every stored row has a `shipment_key` |
| Loaders | Both stop when a stored shipment has no match in the new files, in a dry run too (SHWX-00105, ADR 020 section 7) |
| Load history | 22 runs in `metadata.etl_runs`. Run 21 (ocean) and run 22 (air) are dry runs |
| Power BI | First page finished (SHWX-00118) on the new date table `core.calendar_date` (SHWX-00116), with a color theme (SHWX-00119). The parent ticket SHWX-00068 stays open |
| Public repository | Work since 2026-12-17 went in through pull requests #90 to #121. `AGENTS.md` and `CLAUDE.md` stay local |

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

## SHWX-00116: Date Table core.calendar_date

The Power BI report needs one date table that every date column can point to. It lives in the database, not in the report, so that other tools can use it too. Pull request #117, merged 2026-12-24.

| Property | Value |
|---|---|
| Range | 4,017 days, 2025-01-01 to 2035-12-31 |
| Weeks | Monday start, ISO week and ISO year |
| Financial year | Driven by one setting (`fy_start_month`, currently 1, so it equals the calendar year) |
| Names | English and Turkish month and day names |
| Text labels | `year_month` such as 2026-01 and `iso_week_label` such as 2026-W01, zero-padded |
| Holidays | Not included. Parked until "regional" is defined and a source is chosen |

The script `03_Database/Schema/10_core_calendar_date.sql` was tested on a throwaway cluster: every row matched the Python calendar, a second run changed nothing, and a trial with an April start month gave the expected financial quarters. Tolga ran it in pgAdmin. A read-only check afterwards matched: 4,017 days, no gaps, 132 months, `mcp_reader` can read the table, and every FCL sail date is found in it. 35 FCL rows have a blank sail date, so they match no calendar day.

## SHWX-00118: First Power BI Page

The first page of the Power BI report is finished and closed. It is an overview: a banner with the totals and three region columns for TUR, CAN and AUS, without FCL and LCL detail. The report reads the database through a 64-bit system DSN (ODBC, Import mode) as the read-only role `mcp_reader`. The report file stays on the local machine and is kept private until the final version.

| Decision | Choice |
|---|---|
| Region | The last three characters of `shipment_key` (ADR 013, the discharge-port country) |
| Shipments | Distinct `shipment_id`. A shipment with both FCL and LCL rows counts once |
| Keys | Distinct `shipment_key`. The business tracks keys |
| Default date | `feeder_sail_date` (ocean) and `departure_date` (air), joined to `core.calendar_date`. Booking date is an inactive relationship |
| Blank dates | Stay blank. They drop out of the page once the date slicer is touched, so a card shows how many there are |
| Mixed shipments | 11 shipments (all AUS) have both FCL and LCL rows. This is valid under ADR 020 and stays as it is. The page notes them |
| History archive | Where it overlaps the fact tables (November and December 2025), the archive wins. Not joined yet |

An "About this data" card shows Data as of (the newest source export, 2026-12-17 07:05), 35 shipments with no date and 11 mixed shipments. The date slicer ends at the newest shipment date, 2026-12-15.

The page matched the database with the slicer untouched:

| Region | Shipments | Keys | Ocean shipments | Ocean keys | Air shipments | Air keys |
|---|---|---|---|---|---|---|
| TUR | 1,300 | 1,294 | 1,249 | 1,245 | 51 | 49 |
| CAN | 852 | 849 | 851 | 848 | 1 | 1 |
| AUS | 452 | 329 | 452 | 329 | 0 | 0 |
| All | 2,604 | 2,472 | 2,552 | 2,422 | 52 | 50 |

Ocean and air counts add up to the totals in every row (for example TUR keys 1,245 + 49 = 1,294), and the three regions add up to the overall 2,472 keys.

## SHWX-00119: Power BI Color Palette

A color palette for the Power BI report was proposed, checked for color blindness and logged as SHWX-00119, a child of SHWX-00068, and applied to the report as a theme (pull request #120).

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

The first proposal failed the check on good against bad (green and red), so both status colors and the three series colors were changed. On a white background the revised series colors pass, and so does good against bad. Status colors must not share a chart with series colors and need an icon or text. The neutral color, the page background and text contrast were not tested. The theme file is `06_Datasets/PowerBI Theme/Shipping-Worx Theme.json`.

Three flag colors were added to the theme afterwards, for the region columns:

| Region | Flag color | Hex |
|---|---|---|
| TUR | Turkey red | `#E30A17` |
| CAN | Canada red | `#D80621` |
| AUS | Australia blue | `#00008B` |

The two reds cannot be told apart (ΔE 2.4, at least 15 needed), so they are not to share a chart without the region code as a label. Both are also close in meaning to the red used for Bad.

## Open Items

Open tickets: SHWX-00067 (recurring restore drills) and 00068 (parent ticket for the Power BI work). Not decided: pruning old local `shwx-*` branches. The tracker is the source of truth.
