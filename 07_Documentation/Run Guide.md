# Run Guide

Which script to run, in which order, what each one reads and writes, and what to check before the next step. Every `run_phase*.py` script prints its own help with `--help`, and asking for help never starts a run.

Run all commands from `02_Processing/scripts/`. Ocean and air are separate chains and can run in any order relative to each other. Within one chain the order is fixed.

## Run Order

| Step | Script | Reads | Writes | Database |
|---|---|---|---|---|
| 1 | `run_phase00_ocean_consolidation.py` | `01_Ingestion/Raw/ocean/incoming/` | `phase0_output/Ocean-YYYYMMDD.xlsx` | Not used |
| 2 | `run_phase01_ocean_obfuscation.py` | Newest Phase 0 ocean workbook, the conversion tables | `phase1_output/Ocean-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx` | Not used |
| 3 | `run_phase02_ocean_fcl_lcl_split.py` | Newest Phase 1 ocean workbook | `phase2_output/Ocean-FCL-<run time>.csv` and `Ocean-LCL-<run time>.csv` | Not used |
| 4 | `run_phase02_ocean_fcl_lcl_load.py` | One FCL file and one LCL file, named on the command line | `fact.ocean_fcl_shipments`, `fact.ocean_lcl_shipments` | Writes |
| 1 | `run_phase00_air_consolidation.py` | `01_Ingestion/Raw/air/incoming/` | `phase0_output/Air-YYYYMMDD.xlsx` | Not used |
| 2 | `run_phase01_air_obfuscation.py` | Newest Phase 0 air workbook, the conversion tables | `phase1_output/Air-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx` | Not used |
| 3 | `run_phase02_air_load.py` | One Phase 1 air workbook, named on the command line | `fact.air_shipments` | Writes |

Steps 1 to 3 of the ocean chain never touch the database. Only the two loaders write to it, and they are started by hand with explicit file names. They never pick a file on their own.

## Ocean Chain

```bash
python3 run_phase00_ocean_consolidation.py
python3 run_phase01_ocean_obfuscation.py
python3 run_phase02_ocean_fcl_lcl_split.py
# review the two CSV files in ../phase2_output/, then rehearse the load:
python3 run_phase02_ocean_fcl_lcl_load.py \
    --fcl-file ../phase2_output/Ocean-FCL-YYYY-MM-DD-HH-MM.csv \
    --lcl-file ../phase2_output/Ocean-LCL-YYYY-MM-DD-HH-MM.csv --dry-run
# the same command without --dry-run is the real load
```

| After step | Check before moving on |
|---|---|
| 1 | The log reports the rows written, and `pipeline-error-log.csv` has no new hard fail |
| 2 | An output file with the new run time exists. A missing file means a value had no conversion table entry |
| 3 | Both CSV files exist. A shipment may appear in both, which is valid |
| 4 | The load report says what it deleted and inserted, and the run shows as success in `metadata.etl_runs` |

## Air Chain

```bash
python3 run_phase00_air_consolidation.py
python3 run_phase01_air_obfuscation.py
python3 run_phase02_air_load.py --air-file ../phase1_output/Air-YYYYMMDD-YYYY-MM-DD-HH-MM.xlsx --dry-run
# the same command without --dry-run is the real load
```

The air loader reads the Phase 1 workbook directly. No CSV export is needed.

## The Loaders

- **A question before a real load.** A real load asks whether the earlier step ran (the split for ocean, Phase 0 and Phase 1 for air) and shows the file names. Only `y` continues. Enter or `n` stops before the database is touched. A rehearsal (`--dry-run`) never asks. Scripts and tests add `--yes` to skip the question.
- **Rehearse first.** `--dry-run` runs every check, delete and insert, prints what would change, then rolls everything back. The attempt is recorded in `metadata.etl_runs` as `dry_run`.
- **Database login.** `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and `DB_PASSWORD`, from the environment or a local `.env` file.
- **One transaction.** Every check runs first. A failure changes nothing and prints the reasons in plain words. `--debug` adds the Python traceback.
- **Replacement.** Every `shipment_id` named in the files is deleted from both ocean tables before the insert, so a shipment moves cleanly between FCL and LCL (ADR 020). A new shipment with the same booking year, `shipment_key` and cargo number as a stored one replaces it, even under a new position number.
- **Rows without a `shipment_key`.** They are not loaded, and the load lists them (ADR 020, section 7).
- **A stored shipment with no match.** A stored shipment that is in none of the new files stops the load. A dry run stops the same way. The message lists every such shipment with its identity, the table, the closest shipment in the new files and which of the three parts (booking year, `shipment_key`, cargo number) differ. There is no way past this stop: the source data is fixed and the pipeline run again (SHWX-00105).
- **Freshness.** A file from an earlier calendar day than the data already loaded is refused. A same-day re-run is allowed (ADR 021).
- **Record.** Every attempt, failed and dry runs included, is recorded in `metadata.etl_runs` and `metadata.etl_files`.

## Out-of-Date Inputs

Each step compares the file it is about to use with the file that one was built from. If the input was saved earlier, the script stops before it does anything and names the step to run first. There is no option to continue: the earlier step is cheap, so it is run again.

| Script | Input compared | With | Run first |
|---|---|---|---|
| `run_phase01_*_obfuscation.py` | Newest Phase 0 file | Newest source export in `incoming/` (by the date and time in its name) | The Phase 0 script of that mode |
| `run_phase02_ocean_fcl_lcl_split.py` | Newest Phase 1 ocean file | Newest Phase 0 ocean file | `run_phase01_ocean_obfuscation.py` |
| `run_phase02_ocean_fcl_lcl_load.py` | The FCL and LCL file | Newest Phase 1 ocean file. The two files must also carry the same date and time in their names | `run_phase02_ocean_fcl_lcl_split.py` |
| `run_phase02_air_load.py` | The air file | Newest Phase 0 air file | `run_phase01_air_obfuscation.py` |

## When a Run Stops

The pipeline fails fast and is fixed at the source, then run again. Nothing is edited by hand in an output file or in the database.

| Where | What stops it | Where the reason is |
|---|---|---|
| Phase 0 | Missing or unexpected source columns, or a positive container count without a container type (ADR 019) | The run log and `pipeline-error-log.csv` in `02_Processing/logs/` |
| Phase 1 | A value with no entry in its conversion table | `pipeline-error-log.csv`, with the column and value. Fix the conversion table in both copies, then run again |
| Split | A container type without a known container code | The message on screen |
| Load | A failed check on the files or the database, or a stored shipment with no match in the new files | The message on screen, and the notes of the run in `metadata.etl_runs` |

A one-off correction of loaded data is written as a numbered SQL script in `03_Database/Procedures/`. The project owner runs it in the pgAdmin Query Tool and checks the result before committing.

## Logs

Each run writes its own timestamped log to `02_Processing/logs/`. Hard fails and warnings are also added to `pipeline-error-log.csv` in the same folder.

## Tests

```bash
python3 test_script_help.py          # help and argument handling, no database
python3 test_input_freshness.py      # out-of-date input checks, no database
python3 test_phase0_dedup.py         # Phase 0 duplicate handling, no database
python3 test_container_split.py
python3 test_container_type_gate.py
python3 test_shipment_load_safety.py # starts a throwaway PostgreSQL cluster
python3 test_ocean_load_replace.py   # starts a throwaway PostgreSQL cluster
python3 test_load_freshness.py       # starts a throwaway PostgreSQL cluster
python3 test_air_load_match.py       # starts a throwaway PostgreSQL cluster
```

The cluster tests need `initdb` and `pg_ctl`. They never connect to `shipping_worx`.
