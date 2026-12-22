---
title: Project Update
date: 2026-08-05
tags: [core-carrier, data-quality, adr-withdrawn]
aliases: [2026-08-05-project-update]
status: reference
source: conversation (2026-08-05)
related: [[2026-08-04 Project Update]]
---

# Project Update

## Reason

Two threads today: a carrier/agency-obfuscation initiative (ADR 014)
that was ultimately withdrawn in full, and a set of real `core.carrier`
additions that surfaced two schema-level constraint issues worth
documenting for future onboarding.

## ADR 014 (Carrier Agency and Forwarder Name Obfuscation) — withdrawn

Preliminary classification work was done against a fresh Phase 1 output
file: 35 distinct real values in `YURT ICI GEMI ACENTESI` were split into
9 carrier-owned-agency candidates (one per real ocean carrier already in
`HAT ADI`) and 26 third-party-forwarder candidates, cross-referenced
against `core.carrier`. Three ambiguous cases were flagged for review
(a placeholder entry already known to be fictitious from an earlier
session, a name collision between two plausible real companies, and a
likely data-entry typo duplicating another forwarder's name).

The initiative was withdrawn before any of this reached a table or file
— no decoy names were finalized, no `core.agency` table was created, no
conversion table was written. The ADR document itself was deleted.
Net effect on the schema and pipeline: zero. No further action planned;
this is not expected to be revisited.

## `core.carrier`: 4 new entries added

Per research from a separate chat, four carriers were added:

- **MTSU**, **QSEU**, **CIRU** — invented placeholder SCAC-style codes
  for three real freight forwarders with no verified registry code on
  file. `source = 'internal_placeholder'`, `is_canonical = false`.
- **YASV** — a verified real SCAC entry. `source = 'verified'`,
  `is_canonical = true`.

Two schema constraints were hit and resolved during the insert, both
worth keeping in mind for any future placeholder-carrier additions:

**`chk_carrier_source`** only accepts `'history'`, `'verified'`, or
`'internal_placeholder'` — an initially-supplied value of `'none'` was
rejected and corrected to `'internal_placeholder'`.

**`chk_iata_code_only_when_not_scac`** rejected all three placeholder
entries outright. Investigation traced the constraint's original intent
back to the session that first built `core.carrier`: every row was
designed to be verifiable against one of exactly two real external
registries — SCAC (`is_scac = true`) or IATA (`iata_code` populated, for
airlines). That two-population design never anticipated a third
category: invented placeholders for real companies with no registry
code on file at all. Rather than work around the constraint by
misrepresenting these three as SCAC-verified or as airlines, the
constraint itself was amended to add an explicit, documented exception:
`OR source = 'internal_placeholder'`. This preserves the original
guarantee for every genuinely real carrier while giving placeholders
their own honest carve-out.

Also clarified during this work: the `iata_code` column holds real
2-letter IATA **airline** designators only (confirmed against the 5
existing air-carrier rows) — the numeric reference values initially
proposed for two of the new entries didn't belong there and were
dropped to `NULL`, since none of the four new carriers are airlines.

All 4 rows and both constraint changes independently verified after
commit.

## Open items

- [ ] **DMAL / DZNA carrier-code classification** raised late in the
      session — both should categorize as DHL Global Forwarding
      (ocean/NVOCC freight), distinct from `DHLC` (DHL's express/parcel
      code). Not yet resolved: investigation into whether the existing
      `DGIE` entry already represents Global Forwarding was blocked by
      the Postgres MCP connector going unresponsive twice. Carried to
      the next session.
