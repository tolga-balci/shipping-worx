# Shipper and Consignee Onboarding Checklist

**Status:** Active.
**Last updated:** 2026-08-07 (terminology updated to match the
2026-08-06 `core.vendor`→`core.shipper` / `core.customer`→`core.consignee`
schema rename; see ADR 014).

**Naming note, read this first:** this checklist's "consignee" workflow
covers what used to be called `core.customer` — the `ALICI` entity pool.
This is a **different thing** from ADR 014's new `customer` *role*
(`MUSTERI ADI`), which maps to the `shipper` pool, not the consignee
pool. If you're onboarding a new party for the `ALICI` field, that's
this checklist's "consignee" section below. There is currently no
separate onboarding workflow for the `MUSTERI ADI`/`FATURA KESILEN
FIRMA ADI` roles specifically, since they resolve against the same
`shipper` pool already covered by this checklist's "shipper" section.

## The core obfuscation workflow

When a new shipper or consignee is reported (i.e. appears for the first
time in real source data), it is assigned a **random 4-digit shipper_id /
consignee_id**, and that ID is given a **fully fictional DECOY identity**:
name, contact details, payment terms, location, load/discharge port — a
different company, in a different place, with no real relationship to
the party it stands in for. That decoy identity is what gets written to
`core.shipper` / `core.consignee` and every related table below.

The REAL name is recorded **only** in the conversion tables
(`ConversionTable-ERPVendorName.csv` for shippers, the consignee
equivalent for consignees) — a simple `real name -> id` mapping. When the
Phase 1 pipeline runs, it replaces the real name in the source data with
this id, so the incoming real data is fully obfuscated by the time it's
written to the database. `core.shipper` and `core.consignee` **never**
hold real company information under any circumstances — every row is a
decoy, without exception.

**Worked example (illustrative, no real names or IDs):** a real
shipper's or consignee's actual name is recorded only in the conversion
table. In `core.shipper`/`core.consignee`, the corresponding id has a
completely unrelated fictional identity — different company, different
city, different country. Nothing about the decoy identity is true of the
real party; that's the point. **Specific real-name-to-decoy-id pairings
are confidential and must never be written into documentation, commit
messages, or ADRs** — not even as an illustrative example. Describe the
workflow generically, as above.

**Consequence for this checklist:** every field listed in Part 1 below
describes the DECOY identity, not the real shipper/consignee. When
someone supplies onboarding details ("shipper_name: X, location: Y,
load port: Z"), those describe the fictional company the id will
represent — verify this is understood by whoever is supplying the
details, since a real-sounding name with a real-sounding location is
exactly what a good decoy looks like, and it's easy to mistake a decoy
request for a request to add a real business relationship.

Contact details (phone, email) are part of the intended decoy model per
this workflow, but **no `customer_contact` table exists yet** as of
2026-08-04 — deliberately deferred, to be revisited only if
Shipping-Worx expands to include CRM data (confirmed 2026-08-07), not
because contact details are out of scope of the decoy model itself.

---

## Part 1 — Information to collect before starting

### For a shipper (all fields describe the DECOY identity)
- [ ] `shipper_id` (business key — confirm it does not already exist;
      randomly assigned, 4 digits)
- [ ] `shipper_name` (fictional)
- [ ] Location: city name and country (fictional; to check/insert in
      `core.location`)
- [ ] Load port (fictional; which port the decoy "ships from")
- [ ] Terminal function (Port / Rail terminal / Road terminal / Airport /
      etc. — must match an existing `core.terminal_function_code` row)
- [ ] Payment terms, in days (fictional)
- [ ] Contact details — see note above; not currently storable, no table
      exists yet

### For a consignee (all fields describe the DECOY identity)
- [ ] `consignee_id` (business key — confirm it does not already exist;
      randomly assigned, 4 digits)
- [ ] `consignee_name` (fictional)
- [ ] Consignee's own location (fictional city, country) — this is the
      **final destination**, not necessarily the discharge port
- [ ] Discharge port (fictional; may be the same as the decoy's own
      location, or different if there's inland movement after discharge)
- [ ] Freight terms (an Incoterm — must match an existing
      `core.incoterms` row, e.g. DPU, FOB, CIF)
- [ ] Payment terms, in days (fictional)
- [ ] Terminal function for the discharge port (same
      `core.terminal_function_code` table as shippers)
- [ ] Contact details — part of the intended decoy model, but **not
      currently supported.** No `customer_contact` table exists in the
      database as of 2026-08-04. Deferred until Shipping-Worx expands to
      include CRM data — not a permanent exclusion from the model.

---

## Part 2 — Step-by-step procedure

### Step 1: Check whether the location(s) already exist

```sql
SELECT location_id, location_locode, location_name, country_code
FROM core.location
WHERE location_locode = '<LOCODE>' OR location_name = '<name>';
```

If the location doesn't exist, insert it **first, as its own
transaction**, and get back the real `location_id` before proceeding —
`location_id` is `GENERATED ALWAYS AS IDENTITY`. Do not guess or assume
what ID will be assigned; always let Postgres assign it and read it back.
See `02_Processing/obfuscation/` conversion table history for cases where
guessed IDs didn't match reality.

```sql
BEGIN;

INSERT INTO core.location (location_locode, location_name)
VALUES ('<LOCODE>', '<Name>')
ON CONFLICT (location_locode) DO NOTHING;

SELECT location_id, location_locode, location_name, country_code
FROM core.location
WHERE location_locode = '<LOCODE>';

COMMIT;
```

**Watch for LOCODE/name mismatches supplied by the requester** — e.g. a
LOCODE like `TRYIL` that doesn't match any real port name. Confirm the
correct LOCODE before inserting rather than guessing.

### Step 2: Confirm the business ID doesn't already exist

```sql
SELECT shipper_id FROM core.shipper WHERE shipper_id = <id>;
-- or
SELECT consignee_id FROM core.consignee WHERE consignee_id = <id>;
```

### Step 3: Insert across all related tables, in one transaction

**Shipper** — five tables:

```sql
BEGIN;

INSERT INTO core.shipper (shipper_id, shipper_name)
VALUES (<id>, '<NAME>');

INSERT INTO core.shipper_location (shipper_id, location_id)
VALUES (<id>, <location_id>);

INSERT INTO core.shipper_load_port (shipper_id, location_id)
VALUES (<id>, <load_port_location_id>);

INSERT INTO core.shipper_inland_transport_mode (shipper_id, function_id)
VALUES (<id>, '<function_id>');  -- character type, e.g. '1', '2', '3'

INSERT INTO core.shipper_payment_terms (shipper_id, shipper_payment_terms_days)
VALUES (<id>, <days>);

-- verification query here, see Part 3

COMMIT;
```

**Consignee** — up to five tables (contact details currently unsupported):

```sql
BEGIN;

INSERT INTO core.consignee (consignee_id, consignee_name_upper, consignee_name_proper)
VALUES (<id>, '<NAME UPPER>', '<Name Proper Case>');

INSERT INTO core.consignee_location (consignee_id, location_id)
VALUES (<id>, <location_id>);

INSERT INTO core.consignee_discharge_port (consignee_id, location_id)
VALUES (<id>, <discharge_port_location_id>);

INSERT INTO core.consignee_freight_terms (consignee_id, term_id)
VALUES (<id>, <incoterm_term_id>);  -- look up in core.incoterms first

INSERT INTO core.consignee_payment_terms (consignee_id, payment_term_days)
VALUES (<id>, <days>);

INSERT INTO core.consignee_inland_transport_mode (consignee_id, function_id)
VALUES (<id>, '<function_id>');

-- verification query here, see Part 3

COMMIT;
```

**CRITICAL — never supply an explicit value for these columns.** All are
`GENERATED ALWAYS AS IDENTITY`; providing a value fails with SQLSTATE
428C9. Omit them from the column list entirely and let Postgres assign:

- `core.shipper_location.shipper_location_id`
- `core.shipper_load_port.shipper_load_port_id`
- `core.shipper_inland_transport_mode.shipper_inland_transport_mode_id`
- `core.consignee_location.consignee_location_id`
- `core.consignee_discharge_port.consignee_discharge_port_id`
- `core.consignee_freight_terms.consignee_freight_term_id`
- `core.location.location_id` (and `country_code`, which is a
  `GENERATED ALWAYS AS ... STORED` computed column — also never supply
  this, it derives automatically from `location_locode`)

`shipper_id` / `consignee_id` are the opposite — always supplied
business keys, never generated.

### Step 4: Verify with a single joined query, not five separate SELECTs

See Part 3 below for the reusable query shape.

### Step 5: Regenerate any conversion table CSV the pipeline reads

**This step was missed for four shippers (then called vendors) across
earlier sessions before being caught on 2026-08-04** —
`ConversionTable-VendorLoadPort.csv` had drifted out of sync with the
underlying load-port table by 7 shippers before anyone noticed, because
this step was skipped after DB-only inserts.

After any insert into `core.shipper_load_port`, regenerate
`ConversionTable-VendorLoadPort.csv` (both the pipeline working copy in
`02_Processing/obfuscation/` and the master copy in `06_Datasets/Company
Data/`) directly from the database — not by hand-editing, not by
appending a single new row:

```sql
SELECT slp.shipper_id, l.location_name, slp.location_id AS port_id
FROM core.shipper_load_port slp
JOIN core.location l ON l.location_id = slp.location_id
ORDER BY slp.shipper_id;
```

The equivalent applies to `ConversionTable-CustomerDischargePort.csv` and
`ConversionTable-CustomerLocation.csv` after any consignee-side insert —
regenerate both from `core.consignee_discharge_port` and
`core.consignee_location` respectively, same pattern. **Confirmed, not
just theoretical: consignee 841's onboarding hit exactly this gap on
2026-08-04** (at the time, still called "customer 841," before the
2026-08-06 rename) — both CSVs were missing row 841 on the next real
pipeline run, caught the same way the shipper gap was caught: a
hard-fail during `discharge_port`, not proactively.

**Rule of thumb: if a table backs a conversion table the pipeline reads
at runtime, regenerating that CSV is part of the onboarding, not a
separate later task.**

### Step 7: Check whether the new load/discharge port PAIR needs a transshipment entry

Onboarding a shipper or consignee can introduce a load port, a discharge
port, or both, that individually already exist in `core.location` — but
the specific *pair* (this load port with this discharge port) may never
have occurred together before. `apply_transshipment_obfuscation()` keys
on the pair, not on each port individually, so a brand-new pair has no
entry in `ConversionTable-PortLoadDischargeTransship-IDs.csv` even when
neither port is new. **Confirmed 2026-08-04** (using the pre-rename
terminology of that day): onboarding vendor 2861 (load port Gemlik,
pre-existing) and customer 841 (discharge port Lagos, pre-existing)
individually succeeded, but three NEW pairs surfaced on the next
pipeline run anyway (Gemlik→Kobe, Gemlik→Tokyo, Yılport→Lagos) — ports
that existed separately, in combinations that had never occurred
together.

This can't be checked proactively in the same way as Step 1 (there's no
fixed list of "future pairs" to check against) — it surfaces via the
pipeline's own hard-fail on `transshipment`, decoded the same way as the
original 28-route batch: resolve the `pair_key` back to port names, pick
a hub varied across carrier-alliance networks (not defaulting to one or
two hubs — see the reasoning already logged in the conversion table's
history), append the row, and regenerate both CSV copies.

### Step 8: Grant `mcp_reader` access if this is a new table

Only relevant the first time a *new table* (not a new row) is created.
Check whether `ALTER DEFAULT PRIVILEGES` already covers the schema:

```sql
SELECT grantee, privilege_type
FROM information_schema.role_table_grants
WHERE table_schema = 'core' AND table_name = '<new_table>';
```

If empty, run `GRANT SELECT ON core.<new_table> TO mcp_reader;` once.

---

## Part 3 — Verification query shape

Use `\x on` for readability, `LEFT JOIN` throughout (so a missing row in
any related table shows as `NULL` instead of silently dropping the
shipper/consignee from the result), and `STRING_AGG` instead of a plain
join wherever a relationship could legitimately be one-to-many (e.g. a
shipper with more than one transport mode).

```sql
\x on

SELECT
    s.shipper_id,
    s.shipper_name,
    sl_loc.location_name        AS shipper_location,
    slp_loc.location_name       AS shipper_load_port,
    STRING_AGG(tfc.function_name, ', ' ORDER BY tfc.function_name) AS terminal_details,
    spt.shipper_payment_terms_days
FROM core.shipper s
LEFT JOIN core.shipper_location sl                ON sl.shipper_id = s.shipper_id
LEFT JOIN core.location sl_loc                    ON sl_loc.location_id = sl.location_id
LEFT JOIN core.shipper_load_port slp              ON slp.shipper_id = s.shipper_id
LEFT JOIN core.location slp_loc                   ON slp_loc.location_id = slp.location_id
LEFT JOIN core.shipper_inland_transport_mode sitm ON sitm.shipper_id = s.shipper_id
LEFT JOIN core.terminal_function_code tfc         ON tfc.function_id = sitm.function_id
LEFT JOIN core.shipper_payment_terms spt          ON spt.shipper_id = s.shipper_id
WHERE s.shipper_id = <id>
GROUP BY s.shipper_id, s.shipper_name, sl_loc.location_name, slp_loc.location_name, spt.shipper_payment_terms_days;

\x off
```

Swap in the consignee-side tables (`consignee_location`,
`consignee_discharge_port`, `consignee_freight_terms` joined to
`core.incoterms`, `consignee_payment_terms`,
`consignee_inland_transport_mode`) for a consignee verification.

Saved verification queries for actual onboarding runs live in
`03_Database/Validation/` — e.g. `01_Customer_Data_Update_Write_Verification.sql`,
`01_Vendor_Data_Update_Write_Verification.sql` (filenames kept as-is;
contents updated to `shipper`/`consignee` terminology as of 2026-08-07).

---

## Part 4 — Common pitfalls (learned the hard way this session)

1. **Never assume an identity column's next value.** Insert locations
   first, alone, and read back the real `location_id` before using it
   anywhere else.
2. **`ON CONFLICT DO NOTHING` silently skips existing rows** — always
   follow with a `SELECT` to confirm the actual row count, don't assume
   the insert succeeded just because it didn't error.
3. **A LOCODE/name mismatch between `core.location` and a conversion
   table silently drops rows from an `INNER JOIN`.** Always verify a
   newly-built conversion table with a `LEFT JOIN ... WHERE ... IS NULL`
   check before trusting a row count.
4. **CSV conversion tables drift from the database silently.** Nothing
   alerts you when `core.shipper_load_port` (or the consignee-side
   equivalents) gets a new row but the CSV doesn't. Confirmed on both
   sides now: the shipper-side CSV drifted by 7 shippers before being
   caught (2026-08-04), and the consignee-side CSVs (`CustomerDischargePort`,
   `CustomerLocation`) drifted the very same day for consignee 841.
   Regenerating the CSV is part of the onboarding procedure (Step 5),
   not an optional follow-up.
5. **New tables don't automatically grant `mcp_reader` access** unless
   they're created after the `ALTER DEFAULT PRIVILEGES` fix (set up
   2026-07-30 for `core`, `history`, `metadata`, `raw`, `stg`). Check
   before assuming a verification query will work from the read-only
   side.
6. **A new shipper/consignee can introduce a never-before-seen
   load↔discharge PORT PAIR even when both individual ports already
   exist.** Confirmed 2026-08-04 (see Step 7) — this only ever surfaces
   as a pipeline hard-fail on `transshipment`, not something checkable
   in advance the same way a missing location or missing CSV row can be.
7. **`core.vendor`/`core.customer` were renamed to `core.shipper`/
   `core.consignee` on 2026-08-06** (full consistency down to every FK
   column and constraint name — see ADR 014). Any older documentation,
   saved query, or code comment still referencing the old names is
   stale and needs updating opportunistically as encountered. This
   checklist itself was patched on 2026-08-07; the two saved
   verification queries in `03_Database/Validation/` were patched the
   same day.
