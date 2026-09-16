---
name: Epic
about: Multi-issue epic with phases, sub-issues, and acceptance criteria.
title: "feat: [EPIC][domain] Title in sentence case"
labels: ["enhancement"]
---

<!--
Title: feat|ops|fix: [EPIC][{domain}] {Sentence case}
Domains: catalog | ledger | lots | procurement | compliance | platform | identity | location
Link the GitHub Project 3 item. Prefer FR/NFR IDs from docs/github-backlog.md.
Never paste secrets.
-->

**Milestone:** M1 — Data model / M2 — Application / backend layer
**Board:** https://github.com/users/Elmorralito/projects/3/views/1

## Summary

<!-- One paragraph: what, why, MVP boundary. -->

## Canonical documentation

| Document           | Role                    |
| ------------------ | ----------------------- |
| `docs/context.md`  | Ontology and invariants |
| `docs/strategy.md` | Delivery order          |

## Prerequisites

- [ ] <!-- Blocked by issue #NN -->

## MVP scope

<!-- Capability list. Call out deferred work. -->

## Architecture

```text
HTTP → FastAPI routers → application handlers → domain → SQLAlchemy/PostgreSQL
```

- Domain stays in `modules/backend/src/piggies_vetpharma_track` with no FastAPI/SQLAlchemy imports (NFR-5.1).
- Stock is derived from `input_transaction`; never persist balances.

## Sub-issues

- [ ] <!-- FR-x.y / title #NN -->

## Epic acceptance criteria

- [ ] <!-- Measurable done condition -->
- [ ] Tests in CI (`poetry run pytest`)

## Out of scope

- UI, carrier APIs, ML forecasting, animal EHR
