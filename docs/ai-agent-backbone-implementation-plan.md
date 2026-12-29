# Implementation Plan: Pluggable AI Analysis Backbone (Phases 1–3)

> **Status:** Plan only — no application code, migrations, or infra modified yet.
> **Research basis:** [`docs/ai-agent-backbone-research.md`](ai-agent-backbone-research.md)
> **Reference module:** `/home/nkwn/Projects/papita-projects/save-ma-money`

## Confirmed Decisions

1. **Config ownership:** Tenant-admin-managed encrypted API keys and provider settings (scoped by `tenant_id`, gated by `insights.configure`).
2. **Backend transport options:** All options enabled — Direct REST API key (`api_key`), official provider SDKs (`anthropic`, `google-genai`), and LAN/local fallback (`lan_local`).
3. **Consensus weighting:** Separate threshold profiles in `ensemble_consensus.py` for `calibrated_classifier` (`FinSentQwen-14B`) vs. `generative_agent` (Claude, Gemini, Cursor) to maintain quality levels.
4. **Local CLI integration:** Browser-native CLI bridge (`@papita/browser-cli-bridge` from `papita-project-framework#15`) is in v1 scope.
5. **Cursor CLI safety:** `--force` is **strictly prohibited**; enforce fail-closed read-only invocation.

---

## Phase 1 — Port Extension, Dual Thresholds, Guardrails & Cache Key

### 1.1 Reuse Shared Platform Modules (`papita-project-framework#15`)

> **Platform upgrade:** Bump `papita-platform` in `modules/backend/pyproject.toml` from `v0.2.0` to the release containing `papita-project-framework#15` (`>= v0.4.0`) instead of copying files from `save-ma-money`.

| Capability                               | Shared Module (`papita-project-framework`)                                               | Notes                                                                                   |
| ---------------------------------------- | ---------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| **SSRF-safe HTTP & DNS pinning**         | `papita.ai.guard`, `papita.ai.pinning` (`PinnedAsyncTransport`, `validate_outbound_url`) | Stronger than `save-ma-money`'s URL-only validator.                                     |
| **Bounded retry & error classification** | `papita.ai.retry` (`RetryPolicy`, `is_retryable`, `parse_retry_after`)                   | Wrap with `remaining_timeout(...)` (`application/ai_call_budget.py`).                   |
| **API key encryption**                   | `papita.crypto.keyring`                                                                  | Replaces bespoke `crypto.py` Fernet wrapper.                                            |
| **Prompt framing & XML escaping**        | `infrastructure/ai/prompt_templates.py` (thin Piggies module)                            | Holds versioned `ANALYSIS_PROMPT_VERSION` + `<analysis_input_data>` delimiter escaping. |

### 1.2 Extend `FinancialAspectModelPort` & Report Provenance

- **File:** `modules/backend/src/piggies_vetpharma_track/application/ports/financial_aspect_model.py`
  - Add frozen dataclasses:
    - `ReportProvenance` (`provider`, `transport`, `model_id`, `source_kind: Literal["calibrated_classifier", "generative_agent"]`, `prompt_version`, `schema_version`, `parameters`, `envelope_sha256`, `heuristic_version`, `latency_ms`, `usage`, `validation_attempts`, `fallback_used`).
    - `AspectAnalysisResult` (`aspects: Mapping[str, AspectScore]`, `provenance: ReportProvenance`, `overall_summary: str | None = None`, `risk_flags: tuple[str, ...] = ()`, `rationales: Mapping[str, str] | None = None`, `cited_metric_keys: Mapping[str, tuple[str, ...]] | None = None`).
  - Keep `score_passage(...)` intact for backward compatibility with `HttpFinSentQwenLlamaClient` and `NullFinancialAspectClient`, and add `analyze_passage(...) -> AspectAnalysisResult | None` (with a thin default adapter wrapping `score_passage` for non-generative classifiers).

### 1.3 Versioned Structured Output Schema

- **New file:** `modules/backend/src/piggies_vetpharma_track/domain/insights/report_contract.py`
  - Pydantic v2 contract `ReportSchemaV1` (`ConfigDict(extra="forbid")`):
    - `schema_version: Literal["report-schema-v1"]`
    - `aspects: list[AspectItemV1]` (validator enforces all 5 canonical `ASPECTS` exactly once, finite `Decimal`s in `[0, 1]`, sum `1.0 ± 0.02`).
    - `overall_summary: str` (max 600 chars).
    - `risk_flags: list[RiskFlagLiteral]`
  - Shared validator `validate_and_ground_report(raw_payload, allowed_metric_keys, aliases)` used by **both** server-side adapters (Phase 2) and the browser CLI validation endpoint (Phase 3).

### 1.4 Separate Consensus Threshold Profiles

- **File:** `modules/backend/src/piggies_vetpharma_track/domain/insights/ensemble_consensus.py`
  - Introduce frozen dataclass `ConsensusThresholds(critical_aspect_neg: Decimal, critical_kev_noul: Decimal, warning_ensemble: Decimal, divergence_gap: Decimal, finqwen_weight: Decimal, kev_weight: Decimal)`:
    - `CALIBRATED_CLASSIFIER_THRESHOLDS` (current defaults: `0.65`, `0.65`, `0.50`, `0.40`, `0.60`, `0.40`).
    - `GENERATIVE_AGENT_THRESHOLDS` (stricter initial conservative profile pending Phase 4 calibration, e.g., higher `critical_aspect_neg` / lower `finqwen_weight` so an uncalibrated generative score cannot unilaterally fire a `confirmed_critical` alert without `Kev-0.8B` or deterministic threshold agreement).
  - Pass `source_kind` into `synthesize_ensemble_analysis(...)` and include `provenance` in `TenantLocationFinancialAnalysis`.

### 1.5 Cache Key & Diagnostics Persistence (`#316`)

- **File:** `modules/backend/src/piggies_vetpharma_track/application/use_cases/insights_ai_support.py`
  - Extend `build_insights_ai_cache_key(...)` to include optional `provider`, `transport`, `model_id`, `prompt_version`, and `schema_version` so switching providers/models never serves a stale cached analysis from a different backbone.
- **File:** `modules/backend/src/piggies_vetpharma_track/application/use_cases/insights_deep_financial_analysis.py`
  - Serialize/deserialize `provenance` inside `_serialize_analysis` / `_deserialize_analysis`.
  - Populate `payload_jsonb.diagnostics` in `insights_ai_assessment_snapshot` (currently `null` per `#316`) with per-call `latency_ms`, HTTP status, circuit-breaker state, and failure reason for both `Kev-0.8B` and the active analysis backbone.
  - Surface degraded/fallback runs in structured logs and metrics (not silently indistinguishable from healthy `200 OK`).

### 1.6 Phase 1 Unit Tests

- `tests/unit/ai/test_guardrails.py` (SSRF metadata/private/credential blocks, XML escaping).
- `tests/unit/ai/test_resilience.py` (retryable vs. permanent errors, budget cap).
- `tests/unit/insights/test_report_contract.py` (missing/duplicate aspects, probability sum tolerance, unknown `cited_metric_keys`).
- `tests/unit/insights/test_ensemble_consensus_thresholds.py` (`calibrated_classifier` vs. `generative_agent` divergence behavior).
- Verify `insights_ai_support` cache key uniqueness across provider/model/prompt version.

---

## Phase 2 — Tenant-Admin-Managed Config, DB Migration & All Server-Side Adapters

### 2.1 Dependencies (`modules/backend/pyproject.toml`)

- Bump `papita-platform` from `v0.2.0` to the release closing `papita-project-framework#15` (`[fastapi,sqlalchemy,auth,redis,hatchet,ai,crypto,ai-anthropic,ai-gemini]`).
- `cryptography>=44` and `httpx>=0.28` are **already present**.
- Official SDKs (`anthropic`, `google-genai`) come in via the framework's optional `ai-anthropic` / `ai-gemini` extras so core installs stay lean.

### 2.2 Alembic Migration `0118_tenant_ai_backbone_config.py`

- Previous head: `modules/backend/alembic/versions/0117_po_invoice_event_time_backfill.py`
- New table: `tenant_ai_provider_config` (RLS-enabled on `tenant_id`, matching existing tenancy pattern):
  - `tenant_id UUID PRIMARY KEY REFERENCES tenant(id) ON DELETE CASCADE`
  - `enabled BOOLEAN NOT NULL DEFAULT FALSE`
  - `active_provider TEXT NOT NULL DEFAULT 'finsentqwen_llama'` (`finsentqwen_llama` | `anthropic` | `google_gemini` | `openai_compat` | `browser_cli`)
  - `active_transport TEXT NOT NULL DEFAULT 'lan_local'` (`lan_local` | `api_key_rest` | `sdk` | `browser_cli`)
  - `pinned_model_id TEXT` (reject `"auto"` when `enabled = true` and `active_transport != 'lan_local'`)
  - `base_url TEXT` (SSRF-validated on write via `validate_endpoint_url`)
  - `encrypted_api_key TEXT` (Fernet ciphertext; never returned in API responses)
  - `api_key_hint TEXT` (last 4 chars only, e.g., `...a1b2`)
  - `cli_bridge_enabled BOOLEAN NOT NULL DEFAULT FALSE`
  - `lan_enabled BOOLEAN NOT NULL DEFAULT TRUE`
  - `cloud_api_enabled BOOLEAN NOT NULL DEFAULT FALSE`
  - `version INT NOT NULL DEFAULT 1` (optimistic concurrency -> `409 STALE_VERSION`)
  - `updated_by_user_id UUID`
  - `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`
- **Config key / secret:** Add `ai_config_encryption_key: str = ""` to `infrastructure/config/settings.py` (Fernet key; fail closed with `503` if an admin tries to save a cloud API key while unset). Never expose to frontend or store in `localStorage`.

### 2.3 Server-Side Adapters (`modules/backend/src/piggies_vetpharma_track/infrastructure/ai/`)

Reuse `papita.ai.adapters` (`AnthropicAdapter`, `GeminiAdapter`, `OllamaAdapter`, `OpenAICompatibleAdapter`) and `papita.crypto.keyring` directly once `papita-project-framework#15` lands — only thin Piggies wiring lives here:

| New File                       | Transport                            | Key Details                                                                                                                                                                                                                              |
| ------------------------------ | ------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `prompt_templates.py`          | Shared                               | Versioned `ANALYSIS_PROMPT_VERSION = "analysis-prompt-v1.0.0"` + read-only `<analysis_input_data>` framing + JSON Schema injection.                                                                                                      |
| `platform_backbone_adapter.py` | `api_key_rest` / `sdk` / `lan_local` | Thin adapter mapping `FinancialAspectModelPort` -> `papita.ai` REST/SDK/OpenAI-compat adapters (`temperature=0`, pinned `model_id`, `response_schema`, 1-shot schema repair, `Null` fallback, `ReportProvenance` + diagnostics capture). |
| `backbone_factory.py`          | Router/DI                            | Resolves `tenant_ai_provider_config` (decrypting key via `papita.crypto.keyring`) -> concrete `FinancialAspectModelPort` implementation (falls back to `NullFinancialAspectClient` if disabled/misconfigured).                           |

### 2.4 Backend Admin API (Follows `routers/insights_admin.py` Pattern)

- **File:** `modules/backend/src/piggies_vetpharma_track/presentation/api/routers/insights_admin.py` (or sibling `insights_ai_admin.py`)
  - Require `insights.configure` permission + `Idempotency-Key` on writes + `expected_version` (`409 STALE_VERSION`).
  - `GET /v1/insights/ai-config` -> returns config + `has_api_key` + `api_key_hint` (never plaintext key).
  - `PUT /v1/insights/ai-config` -> updates provider, transport, `pinned_model_id`, `base_url` (SSRF-checked), permission toggles, and optional `api_key` / `clear_api_key`.
  - `POST /v1/insights/ai-config/models` -> model discovery for selected provider/transport (reusing `save-ma-money`'s discovery pattern).
  - `POST /v1/insights/ai-config/test` -> bounded dry-run connectivity check against a synthetic minimal fixture (no tenant data sent).

### 2.5 Admin UI (`modules/frontend/src/app/(app)/admin/insights/`)

- Add an **AI Analysis Backbone** settings section matching existing Insights admin styling:
  - Transport selector (`REST API Key`, `Official SDK`, `LAN / Local`, `Browser CLI Bridge`).
  - Provider + pinned model ID picker (disallows `"auto"`).
  - Write-only API key input showing only `Configured (••••xxxx)` badge and **Clear** action.
  - Per-transport enable toggles (`Cloud API`, `LAN/Local`, `Browser CLI Bridge`).
  - Save with `expected_version` + **Test Connection** button.

### 2.6 Phase 2 Integration Tests

- `tests/integration/api/test_insights_ai_config.py`: RBAC (`insights.configure`), `409 STALE_VERSION`, plaintext key never returned, SSRF rejection, `"auto"` model ID rejection.

---

## Phase 3 — Browser-Native Local CLI Bridge (v1 Scope)

### 3.1 Extension & Native Messaging Host (`@papita/browser-cli-bridge`)

- **Consume `@papita/browser-cli-bridge`** from `papita-project-framework#15` (`packages/ts/browser-cli-bridge/`) instead of copying `save-ma-money/modules/browser-cli-bridge/`:
  - Already ships `MODEL_PATTERN`, `LIMITS` (`128 KiB` frame / `64 KiB` output / `90s` timeout / `10 req/min`), strict env allowlist, `--` prompt delimiter, `claude` (`--tools "" --strict-mcp-config --no-session-persistence`), and `cursor` (`--mode=ask --sandbox enabled`, **no `--force`**).
  - `#15` adds standalone `gemini` CLI, `outputFormat: "json"` + `--json-schema`/`--bare` for `claude`, `latencyMs` in `RunResult`, and policy regression tests forbidding `--force` and `--dangerously-skip-permissions`.

### 3.2 Backend Prepare + Validate Two-Step Endpoints

Because the browser extension executes the CLI on the user's workstation, **never let the frontend render unvalidated CLI output directly**:

1. **`POST /v1/insights/ai-analysis/prepare`** (`insights.view`, respects `insights.cost.view`):
   - Runs deterministic SQL/Decimal reads + anonymizer (`ScopeRefAliasTable`).
   - Returns `{ envelope_id, envelope_sha256, system_prompt, user_prompt, json_schema, prompt_version, schema_version, expires_at }` (stored briefly in Redis keyed by `envelope_id` along with `alias_table` and `allowed_metric_keys`).
2. **Frontend invokes `modules/frontend/src/lib/cliBridge.ts`:**
   - Sends prompt + schema to `@papita/browser-cli-bridge` only after explicit user click and extension consent.
   - Displays clear notice if `cursor` fails closed without `--force`.
3. **`POST /v1/insights/ai-analysis/validate`** (`insights.view`, `Idempotency-Key`):
   - Accepts `{ envelope_id, raw_output, provider, model_id, latency_ms }`.
   - Loads server-side `alias_table` + `allowed_metric_keys` for `envelope_id`.
   - Runs `validate_and_ground_report(...)` + `synthesize_ensemble_analysis(..., source_kind="generative_agent")` + `verify_analysis_against_facts(...)`.
   - Caches and returns the exact same `TenantLocationFinancialAnalysisResponse` shape as server-side transports (with `transport="browser_cli"` provenance).

### 3.3 Security & Contract Tests for Phase 3

- `tests/integration/api/test_insights_ai_browser_bridge.py`: prepare/validate round-trip, tampered/hallucinated `cited_metric_keys` rejected, expired `envelope_id` rejected, cross-tenant `envelope_id` rejected, `cost.view` redaction preserved.
- `@papita/browser-cli-bridge` tests (`test/policy.test.ts`, `test/runner.test.ts`) in `papita-project-framework#15`: `--force` / `--dangerously-skip-permissions` blocked, env allowlist enforced, `gemini` + JSON output verified.
- `modules/frontend`: unit tests for `cliBridge.ts` and admin settings panel (verify zero `localStorage` usage for keys/tokens).

---

## Verification Checklist Before Moving to Phase 4 (Parity Eval) & Phase 5 (`FinSentQwen-14B` Removal)

- **Source doc updates:** Track cross-repo links: `papita-project-framework#15`, `Piggies-VetPharma-Track#316`, `Piggies-VetPharma-Track#318`, `save-ma-money#310`, `papita-terraform-proxmox-lab#152`.
- `poetry run pytest` (backend unit + integration tests)
- `cd modules/frontend && npm run lint && npm run typecheck`
- `@papita/browser-cli-bridge` tests run in `papita-project-framework` (CI)
- Verify `payload_jsonb.diagnostics` is populated on persisted snapshots (`#316`).
- Verify `Kev-0.8B` `GET /v1/health` alignment and post-CUDA `KEV_TIMEOUT_SECONDS` tuning on `pve-005` (`#152` / `#316`).
- Verify Docker Compose prod invariants (`user: "10001"`, `read_only: true`, `cap_drop: [ALL]`) remain intact — no new sidecar container required.
- Note for Phase 5 (`#316`): `infrastructure/ai/finsentqwen_llama_client.py`, `FINSENTQWEN_*` env vars/settings, `configmap/piggies-finsentqwen-score-head`, and `degraded_reason: "finsentqwen_unavailable"` are scheduled for full removal (do not keep as a permanent `lan_local` adapter).
