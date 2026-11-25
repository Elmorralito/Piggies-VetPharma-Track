# Apache Superset BI embed (Option B)

Insights report routes can render Apache Superset dashboards inside the workbench when embed is enabled. Native React reports remain the automatic fallback.

## Flow

1. Operator opens `/insights` or a report tab (`/insights/stock`, …).
2. `InsightsFrame` asks `POST /v1/insights/embed-token` for a Guest JWT + dashboard UUID.
3. If `enabled=false` or minting fails → native React children render.
4. If enabled → `@superset-ui/embedded-sdk` mounts `/bi/embedded/{uuid}` with RLS clauses from the caller’s Insights horizon.

## Enable (lab)

**Prerequisite:** VMID **235** (`piggies-reporting` at `172.16.20.12`) must exist — apply the
papita spoke with `manage=true` (Atlantis live project `piggies-reporting`; see that repo’s
`stacks/piggies-reporting/README.md`). Until then keep `values.lab.yaml` → `reportingBi.enabled: false`
so Insights stays on native React (AI deep analysis is unaffected either way).

Order matters: create the K8s Secret **before** `helm upgrade` with `reportingBi.enabled: true`
(and `reportingBi.existingSecret: piggies-reporting-bi`).

1. **Postgres (misc-core `piggies`):** apply Alembic `0104`, then grant LOGIN:

   ```bash
   # papita-terraform-proxmox-lab/stacks/piggies-reporting/addons
   export PIGGIES_BI_RO_PASSWORD='…'   # URL-safe
   ./scripts/provision_piggies_bi_ro.sh
   ```

2. **Superset VM 235** (`172.16.20.12:8088`): copy `addons/.env.example` → `.env`. Set:

   - `SUPERSET_GUEST_TOKEN_JWT_SECRET` — **same** value as K8s `SUPERSET_GUEST_TOKEN_SECRET`
   - `PIGGIES_BI_RO_DB_URI` — password from step 1
   - `SUPERSET_METADATA_DB_URI` — `superset_meta` on misc-core

   Bring up compose, then on the VM run bootstrap + chart seed (see papita
   `addons/superset/assets/ASSETS.md`):

   ```bash
   docker exec superset-app python /app/scripts/bootstrap_superset_assets.py
   docker exec superset-app python /app/scripts/seed_superset_charts.py
   ```

   Optionally export `piggies_dashboards_bundle.zip` so `superset-init` re-imports on recreate.
   Guest JWT: `SUPERSET_GUEST_TOKEN_JWT_SECRET` on the VM **must** match K8s
   `SUPERSET_GUEST_TOKEN_SECRET` (use papita `scripts/sync_guest_jwt_env.sh`).

3. **UUID lockstep** (optional CI/local check):

   ```bash
   python3 stacks/piggies-reporting/addons/scripts/check_dashboard_uuids.py \
     /path/to/Piggies-VetPharma-Track/.../insights_superset_embed.py
   ```

4. **K8s Secret + Helm:**

   ```bash
   GUEST_SECRET="$(openssl rand -base64 48)"
   # also put GUEST_SECRET into VM .env as SUPERSET_GUEST_TOKEN_JWT_SECRET
   kubectl -n piggies-vetpharma create secret generic piggies-reporting-bi \
     --from-literal=SUPERSET_GUEST_TOKEN_SECRET="$GUEST_SECRET" \
     --from-literal=SUPERSET_GUEST_TOKEN_AUDIENCE=piggies-superset \
     --from-literal=SUPERSET_GUEST_TOKEN_EXP_SECONDS=300

   # helm upgrade … -f values.yaml -f values.lab.yaml
   ```

   Lab overlay enables `reportingBi` and routes Ingress **`/bi`** → VM `:8088`. Public edge uses Envoy `HTTPRoute` `/bi` in `papita-terraform-proxmox-lab/stacks/k8s-ha/addons/edge/routes/piggies-placeholder.yaml`.

5. **Smoke:** open `http://piggies.lab.papita/insights` — embedded canvas when token + dashboards exist; otherwise native React tables.

## App notes

- Dashboard UUIDs are deterministic (cost vs quantity-only maps). `panel` is reserved for a future home/triage surface; `/insights` maps to `overview`.
- Guest JWT claim for RLS is `rls_rules` (Superset guest token contract).
- `SUPERSET_INTERNAL_URL` / `vmAddress` are for Ingress + NetworkPolicy; minting does not HTTP-call Superset.
- Deep analysis (`POST /v1/insights/ai-analysis`) write-through persists to `insights_ai_assessment_snapshot`
  → `v_bi_ai_assessments`. The Insights UI refreshes the embedded canvas after a successful run and
  aligns URL filters with the analysis horizon so RLS and charts share scope.
