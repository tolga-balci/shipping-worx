# ShippingWorx — April 2026 Project Update

## Status Flag

This month's work sits on the **Dataverse / Power Platform track**. Nothing later (starting mid-June) will ever references Dataverse, Power Platform, PowerApps, or Power Automate again. The production system that eventually shipped is Python + SQLite. Treat this month as an **abandoned architectural direction**, not a foundation the current pipeline builds on. Recorded here as history, not as still-relevant infrastructure.


## What Happened

| Area | Detail |
|---|---|
| Repo | Shipping-Worx GitHub repository created |
| Environment | Microsoft 365 Power Platform dev environment set up |
| Pipeline code | None — no ShippingWorx-specific builds this month |
| Data cleanup scripts | `vendor_anonymize.py` (anonymizes vendor names in production data), `shipping_data_cleanup.py` (replaces non-standard names/abbreviations/non-UTF-8 text), `container_data_cleanup.py` (normalizes non-standard container notation, e.g. `40H`, `4R`, `20S`, into unique values) |

## Architecture Decisions

- **Data window fixed:** Starting from 2025 going forward.
- **Anonymization:** production data is being anonymized so no real vendor/customer names persist in the working dataset.
- **Language standardization:** Python selected as the primary implementation language going forward, explicitly *not* Office Scripts, VBA, or C#, "to the maximum extent possible." This decision held — the eventual pipeline is pure Python.

## Concepts Covered

Dataverse fundamentals, Power Platform administration, Dataverse vs. SQL trade-offs, business rules, PowerApps delegation, and PowerApps Word/Excel templates.

## Reflection (as recorded)

Setup and basics month — no substantive reflection captured beyond that framing.

## Learn Modules Referenced

- Describe business value of Microsoft Power Platform
- Manage Microsoft Power Platform environment
- Demonstrate capabilities: Power Pages, Power Apps, Power Automate
