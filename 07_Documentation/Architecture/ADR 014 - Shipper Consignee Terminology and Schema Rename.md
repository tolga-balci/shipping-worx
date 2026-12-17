## ADR 014 - Shipper/Consignee Terminology and Schema Rename

- **Status:** Accepted
- **Date:** 2026-08-06
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx


### 1. Context

`core.vendor` and `core.customer` (established by ADR 012) used generic
dimensional-modeling names that didn't correspond to actual freight
logistics roles. Four raw source columns feed these tables:

| Raw column | Real-world role |
|---|---|
| `GONDERICI` | Shipper |
| `FATURA KESILEN FIRMA ADI` | Company to invoice (bill-to party) |
| `MUSTERI ADI` | Customer |
| `ALICI` | Consignee |

### - Pain point discovered during implementation:

`GONDERICI`, `FATURA KESILEN FIRMA ADI`, and `MUSTERI ADI` are almost
always the same real-world entity — but not always. Measured directly
against a real Phase 1 output file (1,691 rows with all three present):
**97.9% match (1,655 rows); 2.1% diverge (36 rows).** Critically, the
divergence isn't noise — in every one of the 36 divergent rows,
`GONDERICI` and `MUSTERI ADI` agree with each other, and
`FATURA KESILEN FIRMA ADI` is the one that differs, consistently (e.g.
one specific shipper repeatedly invoiced through one specific different
company). This is a real, repeatable business pattern — a third-party
invoicing arrangement — not a data-entry inconsistency.

This ruled out consolidating the three columns into a single "shipper"
value: doing so would have silently erased the one piece of information
the divergence is actually recording.

### - Naming collision risk identified:

`ALICI` (consignee) is a **separate id-space entirely** from the other
three — it draws from what was `core.customer`, not `core.vendor`.
Everyday freight terminology often uses "customer" and "consignee"
interchangeably to mean the receiving party, but in this system,
`MUSTERI ADI`'s "customer" role draws from the **shipper** pool. This is
confirmed explicitly, not assumed, precisely because it's easy to get
backwards: **`customer` maps to `core.shipper`, not `core.consignee`.**

### - Constraints:
- Must remain compatible with ADR 012's core decision (surrogate ID
  keys for joins, not text-based)
- Must not break Phase 1 obfuscation, which reads/writes these raw
  column names internally (`config.py`, `obfuscation_engine.py`)
- Eventual fact table will need `shipper`, `company_to_invoice`, and
  `customer` all resolvable against the same physical entity pool
  (role-playing dimension), plus `consignee` against the separate pool


### 2. Decision

**2A. Terminology mapping** (raw source column → canonical role name):

| Raw column | Canonical name |
|---|---|
| `GONDERICI` | `shipper` |
| `FATURA KESILEN FIRMA ADI` | `company_to_invoice` |
| `MUSTERI ADI` | `customer` |
| `ALICI` | `consignee` |
| `YURT ICI GEMI ACENTESI` | `load_port_agent` |
| `YURT DISI GEMI ACENTESI` | `discharge_port_agent` |
| *(no source column yet)* | `transshipment_port_agent` — reserved placeholder, not yet populated |

**2B. Schema rename** — `core.vendor` → `core.shipper`,
`core.customer` → `core.consignee`, full consistency:

- All 11 tables renamed: `core.vendor` (+4 related tables) →
  `core.shipper` (+4 related tables); `core.customer` (+5 related
  tables) → `core.consignee` (+5 related tables)
- Every `vendor_id`/`customer_id` FK column renamed to
  `shipper_id`/`consignee_id`
- Every constraint renamed to match (~65 total, including
  auto-generated `NOT NULL` constraints), including replacing legacy
  inconsistent naming (`tbl_vendors_*`, `companies_*`) that predated
  this project's current conventions

Executed as a single atomic transaction (tables, then columns, then
constraints, in that order within one `BEGIN`/`COMMIT`) after a backup
and disposable-container restore test, rather than staged separately —
a partial failure partway through a multi-stage rename would have left
the schema inconsistent; a single transaction either fully applies or
fully rolls back.

**2C. `load_port_agent`/`discharge_port_agent` are directional, not
role-based**, unlike the shipper-side terminology. `YURT ICI GEMI
ACENTESI` ("domestic ship agency") loosely covers two genuinely
different real-world roles — a carrier's own liner/shipping agency
office, and an independent freight forwarder acting as agent — under
one Turkish source field. No single standard English industry term
covers both cleanly (confirmed via research: "freight forwarder" and
"shipping/liner agent" are treated as distinct roles serving different
principals in every industry source checked). Naming by routing
function (load port vs. discharge port) rather than by role sidesteps
this ambiguity entirely, and since Turkey is always the load/origin
side in this business (per ADR 013), the mapping is unambiguous:
`YURT ICI GEMI ACENTESI` is always the load-port side,
`YURT DISI GEMI ACENTESI` is always the discharge-port side.

**2D. Role-playing dimension views** — three SQL views over
`core.shipper`, one per role, each with role-specific column aliases:

```sql
CREATE VIEW core.shipper_view AS
SELECT shipper_id, shipper_name
FROM core.shipper;

CREATE VIEW core.company_to_invoice_view AS
SELECT shipper_id AS company_to_invoice_id, shipper_name AS company_to_invoice_name
FROM core.shipper;

CREATE VIEW core.customer_view AS
SELECT shipper_id AS customer_id, shipper_name AS customer_name
FROM core.shipper;
```

All three roles go through a view — including the `shipper` role itself
— rather than having some roles use views and others connect to
`core.shipper` directly, so every future fact-table relationship is
uniform (always a view, never the base table), and no downstream report
needs to know `core.shipper`'s own column names.


### 3. Rationale — the BI-portability reasoning behind the views

The eventual fact table needs three foreign keys to the same physical
entity pool (`shipper_id`, `company_to_invoice_id`, `customer_id`, all
ultimately `core.shipper`), plus one to the separate `core.consignee`
pool. This is a classic Kimball "role-playing dimension" — and the
views solve it at the database layer rather than relying on any
particular BI tool's own relationship-modeling mechanism.

This was verified, not assumed, since a wrong assumption here would
have meant re-doing BI modeling work later:

- **Power BI**: only one *active* relationship is allowed between any
  two physical tables. Three raw FKs from the fact table straight to
  `core.shipper` would require `USERELATIONSHIP()` in every DAX measure
  touching the inactive two — error-prone at scale.
- **Tableau**: shares the exact same single-active-relationship
  limitation as Power BI — confirmed via research, not assumed to be
  more flexible despite Tableau's newer relationship-canvas UI.
- **Metabase**: has no equivalent constraint — no persistent
  relationship layer to become ambiguous in the first place. Treats
  views as ordinary tables in its schema browser.
- **Redash**: has no relationship/semantic layer at all — every chart
  is backed by a raw SQL query written directly. Views help purely as
  reusable, readable query building blocks, not to route around a
  constraint that doesn't exist there.

Net conclusion: the views are the correct, portable fix specifically
*because* they live in SQL, which every one of these tools consumes
identically. What does **not** carry over automatically between tools
is each tool's own relationship configuration (Power BI's model view,
Tableau's relationship canvas) — that has to be rebuilt once per tool
if the BI platform ever changes, but the underlying views need zero
changes regardless.


### 4. Benefits (What We Gain)

| Benefit | Impact |
|---|---|
| Terminology matches real logistics roles | `shipper`/`company_to_invoice`/`customer`/`consignee` are self-explanatory to anyone in freight, unlike generic `vendor`/`customer` |
| Divergence signal preserved | The 2.1% of rows where invoicing differs from shipping remains visible and queryable, not silently erased |
| BI-tool-portable role-playing pattern | Views work identically in Power BI, Tableau, Metabase, and Redash — no tool-specific relationship gymnastics |
| Full naming consistency | Every table, column, and constraint uses the same terminology — no mixed old/new naming anywhere in `core` schema |
| Directional agent naming avoids an unresolvable role ambiguity | `load_port_agent`/`discharge_port_agent` sidesteps forcing one word onto two genuinely different real-world roles |


### 5. Trade-offs (What We Accept)

| Area | Impact |
|---|---|
| `customer` naming risk | `customer_id` (from `core.shipper`) sits near `consignee_id` (from `core.consignee`) in any future fact table — a reader unfamiliar with this ADR could reasonably misread `customer` as the receiving party. Documented explicitly here and should be called out again in the fact table's own schema documentation. |
| `transshipment_port_agent` is a placeholder | No source column populates it yet; reserved in the naming scheme but not implemented |
| Large one-time migration | 11 tables, ~20 columns, ~65 constraints renamed in one pass — required a backup and restore test as a prerequisite, not just an in-transaction safeguard |
| ADR 012 partially superseded | Its worked example and implementation notes are now stale; kept as historical record rather than rewritten, per this project's established amendment convention |


### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|---|---|---|
| A future report author confuses `customer_id` with the consignee | Wrong join, wrong report | Documented explicitly in §5 above; recommend a code comment or data-dictionary note wherever the fact table's `customer_id` column is defined |
| A fourth agent role (transshipment) gets a real source column later | Naming gap | `transshipment_port_agent` is already reserved in the naming scheme (§2A) — no rename needed when the column arrives, only implementation |
| `YURT ICI`/`YURT DISI` mapping assumption breaks (Shipping-Worx someday loads from a non-Turkish origin) | `load_port_agent`/`discharge_port_agent` mapping would need re-deriving from actual load/discharge port, not a fixed Turkey-is-always-origin assumption | Not a concern today (confirmed via ADR 013: every load port is currently Turkish, German, Dutch, or American with Turkey dominant) — flagged here so it isn't silently wrong if the business model changes |


### 7. Consequences (System Impact)

#### ✅ Positive
- Schema terminology now matches how the business actually talks about these entities
- Full consistency achieved in one pass rather than partial/incremental drift
- BI modeling groundwork laid before any dashboard work begins, avoiding rework

#### ❌ Negative
- Every prior reference to `core.vendor`/`core.customer` in documentation, code comments, or memory needs updating opportunistically as encountered (ADR 012 already handled; others as found)


### 8. Implementation Notes

#### DB Changes — completed 2026-08-06

- `core.vendor` → `core.shipper` (+ `shipper_location`, `shipper_load_port`,
  `shipper_inland_transport_mode`, `shipper_payment_terms`)
- `core.customer` → `core.consignee` (+ `consignee_location`,
  `consignee_discharge_port`, `consignee_freight_terms`,
  `consignee_payment_terms`, `consignee_inland_transport_mode`)
- Three views created: `core.shipper_view`, `core.company_to_invoice_view`,
  `core.customer_view`

Verified independently post-commit: exact row-count match across all 11
tables, zero leftover `vendor`/`customer` references in table or
constraint names, and a real end-to-end join confirmed working through
the renamed columns. Views confirmed returning correct aliased data and
automatically covered by the `ALTER DEFAULT PRIVILEGES` rule (2026-07-30)
for `mcp_reader` access.

#### Still open — not yet implemented

- **Output-stage column rename** in `run_phase1_obfuscation.py`
  (`GONDERICI`→`shipper`, `FATURA KESILEN FIRMA ADI`→`company_to_invoice`,
  `MUSTERI ADI`→`customer`, `ALICI`→`consignee`), to be applied only on
  the final DataFrame immediately before `write_flat_excel()` — every
  internal pipeline reference continues to use the raw Turkish column
  names, unchanged. **Sequencing confirmed 2026-08-07: this is
  deliberately the LAST step, built only once obfuscation is fully
  finalized, immediately before the data is imported to the database.**
- **Vessel name obfuscation** (`YUKLEME GEMISI`, via the now-complete
  `ConversionTable-ERPVesselName.csv`, 287 real-name-to-decoy pairs)
  must be wired into the pipeline and run **before** database import —
  confirmed 2026-08-07, no data manipulation is wanted after import.
  `SEFER NO` obfuscation (raised, then investigated, 2026-08-07) is
  **dropped**: vessel-name obfuscation covers the same de-identification
  goal, so a second, structurally messier obfuscation target isn't
  needed.
- `load_port_agent`/`discharge_port_agent`/`transshipment_port_agent`
  are named in this ADR (source columns confirmed 2026-08-07:
  `YURT ICI GEMI ACENTESI` / `YURT DISI GEMI ACENTESI` respectively) but
  not yet wired into any obfuscation step — remain out of the Phase 1
  pipeline's scope, consistent with ADR 014's predecessor
  (agency/forwarder obfuscation) having been withdrawn.
- The fact table itself still needs a formal name and full schema,
  though it's shaping up from the `DROP` columns already identified in
  `ConversionTable-ERPColumnNames.csv` (2026-08-07) — columns marked
  `DROP` there are excluded from the fact table entirely.
- `customer_contact` (deferred 2026-08-04) remains unbuilt —
  explicitly revisited only if Shipping-Worx expands to include CRM
  data.
