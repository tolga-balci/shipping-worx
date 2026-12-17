# ADR-001 — No Sensitive Company Data in Git

- **Status:** Accepted
- **Date:** 2026-05-22
- **Amended:** 2026-07-19

## 1. Context

Current repo contains:
- `Company Data` folder with datasets

Risk:
- Exposure of sensitive business data

## 1A. Verification (New — 2026-07-19)

Confirmed: `06_Datasets/Company Data/` is excluded from Git via `.gitignore`:

```
06_Datasets/Company\ Data/*
```

This satisfies this ADR's decision for that specific folder. This does not, by itself, guarantee every future sensitive-data folder is covered — each new folder that can hold real business data needs its own `.gitignore` entry added deliberately, not assumed. Two such folders were found uncovered during this verification pass (`02_Processing/phase0_output/`, `01_Ingestion/Raw/{ocean,air}/{processed,failed}/`) — both created after this ADR and the current `.gitignore` were last written. See project checklist for tracking.

## 1B. Amendment (2026-12-01) - Archive Folder

`99_Archive/` held retired copies of data files and was tracked, because the
ignore rule for `Company Data/` matches the original path only. The whole
folder was removed from version control and added to `.gitignore`. Retiring a
file into the archive therefore takes it out of Git. Earlier history still
holds the old copies, so publication uses a repository with fresh history.
Publication rules are recorded in ADR 018.

## 2. Decision

> Only sanitized/anonymized data may exist in Git.

## 3. Rationale

| Factor | Explanation |
|---|---|
| Security | Prevent data leaks |
| Compliance | Align with data governance |

## 4. Benefits

| Benefit | Impact |
|---|---|
| Safety | Protect company data |
| Git hygiene | Smaller repo |

## 5. Trade-offs

| Area | Impact |
|---|---|
| Real testing | Needs controlled access |

## 6. Edge Cases & Mitigation

| Scenario | Risk | Mitigation |
|---|---|---|
| Real data needed | Exposure | Use database |
| Partial anonymization | Leakage | Strict validation |
| New folder created that holds real data (New — 2026-07-19) | Silent exposure until noticed | No automatic mitigation — treat as a standing checklist item whenever a new pipeline-output folder is introduced |

## 7. Consequences

### ✅ Positive
- Secure repo

### ❌ Negative
- Testing requires setup

## 8. Implementation Notes

- Move sensitive data out
- Keep samples only

## 9. Validation & Acceptance Criteria ✅

| Criteria | How to Verify |
|---|---|
| No PII in repo | Scan |
| `Company Data/` excluded (New) | Confirmed 2026-07-19 via `.gitignore` inspection |

## 10. Alternatives Considered

| Option | Why Rejected |
|---|---|
| Store real data | Unsafe |
