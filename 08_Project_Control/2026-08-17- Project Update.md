---
title: Project Update
date: 2026-08-17
tags: [phase1-obfuscation, core-carrier, core-operations-group, core-job-type, data-quality]
aliases: [2026-08-17-project-update]
status: reference
source: conversation (2026-08-17)
related: [[2026-08-14 Project Update]]
---

# Project Update

## Reason

A dense session covering four distinct additions to the pipeline and
database in one day: `discharge_port_agent`, `core.operations_group`/
`core.branch`, `operations_branch`/`job_type` obfuscation steps, and
`core.job_type`. Also closed a design discussion on whether the
existing agent-obfuscation approach was over-engineered.

## Sanity check: real vs. randomized agent assignment

Before building anything new, reviewed whether assigning "own agency"
vs. "forwarder" randomly (matching only the aggregate ~60/40 split)
would meaningfully reduce complexity versus the deterministic,
carrier_code-based approach already built. Concluded no: the
deterministic approach preserves real per-carrier and per-route
patterns that a random assignment would discard, and randomization
would still require its own persisted-assignment mechanism for
run-to-run consistency, trading one kind of overhead for another
rather than eliminating it. The heavier cost of building
`load_port_agent` was front-loaded bootstrapping work, not a sign the
ongoing approach is too complex.

## `discharge_port_agent` — built as a direct copy, not a lookup

Initial design question resolved by checking real data first, not
assumption: the raw `YURT DISI GEMI ACENTE` field is populated in only
~2% of rows, and where populated, its values never once matched the
load-side agent, even in "own agency" cases. Confirmed directly this
is meaningless placeholder text, not real business data — Tolga
clarified the actual point of this step: Shipping-Worx does not have a
real discharge-side agent field at all, and this step synthesizes one
from confirmed real business logic (whichever entity handles the load
port also handles the discharge port), not from approximating sparse
raw data.

`apply_discharge_port_agent_obfuscation()` built: a direct value copy,
no conversion table, can never hard-fail on its own — only genuinely
new kind of step in this pipeline. Hard order dependency on
`load_port_agent` (copies that step's resolved output, not raw text).
Verified thoroughly: full sandbox regression, exact-match row-level
check (0 mismatches), confirmed original placeholder junk fully
replaced. Real production run afterward: clean, 1822 rows, every row
confirmed matching its load-side agent exactly.

`core.discharge_port_agent_view` added alongside the existing
`core.load_port_agent_view` — both role-playing views over
`core.carrier`, verified independently (69 rows, correct aliasing,
`mcp_reader` access automatic).

## `core.branch` / `core.operations_group`

Analyzed the raw operations-group/branch data before building
anything. Found and resolved two real data issues: `Heavy Loads` (`B`/
`G`) initially showed branch `35`, a code that doesn't exist anywhere
in the branch reference table — confirmed as a leftover raw
(pre-conversion) value, corrected to `90`. Separately, `branch_code 90`
was listed twice under two different names (`Turkey`, `Forwarder
Network`) — resolved by moving `Forwarder Network` to its own code
(`99`), which cascaded correctly into `Forwarder Network`'s
`bi_operations_group_code` (`N90` → `N99`).

Schema follows the same shape as `core.cargo_status`/`core.cargo_stage`:
`core.branch` (simple reference), `core.operations_group` (surrogate
key, `UNIQUE(operations_group_code, branch_code)` enforcing the real
composite business key, `bi_operations_group_code` as a `GENERATED`
column). Naming pluralized to `operations_group` per direction,
carried consistently through every column and comment. Both tables
built, committed, and verified — including a real join through the FK.

## Two new obfuscation steps: `operations_branch`, then `job_type`

`apply_operations_branch_obfuscation()`: standard hard-fail
curated-table lookup (`OPERASYON SUBE KODU → branch_code`), same shape
as `load_port_agent`. Straightforward.

`apply_work_type_obfuscation()` (later renamed, see below) required a
genuinely new mechanism: **partial substitution**, not the pipeline's
standard hard-fail lookup. Confirmed explicitly before building — the
conversion table only remaps two deprecated codes (`570`/`575` → `530`)
and every other real `IS TIPI` value must pass through completely
unchanged, not hard-fail. Built a new helper,
`_apply_partial_mapping_to_columns()`, the first departure from this
pipeline's otherwise-universal hard-fail policy.

**Found and fixed a real type bug during testing**: the first version of
the partial-mapping helper silently upcast replaced values to `float`
(`530.0` instead of `530`) while leaving untouched values as genuine
`int`, producing a mixed-type column — caused by `.map()` over the
*whole* column forcing NaN-induced float upcasting before the
match-filtering step even ran. Fixed by filtering to matched keys
first, then mapping only that subset. Verified fixed in both sandbox
and real production output before considering the step done.

## `core.work_type`, then renamed to `core.job_type`

Built the work-type reference table from Tolga-supplied data — caught
two data-quality issues before building (a duplicate `LCL` label
across two different codes, resolved as `LCL`/`LCL Other`; a
`Rezervasyon` typo corrected to `Reservation`) — both fixed by Tolga
before the table was built.

Renamed shortly after, following research into freight-forwarding
industry terminology: CargoWise, the dominant global freight-
forwarding TMS, explicitly reports on "job types" as a standard
shipment-analysis dimension — "job" is the industry-standard term
for this unit of work, not "work" or "shipment." Also matches this
project's own established singular-table-name convention better than
the originally-considered `job_categories`.

Full-consistency rename executed end to end, not just the table: `core.
work_type` → `core.job_type`, `work_type_id` → `job_type_id`, all 5
constraint names, the conversion table itself
(`ConversionTable-ERPWorkTypeCode.csv` →
`ConversionTable-ERPJobTypeCode.csv`, header updated), and every
`WORK_TYPE_*` reference in `config.py`/`obfuscation_engine.py`
(constants, function name, step name, comments). Verified independently
at each stage — the DB rename (columns, constraints,
`mcp_reader` grant carried over automatically) and the pipeline rename
(full regression, 16/16 steps still passing, identical behavior).
Orphaned pre-rename files removed by Tolga once the rename was
confirmed complete.

## Pipeline state

16 obfuscation steps now registered: `vendor`, `customer`, `vessel`,
`staff`, `load_port_agent`, `discharge_port_agent`,
`operations_branch`, `job_type`, `load_port`, `discharge_port`,
`final_destination`, `transshipment`, `karsi_pozisyon`, `mbl`,
`sefer_no`, `status`.

## Open items

- [ ] Output-stage column rename in `run_phase1_obfuscation.py` —
      still the deliberate last step before database import.
- [ ] Fact table — no formal name or schema yet; `office_code` and
      `bi_operations_group_code` are already noted as `GENERATED`
      columns to add once it exists.
- [ ] `customer_contact` — deferred, revisit only if CRM data comes
      into scope.
- [x] ~~`transshipment_port_agent`~~ — removed from the to-do list
      2026-08-17; not being worked on for now.
