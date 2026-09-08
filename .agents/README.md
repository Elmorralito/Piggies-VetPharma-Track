# Agent adapters

This directory exposes agent instruction files and project skills for Codex, Claude Code, and similar tools.

## Adapter files

| Path        | Target                 |
| ----------- | ---------------------- |
| `AGENTS.md` | `../.cursor/AGENTS.md` |
| `CLAUDE.md` | `../.cursor/CLAUDE.md` |

Edit the canonical files under [`.cursor/`](../.cursor/).

## Skills

| Path under `.agents/skills/` | Notes                                  |
| ---------------------------- | -------------------------------------- |
| `git-msg/`                   | Semantic commit messages for this repo |
| `token-manager/`             | Token counting / chunking helper       |

This backend is **FastAPI + SQLAlchemy + asyncpg + PostgreSQL**, not a Node/web monorepo and not Supabase Auth. Keep skills scoped to Python, Postgres, and inventory invariants in [`docs/context.md`](../docs/context.md).
