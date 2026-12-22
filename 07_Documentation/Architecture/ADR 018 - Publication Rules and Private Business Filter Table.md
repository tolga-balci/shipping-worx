## ADR 018 - Publication Rules and Private Business Filter Table

- **Status:** Accepted
- **Date:** 2026-12-01
- **Revised:** 2026-12-22 (project update notes published, Section 7)
- **Owner(s):** Tolga Balcı
- **Scope:** Shipping-Worx
- **Related:** ADR 001 (No Sensitive Company Data in Git)


### 1. Context

The project history is to be published in a new GitHub repository. A review
of the tracked files found three kinds of content that must not be public:

- the name of the ERP application that produces the source exports, used in
  conversion table file names, column headers, identifiers and comments
- real values from the conversion tables, quoted in comments
- business filter values written directly into `config.py`, two of which
  contain the application name and are matched against raw source data

A plain find and replace was not safe for the third group: renaming a filter
value would have stopped rows from being excluded without any error.


### 2. Decision

1. The application is referred to as `ERP`. Conversion tables are named
   `ConversionTable-ERP*.csv` and their headers use the `erp_` prefix.
2. The representative exclusions, firm exclusions and consignee renames are
   read from `BusinessFilter-Values.csv`, a private table kept beside the
   conversion tables (both copies) and never tracked.
3. `config.py` stops with an error when that file, or one of its three lists,
   is missing or empty.
4. Rules for public content:

| Content | Rule |
|---|---|
| Name of the ERP application | never published |
| Content of the ERP conversion tables (real names, source status texts) | never published |
| Real carrier names | allowed: vessel, voyage, port and destination obfuscation breaks the link to real shipments |
| Generic source column headers found in any ERP | allowed |
| Values held in the database (decoy identities, assigned identifiers) | allowed, except the history archive, which is not quoted |
| `08_Project_Control/` | the dated project update notes are published, after sanitizing and a scan (Section 7). Revised 2026-12-22 |
| `99_Archive/` | not published |


### 3. Alternatives Considered

| Option | Why not chosen |
|---|---|
| Move all raw column headers into private configuration | large refactor with little protective value for generic headers |
| Replace the application name only in a publication copy | public and working files would diverge on every change |
| Replace the name everywhere, including filter values | silently disables two filters |


### 4. Consequences

- Every machine that runs the pipeline needs the renamed tables, the changed
  header rows and `BusinessFilter-Values.csv`.
- A reader of the public repository cannot run the pipeline without private
  tables and source data. This is intended.
- Dated notes written before 2026-12-01 used the earlier file names. The sanitizing of 2026-12-22 (Section 7) changed them to the `ERP` names.


### 5. Validation

- Phase 0, Phase 1 and the ocean split gave identical outputs before and after
  the change on a copy of the same inputs.
- A missing file and an emptied filter list each stopped the configuration
  import.
- A scan of the files to be published reported no application name.


### 6. Implementation Notes

- `config.py`: `BUSINESS_FILTER_FILE`, `_load_business_filter()`,
  `REPRESENTATIVE_EXCLUSIONS`, `FIRM_EXCLUSIONS`, `ALICI_RENAMES`
- `02_Processing/obfuscation/BusinessFilter-Values.csv`, mirrored in
  `06_Datasets/Company Data/`; columns `filter_list;match_value;replacement`


### 7. Revision 2026-12-22: Project Update Notes Are Published

The dated notes in `08_Project_Control/` show the progress of the project, so Tolga decided to publish them. They had been written for private use and the original rule kept the folder out of the repository.

A review of the notes found the following kinds of content, none of which may be public:

| Found in the notes | Treatment |
|---|---|
| The ERP application name, including inside file names | replaced by `ERP`, as in the conversion table file names |
| The employer name and the names of the legacy project's files | replaced by a generic description |
| Real names of customers, vendors, vessels, staff and third-party agents | removed. Counts, ticket numbers and decoy identifiers stay |
| Raw source spellings mapped to codes (for example agency names) | removed. The resulting codes stay |
| Source status texts | removed. The English status stays |
| Personal attributes of staff used as context for decoys | removed |

Decoy identities and carrier names that exist in the database stay, as in the table of Section 2.

The rule from now on: a note never quotes a real value from the conversion tables, and a scan against those tables runs before a note is published. The first publication, on 2026-12-22, held the notes named `Project Update`. The monthly updates and the two phase notes followed the same day, after the same review. Every file in `08_Project_Control/` is now published.
