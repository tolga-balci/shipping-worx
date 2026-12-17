Shipping-Worx/
├── 01_Ingestion/
│   └── Raw/
│       ├── ocean/
│       │   ├── incoming/    ← SYMLINK to <external ERP export folder>/ocean (moved from 06_Datasets)
│       │   ├── processed/   ← real local folder — Phase 1 COPIES here, never mutates incoming/
│       │   └── failed/      ← real local folder
│       └── air/
│           ├── incoming/    ← SYMLINK to <external ERP export folder>/air
│           ├── processed/
│           └── failed/
├── 02_Processing/
│   ├── data/{staff,profit}
│   ├── database/            ← ORPHANED — DB_DIR/SQLITE_PATH already removed from config.py (2026-07-16 note). Delete, or repurpose; naming collides with 03_Database otherwise.
│   ├── docs/                ← scope TBD when we get there — currently unclear how this differs from 07_Documentation
│   ├── logs/
│   ├── obfuscation/         ← reserved, Phase 1 target
│   └── scripts/
│       └── (06_Datasets/Source Files/ocean nested duplicate — DELETE, already confirmed empty)
├── 03_Database/              ← unchanged, matches ADR_010
├── 04_Exports/ 05_PowerPlatform/ 08_Project_Control/ 09_Portfolio_Output/   ← unchanged, future phases
├── 06_Datasets/
│   ├── Source Files/         ← REPURPOSED: no longer the live ingestion path. Reserved for actual reference/controlled datasets (UN/LOCODE lists, etc.) per ADR_010's original definition. Empty until Phase 2+ needs it.
│   └── Company Data/         ← unchanged (your manual post-processing archive) — confirm .gitignore coverage
├── 07_Documentation/
│   └── Architecture/         ← CANONICAL ADR source of truth (see above)
├── _Archive/
│   └── Dataverse Roadmap/    ← mark superseded (short README), Dataverse direction was abandoned in favor of Postgres
├── Claude/                   ← personal, out of ADR_010 scope, no action
└── Study Files/               ← personal, out of ADR_010 scope, no action
