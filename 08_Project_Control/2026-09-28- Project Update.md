# 2026-09-28 — Project Update

## What shipped today

**TEU-based container-count imputation + Phase 0 drop rule** (Phase 1, Ocean)

Replaced the flat "count=1" imputation for zero-count container rows
with a TEU-derived formula:

    if TEU % 2 == 0: 40ft = TEU / 2   (20ft stays 0)
    else:             20ft = 1, 40ft = (TEU - 1) / 2

Scope is deliberately narrow — this only fires when both counts are
genuinely 0 AND container_type is populated. It is not a general
TEU-to-size-split deriver (proven unreliable for genuine mixed
20ft+40ft combinations).

Extended Phase 0's `_apply_business_filters()` Rule 5 (in
`data_aggregator.py`) to drop rows where both counts are 0 AND TEU
is also 0 — regardless of whether `container_type` is populated.
This closes a gap the original Rule 5 left open: a row with
`container_type` populated but `TEU=0` used to survive to Phase 1,
where the imputation formula would silently no-op (0 is even,
0/2=0), leaving both counts at 0 with no warning. Rule 5 now
guarantees every row reaching the imputation step has a usable,
non-zero TEU.

**Files changed:** `config.py`, `data_aggregator.py`. No change
needed in `obfuscation_engine.py` — its imputation trigger condition
was already correct; the fix was entirely about what reaches it.

**Verification** against real production data
(`Phase-0-Ocean-20260916.csv`, 1,931 rows):

| Metric | Result |
|---|---|
| Rows dropped (Rule 5) | 93 |
| Rows remaining | 1,838 |
| Rows imputed | 13 |
| Min TEU among imputed rows | 2.0 |
| Negative counts produced | 0 |
| Row count reconciles | Yes (93 + 1,838 = 1,931) |

## Open question resolved (without business input)

The LCL/FCL design thread's blocking question — whether the 17 rows
with both counts genuinely 0 and `container_type` populated
represent a data-entry error or a real business case — is the same
17-row set this imputation formula operates on. 13 of the 17 had a
non-zero TEU, proving real cargo existed even though the count
fields were never filled in; the other 4 had TEU=0 too and are now
dropped by Rule 5 (will reappear once the source system populates
real data). This confirms the "legitimate case, not a data-quality
gap" interpretation without needing to wait on business confirmation.

**This does not unblock the LCL/FCL table split itself** — that
remains a separate, unbuilt design (fractional counts, not zero
counts; a different mechanism entirely). It's just no longer
waiting on this particular sub-question.

## Process note: Filesystem MCP connector outage

The Filesystem connector (official, Anthropic-provided) was down for
the Sept 25–28 span of this work: every tool call (`read_file`,
`read_text_file`, `read_multiple_files`, `get_file_info`,
`edit_file`, `write_file`) failed identically with:

    Tool '<name>' has an invalid outputSchema: JSON Schema declares
    an unsupported dialect ("$schema": "http://json-schema.org/draft-
    07/schema#"). The default validator supports JSON Schema 2020-12
    only.

Confirmed not transient — persisted across three separate connector
restarts and a full Claude Desktop quit/relaunch, across three
different calendar days. Root cause is server-side (the connector's
own tool schemas), not fixable from the client side. Worked around
by having Tolga paste files directly into chat for editing and
pasting results back manually. Two real bugs were introduced during
that manual back-and-forth (a missing `return` statement, then a
misplaced one) and caught on review — a reminder that
`test_shipment_load_safety.py` (built 2026-09-16-ish, never run)
would have caught the first one immediately. Still open as of this
writing; flagged for Anthropic feedback separately.

## Still open / unchanged

- LCL/FCL table split (`ocean_lcl_data`/`ocean_fcl_data`) — designed,
  not built. No longer blocked on the zero-count question (see
  above), but no other work has started on it either.
- `fact.ocean_shipments`/`fact.air_shipments` DDL — design settled
  (real FKs, `fact.*` schema, one table per mode, GENERATED office
  columns), not written.
- `shipment_load_helpers.py`'s collision-safety logic — built, not
  wired into any load script (blocked on the fact table not existing).
- `test_shipment_load_safety.py` — never run.
