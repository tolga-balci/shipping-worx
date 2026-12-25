# ADR 023 - Reporting Rules Live In Database Views

- **Status:** Accepted
- **Date:** 2026-12-25
- **Scope:** schema `reporting`, `03_Database/Schema/11_reporting_customer_views.sql`, the Power BI report
- **Related:** ADR 015 (phase definitions), ADR 020 (mixed shipments)
- **Ticket:** SHWX-00123 (parent SHWX-00068)

## 1. Context

The Customers page compares the last 12 months with the period before. The fact tables start in November 2025, so the earlier period has to come from `history.shipments_archive`. Joining the two needs business rules: a cutover date, the meaning of "customer", how to count archive containers and how to convert containers to TEU.

Those rules need a home: inside the Power BI file (Power Query) or in the database (views).

## 2. Options Considered

| Criterion | Database view | Power Query |
|---|---|---|
| Role of Power BI | Presentation and measures | Also integrates sources |
| Home of the rules | A script in the repository | The `.pbix`, which is private |
| Testing | Throwaway PostgreSQL cluster | By eye in Power BI |
| Verification | The view can be queried and compared with report cards | Only a copy of the query can be tested |
| Reuse from Excel, Python or another report | Yes | No |
| Cost | A script to run, a grant and this record | None beyond pasting |

## 3. Decision

Rules that combine or reshape sources live in views in a new schema, `reporting`. Power BI holds relationships, measures that react to filters, and visuals. Transform data as far upstream as possible and as far downstream as necessary.

Reuse from Excel and Python decided it.

| Layer | Holds |
|---|---|
| `reporting` views | Source cutover, customer definition, distinct containers, TEU |
| DAX | Last 12 months, prior period, new, lost, declining, top 10 |

The first views are `reporting.customer_volume`, `reporting.customer` and `reporting.account_manager`.

## 4. Rules In The Views

| Rule | Value |
|---|---|
| Customer | Consignee. On the 53 shipment keys found in both sources, the archive consignee ID equals the fact `consignee_id` in all 53 |
| Cutover | Archive up to 2025-12-31, fact tables from 2026-01-01 |
| Archive TEU | Each shipment key and container ID counted once. Equals fact TEU on all 53 shared keys (210 and 210) |
| Air | 0 TEU; counts towards shipment keys |
| Account manager | Fact rows only; the archive has none |
| Data as of | Newest export across the three fact tables. The first version read ocean FCL only, which would have left out newer LCL or air rows |

## 5. Consequences

- Excel, Python and Power BI read the same answer with the `mcp_reader` role.
- The cutover drops the November and December 2025 fact rows from these views. The two sources hold mostly different shipments in those months, so adding them would inflate both.
- The prior period is about 11.5 months, because the archive starts 2025-01-02.
- A rule change is a new run of the script, by hand in pgAdmin.
- The views are not materialized. At about 112,000 archive rows this needs no extra step.
- The first report page still reads the fact tables directly. Moving it to views is not part of this decision.

## 6. Verification

The script was run twice on a throwaway PostgreSQL cluster with made-up rows: a repeated container counted once, rows on the wrong side of the cutover and rows without a date left out, and `mcp_reader` able to read. The view body, run read-only on the live database, returned 7,312 lines, 7,339 TEU in the last 12 months and 8,679 TEU before, data as of 2026-12-17.

The throwaway run covered the first version of the script. The later change to the data-as-of date was not run there; it was checked on the live database after the commit: the view reads all three fact tables and returns 7,312 lines, data as of 2026-12-17. The Power BI page built on these views shows the expected card values.
