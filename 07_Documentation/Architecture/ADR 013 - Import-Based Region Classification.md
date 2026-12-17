## ADR 013 - Import-Based Region Classification (Discharge-Country Only)

- **Status:** Accepted
- **Date:** 2026-07-30
- **Revised:** 2026-12-01 (area rule for countries outside the original sets, Section 9)
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx


### 1. Context

Phase 1 obfuscation needs to derive a 3-character region code (`TUR` /
`CAN` / `AUS`) for the last 3 characters of `KARSI POZISYON NO`, used to
route/classify each shipment by regional office.

### - Original rule as specified:

```
TUR if load_port country in {TR, DE, NL} OR discharge_port country in {EG, KE, NG, NL}
CAN if load_port country in {US}         OR discharge_port country in {BR, CA, US}
AUS if discharge_port country in {AU, CN, JP}
```

### - Pain point discovered during implementation:

This rule checks BOTH load-port country and discharge-port country, with
OR logic on each side, for TUR and CAN. Verified against the actual
2026-07-30 Ocean file (1,393 rows): **757 rows (54%) matched more than
one region simultaneously.** Worst case: any Turkish-load shipment
discharging to the US matched both TUR (via load ∈ {TR,DE,NL}) and CAN
(via discharge ∈ {BR,CA,US}) at once — 562 of those 757 rows, on its own.
A rule that assigns more than one answer to the majority of rows is not
usable as written.

### - Alternatives checked before deciding:

| Alternative | Result |
|---|---|
| Load-country only | Conflict-free, but `AUS` becomes structurally unreachable — no load port is ever in AU/CN/JP (all load ports are TR/US/DE/NL), so 195 genuinely APAC-bound rows (14% of the file) would be silently mislabeled TUR/CAN |
| Discharge-country only | **Zero conflicts, zero gaps** — every one of the 10 discharge countries actually in use falls into exactly one of the three buckets |

### - Constraints:
- Must integrate with the Phase 1 obfuscation engine (`obfuscation_engine.py`, `apply_karsi_pozisyon_obfuscation()`)
- Must resolve to exactly one region code per row, no exceptions, no fallback


### 2. Decision

**Region code is determined by discharge-port country only.** Load-port
country plays no role in this classification:

```
TUR if discharge_port country in {EG, KE, NG, NL}
CAN if discharge_port country in {BR, CA, US}
AUS if discharge_port country in {AU, CN, JP}
```

Verified against all 1,393 rows in the 2026-07-30 file: 699 TUR / 499 CAN
/ 195 AUS, every row resolves to exactly one region, zero conflicts, zero
unmatched rows.


### 3. Rationale — the business insight behind the decision

**Shipping-Worx is fundamentally an import-based company.** Every single
load port in the current data is Turkish, German, Dutch, or American —
there is no load port in Australia, Brazil, China, Egypt, Japan, Kenya,
or Nigeria. Load-port country was therefore never carrying independent
regional information in the first place: it's nearly constant across the
business, while discharge-port country is the dimension that actually
varies and actually distinguishes one shipment from another.

The real-world meaning of "region" here isn't "where did this shipment
originate" — it's **"whose import market is this shipment landing in."**
Each regional office (Turkey, Canada/North America, Australia/APAC) is
responsible for goods arriving in its own territory, not for goods
leaving Shipping-Worx's own origin ports. That's why the discharge-only
partition is clean and the load-inclusive one wasn't: the load side of
the shipment doesn't belong to any of the three regional offices at all —
it belongs to Shipping-Worx's own outbound operation, which is a single,
undifferentiated thing from the region offices' point of view.


### 4. Benefits (What We Gain)

| Benefit | Impact |
|---|---|
| Deterministic classification | Every row resolves to exactly one region, always |
| Structural correctness | AUS remains reachable — genuinely APAC-bound shipments get classified correctly |
| Simpler rule | One dimension (discharge country) instead of two, no OR-across-two-columns logic |
| Matches actual business model | Region = import destination, consistent with Shipping-Worx being import-based |


### 5. Trade-offs (What We Accept)

| Area | Impact |
|---|---|
| Rule drift from original spec | The originally-specified rule (checking load country too) is not implemented; anyone reading old specs/tickets referencing the load-country condition should be pointed here |
| Coupling to current load-port footprint | If Shipping-Worx ever adds a load port outside TR/US/DE/NL, this rule doesn't automatically account for it — would need explicit re-evaluation, not silent extension |


### 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|---|---|---|
| New discharge port added in a country outside all three sets | Row would have no region code | `apply_karsi_pozisyon_obfuscation()` hard-fails on any unmapped discharge-port country, per config.py's `KARSI_REGION_CONVERSION_FILE` — surfaces immediately rather than silently skipping |
| New load port added outside TR/US/DE/NL | Rule remains discharge-only, so this has no effect on region classification by design | None needed — this is the intended behavior per this ADR |


### 7. Consequences (System Impact)

#### ✅ Positive
- `KARSI POZISYON NO`'s region suffix is now well-defined and fully testable
- Confirms and documents a real business-model fact (import-based company) that wasn't previously written down anywhere

#### ❌ Negative
- None identified — the discharge-only rule is strictly better than the originally-specified rule on every dimension checked


### 8. Implementation Notes

Implemented in:
- `config.py` — `KARSI_REGION_CONVERSION_FILE`, `KARSI_REGION_KEY_COL`, `KARSI_REGION_VAL_COL`
- `02_Processing/obfuscation/ConversionTable-DischargePortRegion.csv` — pre-computed `port_id -> region_code` (23 rows when first built, one per `customer_discharge_port` location at that time; see Section 9), avoiding a two-hop `port_id -> country_code -> region_code` lookup at runtime
- `obfuscation_engine.py` — `apply_karsi_pozisyon_obfuscation()`

Country partition (for reference, matches the CSV exactly):

```
TUR: EG, KE, NG, NL
CAN: BR, CA, US
AUS: AU, CN, JP
```

The country partition above describes the table as first built. Section 9
supersedes it for any country not listed there.


### 9. Revision 2026-12-01 - Area Rule for New Discharge Locations

#### Context

New decoy consignees added discharge ports and discharge airports in
countries outside the three original sets. The conversion table had already
been extended case by case (for example Gdańsk and Dubai to `TUR`,
Valparaíso to `CAN`, Busan to `AUS`) without a written rule.

#### Decision

The region code follows the geographic area of the discharge location. The
rule of Section 2 is unchanged: only the discharge side counts.

| Region code | Area | Examples |
|---|---|---|
| `TUR` | Europe, Africa, Middle East | Genoa, Bergen, Tema, Tangier Med, Jebel Ali, Durban |
| `CAN` | North, Central and South America | Houston, Cartagena, Arica, Altamira |
| `AUS` | Asia-Pacific, including South Asia | Singapore, Brisbane, Kandla, Bangkok |

#### Consequences

- Every new consignee discharge port or discharge airport needs one row in
  `ConversionTable-DischargePortRegion.csv` (both copies) at onboarding. A
  missing row still stops Phase 1.
- On 2026-12-01 the table was extended by 24 rows to 59, covering every
  discharge port and discharge airport location present in the database.
- Ocean and Air share this table.
