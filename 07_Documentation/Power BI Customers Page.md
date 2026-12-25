# Power BI Customers Page (SHWX-00123)

Leadership page: top 10 customers, top 10 share, new, lost and declining customers, account manager split.

## Rules

| Rule | Value |
|---|---|
| Customer | Consignee (`consignee_id`) |
| Sources | `history.shipments_archive` up to 2025-12-31; `fact.*` from 2026-01-01 |
| Unit | TEU for ocean (20FT = 1, 40FT = 2). Air adds shipment keys and no TEU |
| Archive TEU | Each shipment key and container ID counted once |
| Data as of | Newest `source_manifest_timestamp` across the three fact tables |
| Last 12 months | 12 months ending on the data-as-of date |
| Prior period | Everything before that; about 11.5 months, as the archive starts 2025-01-02 |
| New | Shipments in the last 12 months, none before |
| Lost | Shipments before, none in the last 12 months |
| Declining | Active in both, TEU down 25% or more |
| Blank sail or departure date | Left out |

## Database Views

The rules above live in the views of `03_Database/Schema/11_reporting_customer_views.sql` (ADR 023). Run that script in the pgAdmin Query Tool as `postgres`, check the last row, then `COMMIT;`. Excel and Python can read the same views with `mcp_reader`.

## Power Query

Home -> Get data -> Blank query -> Advanced Editor. Rename each query as shown. Use the existing `mcp_reader` credential. Approve the native query when Power BI asks.

### Customer Volume

```powerquery
let
    Source = Odbc.Query("dsn=WSL2_PostgreSQL", "select * from reporting.customer_volume"),
    Typed = Table.TransformColumnTypes(Source, {
        {"consignee_id", Int64.Type},
        {"shipment_key", type text},
        {"sail_date", type date},
        {"teu", type number},
        {"account_manager_id", Int64.Type},
        {"source", type text},
        {"as_of_date", type date}
    })
in
    Typed
```

### Customer

```powerquery
let
    Source = Odbc.Query("dsn=WSL2_PostgreSQL", "select * from reporting.customer")
in
    Source
```

### Account Manager

```powerquery
let
    Source = Odbc.Query("dsn=WSL2_PostgreSQL", "select * from reporting.account_manager")
in
    Source
```

**`account_manager_id` is empty on every archive row** (5,038 of 7,312 rows), because the archive has no account manager. All fact table rows have one. In the last 12 months this is 99 TEU of 7,339 (18 to 31 December 2025). The manager table hides the blank row, so its total can be lower than the TEU card.

## Relationships

All one-to-many, single direction. Delete any other relationship Power BI creates on these three tables.

| From | To |
|---|---|
| `Customer[consignee_id]` | `Customer Volume[consignee_id]` |
| `Account Manager[account_manager_id]` | `Customer Volume[account_manager_id]` |
| Date table `[calendar_date]` | `Customer Volume[sail_date]` |

## DAX Measures

Create one at a time in the `_Measures` table (display folder `Customers`).

```dax
Last 12 Months End Date = CALCULATE ( MAX ( 'Customer Volume'[as_of_date] ), ALL ( 'Customer Volume' ) )
```

```dax
Last 12 Months Start Date = EDATE ( [Last 12 Months End Date], -12 ) + 1
```

```dax
TEU Last 12 Months =
VAR StartDate = [Last 12 Months Start Date]
VAR EndDate = [Last 12 Months End Date]
RETURN
    CALCULATE (
        SUM ( 'Customer Volume'[teu] ),
        KEEPFILTERS ( 'Customer Volume'[sail_date] >= StartDate && 'Customer Volume'[sail_date] <= EndDate )
    )
```

```dax
TEU Prior Period =
VAR StartDate = [Last 12 Months Start Date]
RETURN
    CALCULATE (
        SUM ( 'Customer Volume'[teu] ),
        KEEPFILTERS ( 'Customer Volume'[sail_date] < StartDate )
    )
```

```dax
Shipment Keys Last 12 Months =
VAR StartDate = [Last 12 Months Start Date]
VAR EndDate = [Last 12 Months End Date]
RETURN
    CALCULATE (
        DISTINCTCOUNT ( 'Customer Volume'[shipment_key] ),
        KEEPFILTERS ( 'Customer Volume'[sail_date] >= StartDate && 'Customer Volume'[sail_date] <= EndDate )
    )
```

```dax
Shipment Keys Prior Period =
VAR StartDate = [Last 12 Months Start Date]
RETURN
    CALCULATE (
        DISTINCTCOUNT ( 'Customer Volume'[shipment_key] ),
        KEEPFILTERS ( 'Customer Volume'[sail_date] < StartDate )
    )
```

```dax
TEU Change % = DIVIDE ( [TEU Last 12 Months] - [TEU Prior Period], [TEU Prior Period] )
```

```dax
Customer Status =
VAR KeysNow = [Shipment Keys Last 12 Months]
VAR KeysBefore = [Shipment Keys Prior Period]
VAR TeuNow = [TEU Last 12 Months]
VAR TeuBefore = [TEU Prior Period]
RETURN
    IF (
        HASONEVALUE ( 'Customer'[consignee_id] ),
        SWITCH (
            TRUE (),
            KeysNow > 0 && KeysBefore = 0, "New",
            KeysNow = 0 && KeysBefore > 0, "Lost",
            TeuBefore > 0 && TeuNow <= 0.75 * TeuBefore, "Declining",
            KeysNow > 0, "Steady"
        )
    )
```

```dax
Active Customer Count =
COUNTROWS ( FILTER ( VALUES ( 'Customer'[consignee_id] ), [Shipment Keys Last 12 Months] > 0 ) )
```

```dax
New Customer Count =
COUNTROWS ( FILTER ( VALUES ( 'Customer'[consignee_id] ), [Customer Status] = "New" ) )
```

```dax
Lost Customer Count =
COUNTROWS ( FILTER ( VALUES ( 'Customer'[consignee_id] ), [Customer Status] = "Lost" ) )
```

```dax
Declining Customer Count =
COUNTROWS ( FILTER ( VALUES ( 'Customer'[consignee_id] ), [Customer Status] = "Declining" ) )
```

A visual filter on a measure takes two conditions at most, so the attention table filters on a flag instead of three status values.

```dax
Customer Needs Attention =
IF ( [Customer Status] IN { "New", "Lost", "Declining" }, 1 )
```

The account manager trend compares the last 3 months with the 3 months before. The 12-month prior period cannot be used here, as the archive has no account manager. TEU only; a change within 10% either way counts as flat.

```dax
TEU Last 3 Months =
VAR EndDate = [Last 12 Months End Date]
VAR StartDate = EDATE ( EndDate, -3 ) + 1
RETURN
    CALCULATE (
        SUM ( 'Customer Volume'[teu] ),
        KEEPFILTERS ( 'Customer Volume'[sail_date] >= StartDate && 'Customer Volume'[sail_date] <= EndDate )
    )
```

```dax
TEU Previous 3 Months =
VAR EndDate = EDATE ( [Last 12 Months End Date], -3 )
VAR StartDate = EDATE ( [Last 12 Months End Date], -6 ) + 1
RETURN
    CALCULATE (
        SUM ( 'Customer Volume'[teu] ),
        KEEPFILTERS ( 'Customer Volume'[sail_date] >= StartDate && 'Customer Volume'[sail_date] <= EndDate )
    )
```

```dax
TEU 3 Month Change % =
VAR TeuNow = [TEU Last 3 Months]
VAR TeuBefore = [TEU Previous 3 Months]
RETURN
    IF (
        TeuNow + TeuBefore > 0,
        IF ( TeuBefore = 0, 1, DIVIDE ( TeuNow - TeuBefore, TeuBefore ) )
    )
```

On `TEU 3 Month Change %` in the manager table: Conditional formatting -> Icons -> Rules, all of type Number: `>= -1` and `< -0.1` red down; `>= -0.1` and `<= 0.1` flat; `> 0.1` and `<= 1000000` green up.

```dax
Top 10 Customer TEU Share =
VAR TopTen = TOPN ( 10, ALL ( 'Customer'[consignee_id] ), [TEU Last 12 Months] )
RETURN
    DIVIDE (
        CALCULATE ( [TEU Last 12 Months], TopTen ),
        CALCULATE ( [TEU Last 12 Months], ALL ( 'Customer' ) )
    )
```

## Page Layout

```text
+----------------------------------------------------------------------------------+
| Customers                                               Last 12 Months End Date  |
+--------------+----------+--------------+-----------+-------+-------+-------------+
| TEU, last 12 | TEU      | Top 10       | Active    | New   | Lost  | Declining   |
| months       | change   | share        | customers |       |       |             |
+--------------+----------+--------------+-----------+-------+-------+-------------+
| Top 10 customers by TEU                | Customers needing attention             |
| clustered bar: last 12 months, prior   | table: customer, status, TEU both       |
|                                        | periods, change                         |
+----------------------------------------+-----------------------------------------+
| Monthly TEU trend (columns)            | Account manager, last 12 months         |
|                                        | table: manager, TEU, shipments, trend   |
+----------------------------------------+-----------------------------------------+
```

| Visual | Setup |
|---|---|
| Cards | `TEU Last 12 Months`, `TEU Change %`, `Top 10 Customer TEU Share`, the four counts |
| Top 10 bar | Axis `customer`; values `TEU Last 12 Months`, `TEU Prior Period`; filter `customer` Top N 10 by `TEU Last 12 Months` |
| Attention table | Filter `Customer Needs Attention` is 1; sort by `TEU Prior Period`, descending |
| Trend | Clustered column, title `TEU by month, current and prior year`. Axis: date table `month_name_en` (sorted by `month`); legend: `year`; value: sum of `Customer Volume[teu]` |
| Manager table | `account_manager` (shown as Account Manager), `TEU Last 12 Months`, `Shipment Keys Last 12 Months` (shown as Shipments Last 12 Months), `TEU 3 Month Change %` (shown as 3-Month Trend, icons); sort by TEU, descending; hide the blank row with a visual filter |
| Colors | Current period teal, prior gray, in both charts. Status is shown as text, not color alone |

The page has no footnote. What a reader needs to know: customer means consignee; 2025 data comes from the history archive; the prior period is about 11.5 months; December 2026 is partial; 18 to 31 December 2025 has no account manager.

## Acceptance Numbers

From the view logic run read-only on 2026-12-25, data as of 2026-12-17.

| Check | Expected |
|---|---|
| `Customer Volume` rows | 7,312 |
| `TEU Last 12 Months` | 7,339 |
| `TEU Prior Period` | 8,679 |
| `TEU Change %` | -15.4% |
| `Shipment Keys Last 12 Months` | 2,148 |
| `Shipment Keys Prior Period` | 2,020 |
| `Active Customer Count` | 32 |
| `New Customer Count` | 9 |
| `Lost Customer Count` | 9 |
| `Declining Customer Count` | 7 |
| Attention table rows | 25 (9 new, 9 lost, 7 declining) |
| `Top 10 Customer TEU Share` | 94.9% |
