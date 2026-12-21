# Migration docs

Working notes for adopting the Papita framework into this repository.

| Doc                                                                                | Role                                                                |
| ---------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| [papita-framework-adoption.md](./papita-framework-adoption.md)                     | Approved strategy, decisions, breaking register, implementation log |
| [papita-adoption-state.md](./papita-adoption-state.md)                             | **Handoff SSOT** — what is on `main` / the epic branch today        |
| [papita-adoption-pending.md](./papita-adoption-pending.md)                         | Ordered backlog and human-approval gates                            |
| [papita-adoption-migrate-checklist.md](./papita-adoption-migrate-checklist.md)     | Today → framework replace map                                       |
| [papita-adoption-test-plan.md](./papita-adoption-test-plan.md)                     | What to run before / after each step                                |
| [papita-idempotency-outbox-swap-plan.md](./papita-idempotency-outbox-swap-plan.md) | Decision and gated plan for keeping app idempotency/outbox tables   |

Framework upstream: `Elmorralito/papita-project-framework`. This app pins **`v0.2.0`**
(see the state doc). Adoption landed in #308–#311; [#297](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/297)
merged the Step 8 / D8 Compose-on-Proxmox pointers. Epic [#304](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/304) closes with the manual **`v2.0.0`** release.
