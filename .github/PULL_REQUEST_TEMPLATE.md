<!--
Title: Conventional Commits, e.g. feat(ledger): enforce append-only transactions
Never paste secrets, tokens, passwords, private keys, or credentialed connection strings.
Name env *variables* only (e.g. DATABASE_URL) — never their values.
-->

**Branch:** `<!-- branch -->` · **Base:** `main`

## Summary

<!-- 2–4 sentences: why this change exists and what shipped. -->

## Out of scope

- <!-- deferred work, non-goals -->

## Changes

<!-- Group by area (domain / API / migrations / docs / tests / CI). -->

## Checks already run

- [ ] `poetry run pytest`
- [ ] `pre-commit run --all-files` (or note not run)
- [ ] `/bin/bash .github/scripts/supply_chain_check.sh` if deps changed

## QA / test plan

- [ ] <!-- remaining verification -->

## Risks

- <!-- breaking schema, invariants, follow-ups — or None identified -->

## References

- <!-- issue IDs, docs/context.md, FR/NFR IDs -->
