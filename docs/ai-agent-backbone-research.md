# Replacing `FinSentQwen-14B` with User-Specified AI Agents (Claude, Cursor, Gemini)

> [!NOTE]
> **Issue context incorporated:** Findings from [`Elmorralito/papita-terraform-proxmox-lab#152`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/issues/152) and [`Elmorralito/Piggies-VetPharma-Track#316`](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/316) are incorporated below (Phase 0 complete). Both issues are `OPEN` and mandate decommissioning `FinSentQwen-14B` so `Kev-0.8B` (`:8009`) can move from CPU to GTX 1050 CUDA on `pve-005`.

---

## 1. Executive Summary & Recommendation

**Recommended primary path:** Replace `FinSentQwen-14B` behind the existing **`FinancialAspectModelPort`** (`modules/backend/src/piggies_vetpharma_track/application/ports/financial_aspect_model.py:37-45`) with a **pluggable, structured-output adapter layer** reusing `save-ma-money`'s security guardrails, SSRF checks, retry policies, and browser-to-local CLI bridge — while keeping **all deterministic SQL/Decimal heuristics unchanged outside the LLM** and adding separate consensus threshold profiles in `ensemble_consensus.py` for generative agents.

**Transport options (all enabled, tenant-admin-managed):**

1. **Direct Cloud API Key (`api_key` REST) & Official Provider SDK (`anthropic` / `google-genai`):** Both enabled for server-side analysis using pinned exact model IDs, tenant-admin-managed Fernet-encrypted API keys at rest, `temperature=0`, and native JSON Schema structured outputs. Best operational fit for hardened read-only Docker/Proxmox containers (`user: "10001"`, `read_only: true`, `cap_drop: [ALL]`).
2. **Browser-Native Local CLI Bridge (`browser_cli`, in v1 scope):** Consumes `@papita/browser-cli-bridge` from `papita-project-framework#15` for `claude` and `gemini` (and `cursor` in `--mode=ask --sandbox enabled`, strictly without `--force`), with out-of-DOM risk consent and server-side Pydantic validation of returned JSON before caching or rendering. Keeps user CLI credentials off the Piggies server.
3. **Optional LAN/offline fallback (`lan_local`):** Keep `HttpFinSentQwenLlamaClient` / OpenAI-compatible LAN endpoints (Ollama, vLLM, `llama.cpp`) available as a drop-in adapter, plus existing `NullFinancialAspectClient` degradation so core reporting never fails.

**Critical caveat on calibration parity:** `FinSentQwen-14B` is a _non-generative 3-class linear score head_ (`ECE = 0.007`) producing calibrated `[positive, negative, no signal]` probabilities. Frontier generative models (Claude, Gemini, Cursor) **do not natively output calibrated `ECE = 0.007` probabilities**. Per confirmed decision #3, the report contract records `source_kind: "calibrated_classifier" | "generative_agent"`, applies **separate consensus thresholds for generative agents** to preserve quality, and gates threshold tuning behind golden-fixture parity evaluation.

---

## 2. Issue Context & Current `FinSentQwen-14B` Baseline

### 2.1 GitHub Issues Status (Verified via `gh`)

- **`papita-terraform-proxmox-lab#152` (`OPEN`):** Onboards `barely-ai-agent` as PVE node `pve-005` (i7-7700HQ 8 threads, 31 GiB RAM, GTX 1050 4096 MiB VRAM), retires `FinSentQwen-14B` (`3872 / 4096 MiB` / 94.5% VRAM, `6.3 GiB` RAM), and deploys `jaredpalmer/kev-0.8b@v1.0` (`:8009`) on **`--device cuda`** (LXC GPU passthrough, or isolated host venv fallback). Preserves QDevice and plans 3-to-5 node demand scaling.
- **`Piggies-VetPharma-Track#316` (`OPEN`):** Requires:
  1. **Removing `FinSentQwen-14B` integration** (`FINSENTQWEN_BASE_URL`, `FINSENTQWEN_API_KEY`, `FINSENTQWEN_TIMEOUT_SECONDS`, `FINSENTQWEN_SCORE_HEAD_PATH`, `configmap/piggies-finsentqwen-score-head`, `infrastructure/ai/finsentqwen_llama_client.py`, and `degraded_reason: "finsentqwen_unavailable"`). Recorded prod run hit `RemoteDisconnected`, opened the 60s circuit breaker, and returned degraded `200 OK` after **40,034 ms** (forcing `Kev-0.8B` onto `--device cpu`, ~39.4s latency).
  2. **Hardening `Kev-0.8B` (`:8009`):** Re-benchmark CUDA latency on `pve-005`, tune `KEV_TIMEOUT_SECONDS` (currently `45s`), populate `payload_jsonb.diagnostics` in `insights_ai_assessment_snapshot` (currently `null`) with per-call `latency_ms`, HTTP status, circuit-breaker state, and failure reason, align/add `GET /v1/health` (currently `404`), and surface degraded fallbacks in metrics/logs.

### 2.2 Current Piggies Architecture (Verified in Repo)

| Layer                              | File & Lines                                                                                                                  | Role                                                                                                                                                                                                                                                                                                                                     |
| ---------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Port**                           | `modules/backend/src/piggies_vetpharma_track/application/ports/financial_aspect_model.py:10-45`                               | Defines `ASPECTS` (5 canonical strings), `SENTIMENT_CLASSES` (`positive`, `negative`, `no signal`), frozen `AspectScore` (4 `Decimal` fields), and `FinancialAspectModelPort.score_passage(company, passage_text) -> Mapping[str, AspectScore] \| None`.                                                                                 |
| **Companion Port**                 | `modules/backend/src/piggies_vetpharma_track/application/ports/decision_model.py:72-85`                                       | `DecisionModelPort` for `Kev-0.8B` (`:8009/v1/systemone`, non-generative `choice` / `noul` / `score`).                                                                                                                                                                                                                                   |
| **Current Adapter**                | `modules/backend/src/piggies_vetpharma_track/infrastructure/ai/finsentqwen_llama_client.py:143-180`                           | `HttpFinSentQwenLlamaClient` sends 5 progressive aspect prefixes to `llama.cpp` native `POST /embeddings` (`--pooling none` / last token), multiplies `5 × 5120` hidden vectors by `finsentqwen-score-head.json`, applies `softmax`, and wraps calls in a 60s circuit breaker. Also defines `NullFinancialAspectClient` (lines `35-46`). |
| **Config & DI**                    | `modules/backend/src/piggies_vetpharma_track/infrastructure/config/settings.py:142-148`, `presentation/api/deps.py:2168-2188` | Configures `finsentqwen_base_url`, `finsentqwen_api_key`, `finsentqwen_score_head_path`, `finsentqwen_timeout_seconds` (`1.0–90.0s`).                                                                                                                                                                                                    |
| **Orchestration**                  | `modules/backend/src/piggies_vetpharma_track/application/use_cases/insights_deep_financial_analysis.py:61-75`                 | Runs Phase 3 on-demand (`POST /v1/insights/ai-analysis` + `Idempotency-Key`), 50s wall budget (`_WALL_BUDGET_SECONDS = 50.0`), caps deep site passes (`_MAX_DEEP_SITES = 3`, `_SITE_DISTRESS_THRESHOLD = Decimal("0.60")`), caches in Redis keyed by tenant/scope/window/latest tx.                                                      |
| **Domain Heuristics & Guardrails** | `modules/backend/src/piggies_vetpharma_track/domain/insights/ensemble_consensus.py:1-160`                                     | Pure-domain passage compilation (`_MAX_FINQWEN_CHARS = 2600`, `_MAX_KEV_CHARS = 20000`), entity aliasing (`anonymize_scope_refs`), SHA-256 envelope hashing (`envelope_sha256`), ensemble consensus grading (`confirmed_critical`, `confirmed_warning`, `divergent_watch`, `healthy`), and `verify_analysis_against_facts`.              |
| **Deployment Doc**                 | `docs/migration/compose-pve-migration.md:67-79`                                                                               | Hardened prod container profile: `user: "10001"`, `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges`, `tmpfs` only on `/tmp`.                                                                                                                                                                                                     |

**Key takeaway:** Piggies **already** enforces the hardest architectural invariants:

- No automatic AI calls on page load (`docs/kev-typesafe-ai-integration-research.md:14`).
- Deterministic SQL/Decimal heuristics run _before_ inference and are hashed into `envelope_sha256`.
- Entity names/IDs are anonymized into aliases before leaving the domain boundary.
- A clean `Protocol` (`FinancialAspectModelPort`) already isolates the backbone model from the use case.

---

> **Update (`papita-project-framework#15`):** `papita-project-framework` (`v0.3.1`) already provides `papita.ai` (DNS-pinned SSRF guard, retry policy, REST adapters), `papita.crypto.keyring`, and `@papita/browser-cli-bridge` (harder than `save-ma-money`'s ad-hoc bridge). Track shared upgrades in [`Elmorralito/papita-project-framework#15`](https://github.com/Elmorralito/papita-project-framework/issues/15), Piggies work in [`#318`](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/318) (blocked by `#316` and `papita-terraform-proxmox-lab#152`), and `save-ma-money` hardening in [`#310`](https://github.com/Elmorralito/save-ma-money/issues/310).

## 3. Reference Architecture Review (`save-ma-money` & `papita-project-framework`)

Inspected under `/home/nkwn/Projects/papita-projects/save-ma-money`:

### 3.1 Reusable Patterns

| Component                                | Reference File & Lines                                                                                                                                         | Reuse Strategy in Piggies                                                                                                                                                                                                                                                                                                       |
| ---------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **SSRF & URL Guardrails**                | `modules/backend/src/backend/domains/ai_agent/guardrails.py:67-115`                                                                                            | Reuse `validate_endpoint_url(url, allow_private_lan=...)` verbatim. Blocks metadata hosts (`169.254.169.254`, `metadata.google.internal`), link-local/multicast/unspecified IPs, embedded URL credentials, and private/LAN hosts for public cloud APIs.                                                                         |
| **Bounded Retry & Error Classification** | `modules/backend/src/backend/domains/ai_agent/resilience.py:32-135`                                                                                            | Reuse `RetryPolicy`, `CHAT_RETRY_POLICY`, `CLI_RETRY_POLICY`, `is_retryable_http_error` (`408/429/5xx`), `Retry-After` parsing, and `execute_with_retry`. Never retries `400/401/403/404/422` or missing CLI binary.                                                                                                            |
| **Transport Gateway & Model Discovery**  | `modules/backend/src/backend/domains/ai_agent/transport.py:86-771`                                                                                             | Reuse `classify_transport`, `AITransportGateway` split (`sidecar` / `lan_local` / `api_key`), and OpenAI/Ollama/Cloud model discovery helpers.                                                                                                                                                                                  |
| **CLI Subprocess Hardening**             | `modules/backend/src/backend/domains/ai_agent/adapters.py:35-62,135-179`                                                                                       | Reuse `shell=False`, 64 KiB output cap (`_MAX_OUTPUT_BYTES`), `_SCRUBBED_ENV_PREFIXES` (`DATABASE_`, `DB_`, `JWT_`, `GOOGLE_OAUTH_`, `GMAIL_`, `REDIS_`, `AI_AGENT_SHARED_SECRET`, `AWS_`), and `_CLI_SPECS` allowlist pattern.                                                                                                 |
| **Browser-to-Local CLI Bridge**          | `modules/browser-cli-bridge/README.md:1-30`, `extension/background.js:1-120`, `native-host/papita_cli_host.py:1-180`, `modules/web/src/api/cliBridge.ts:1-120` | Reuse architecture as-is for optional user-local CLI execution: `window.postMessage` (`papita-cli-bridge:v1`) -> extension out-of-DOM consent popup (`consent.html`) -> Chrome/Firefox Native Messaging (`com.papita.cli_bridge`) -> stdlib `papita_cli_host.py`. Keeps user CLI credentials completely off the Piggies server. |
| **Sidecar Service Contract**             | `modules/backend/src/backend/domains/ai_agent/app.py:1-80`                                                                                                     | Reference pattern for optional isolated FastAPI sidecar authenticated via HMAC `X-Papita-AI-Secret`, zero direct DB access.                                                                                                                                                                                                     |
| **Owner-Scoped Config Schema**           | `modules/backend/src/papita_txnsapi/routers/v1/ai.py:1-120`, `schemas/ai.py:1-120`                                                                             | Reuse `AIConfigResponse` pattern: never return plaintext API keys (`has_api_key`, `api_key_hint`), Fernet-encrypt keys at rest, explicit per-transport permission booleans (`cli_permission_granted`, `lan_permission_granted`, `api_permission_granted`).                                                                      |

### 3.2 Gaps & Adaptations Required for Piggies

1. **Auth & Tenancy Model:** `save-ma-money` enforces a fail-closed single-owner lock (`AI_AGENT_ALLOWED_OWNER_ID` in `routers/v1/ai.py:72-86`). Piggies is **multi-tenant** with httpOnly BFF session cookies (`vp_session`) and RBAC (`insights.view`, `insights.cost.view`). Per confirmed decision #1, AI provider config and encrypted keys must be **tenant-admin-managed** (scoped by `tenant_id`, never single-owner env vars).
2. **Free-form Chat vs. Typed Report Contract:** `save-ma-money` returns free-form prose (`reply: str`). Piggies requires **strictly validated structured JSON** matching `AspectScore` / versioned analysis report schema.
3. **Sync vs. Async Client Alignment:** Piggies' `FinancialAspectModelPort` and `HttpFinSentQwenLlamaClient` are synchronous (`urllib.request` + `ThreadPoolExecutor`), while `save-ma-money`'s gateway is `async` (`httpx`). Decide whether to keep a sync adapter wrapper or migrate the port/use case to `async`.
4. **Prompt & CLI Output Flags:** `save-ma-money`'s `_CLI_SPECS` uses `--output-format text` (`adapters.py:47-55`) and does **not** yet pass `--json-schema`, `--bare`, or structured output flags. Also, `save-ma-money` includes `agy`, `codex`, `claude`, `cursor` — it does **not** yet have a standalone `gemini` CLI spec.
5. **Reproducibility & Provenance:** `save-ma-money` does not persist `prompt_version`, `schema_version`, `model_id`, `temperature`, or `envelope_sha256` alongside responses. Piggies needs full provenance persisted/cached with every report.
6. **Domain Safety Guardrails:** Piggies must explicitly preserve its invariants: never auto-pick VFDs, never auto-approve replenishment, and gate monetary fields on `insights.cost.view`.

---

## 4. Connection Method Matrix (Claude, Cursor, Gemini)

| Dimension                 | Local CLI — Browser Bridge (`papita-cli-bridge`)                                                                                                                                                                                                                                                                                                              | Local CLI — Backend Sidecar                                                                                                                | Direct API Key (REST / OpenAI-compat)                                                                                                           | Official Provider SDK (`anthropic` / `google-genai`)                                                      |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| **Claude**                | `claude -p --output-format json --json-schema '<schema>' --bare --tools "" --model <id>` (verified via web docs). Runs on user's machine; zero server credential storage.                                                                                                                                                                                     | Same CLI inside optional `ai-agent` sidecar container. Requires mounting user auth/token inside container; poor fit for multi-tenant prod. | `POST https://api.anthropic.com/v1/messages` with `x-api-key`, pinned `model`, `temperature=0`, tool-use / structured output schema.            | `anthropic` Python SDK (`messages.create` / structured outputs), typed errors, native retries & timeouts. |
| **Gemini**                | `gemini -p ... --output-format json --non-interactive` (verified via web docs; no native `--json-schema` flag confirmed — must validate stdout JSON strictly via Pydantic).                                                                                                                                                                                   | Same binary inside sidecar; requires API key or Google auth persisted in container.                                                        | Google Generative Language REST API (or OpenAI-compat endpoint) with pinned model ID, `responseMimeType: "application/json"`, `responseSchema`. | `google-genai` Python SDK with `response_schema` (Pydantic/JSON Schema) and `temperature=0`.              |
| **Cursor**                | `cursor agent --print --output-format json --model <id>` (headless flags verified in docs; **note:** `--force` / `--trust` auto-approve tool writes/commands — **do NOT pass `--force` for read-only analysis!** Exact flag to fully disable tools in Cursor CLI is **unverified** and must be checked against the installed binary version before enabling). | Same caveat: Cursor CLI is designed as a coding agent; auth depends on Cursor account/token. Weak fit for server-side structured analysis. | **Not applicable** as a standalone public analysis API (Cursor wraps third-party models behind its subscription).                               | **No official headless analysis SDK** verified for replacing a backend inference model.                   |
| **Auth & Secret Storage** | Uses user's existing local CLI login. Zero secrets sent to or stored on Piggies server. Never uses `localStorage`.                                                                                                                                                                                                                                            | Auth tokens/keys must live in sidecar env/volume (higher blast radius in multi-tenant setup).                                              | Fernet-encrypted API key in Postgres (`has_api_key` + `api_key_hint` only in API responses). Decrypted only in memory during request execution. | Same as Direct API Key: Fernet-encrypted per-tenant/user secret in DB, never in `localStorage` or logs.   |
| **Model Pinning**         | Must pass explicit `--model <exact-id>` (disallow `"auto"` in reproducible reports).                                                                                                                                                                                                                                                                          | Same; reject `"auto"` aliases when generating auditable reports.                                                                           | Exact immutable snapshot ID (e.g., dated Claude model ID or pinned Gemini model ID).                                                            | Same exact model ID pinning.                                                                              |
| **Structured Output**     | **Claude:** native `--json-schema`. **Gemini/Cursor:** prompt-guided JSON + strict server-side Pydantic validation.                                                                                                                                                                                                                                           | Same as Browser Bridge.                                                                                                                    | Native JSON Schema / tool-use constrained decoding (highest reliability).                                                                       | Native Pydantic/JSON Schema integration (lowest boilerplate & fewest parse failures).                     |
| **Security & Sandboxing** | Out-of-DOM consent popup, `shell=False`, scrubbed env, bounded stdout (64 KiB). Prompt injection risk remains if CLI tools aren't fully disabled.                                                                                                                                                                                                             | Needs dedicated isolated container (`read_only`, `cap_drop: [ALL]`, no DB network access).                                                 | Strongest boundary: zero subprocesses, zero filesystem/shell tools, SSRF-validated HTTPS URL, anonymized payload only.                          | Same strong boundary as Direct API Key; zero subprocess surface.                                          |
| **Proxmox / Compose Fit** | **Zero server compute/RAM impact.** Runs on user's workstation. Requires one-time extension + native host install.                                                                                                                                                                                                                                            | Extra container + auth volume lifecycle. Poor fit for `read_only: true` unless carefully configured with `tmpfs`.                          | **Best fit.** Runs inside existing `api` service (`user: "10001"`, `read_only: true`, `cap_drop: [ALL]`, no extra containers).                  | **Best fit.** Same minimal footprint; adds lightweight Python SDK deps to Poetry lockfile.                |

> [!NOTE]
> **Cursor CLI policy (confirmed):** `--force` is **strictly prohibited** in `Piggies-VetPharma-Track` (both in docs and in the native host binary allowlist / arg builder). Cursor CLI must only be invoked in read-only print mode without auto-approving tool writes/commands. If a Cursor CLI invocation requires interactive approval or fails without `--force`, fail closed and degrade cleanly to `Null` / fallback.

---

## 5. Standardized & Reproducible Report Architecture

### 5.1 Heuristic Isolation (Zero LLM Math)

Keep the existing Piggies pipeline order unchanged:

1. **Deterministic SQL & Decimal Read Layer** computes all KPIs, stock cover, PPV, waste, expiry, and compliance flags (`insights.cost.view` enforced before building any payload).
2. **Domain Verbalizer & Anonymizer** (`ensemble_consensus.py` + `triage_verbalizer.py`) converts metrics into bounded passages with anonymized aliases (`ScopeRefAliasTable`) and computes `envelope_sha256`.
3. **Pluggable Analysis Backbone** (`AnalysisBackbonePort`, evolving `FinancialAspectModelPort`) receives:
   - Immutable `system_prompt` (versioned, e.g., `analysis-prompt-v1.0.0`), stating read-only role and treating `<analysis_input_data>` strictly as untrusted data.
   - Read-only structured facts + bounded prose inside explicit XML delimiters (`<analysis_input_data>...</analysis_input_data>`).
   - Output JSON Schema (`report-schema-v1.0.0`).
4. **Deterministic Post-Processing & Fact Guardrail**:
   - Reject any output failing strict JSON Schema / Pydantic validation.
   - Re-hydrate anonymized site/item aliases back to authorized UUIDs only via `ScopeRefAliasTable`.
   - Run `verify_analysis_against_facts(...)` so invented numbers, unauthorized IDs, or VFD/replenishment auto-actions are stripped or rejected.

### 5.2 Versioned Output Contract (Proposal: `report-schema-v1`)

```json
{
  "schema_version": "report-schema-v1",
  "aspects": [
    {
      "aspect": "financial performance",
      "label": "negative",
      "score_positive": "0.10",
      "score_negative": "0.78",
      "score_no_signal": "0.12",
      "confidence": "0.78",
      "rationale": "Concise grounded rationale citing only supplied metrics.",
      "cited_metric_keys": ["ppv_pct", "excess_cover_days"]
    }
  ],
  "overall_summary": "Bounded executive summary (<= 600 chars).",
  "risk_flags": ["ppv_breach", "waste_spike"]
}
```

Validation invariants (enforced server-side before caching or returning):

- `extra="forbid"` on all Pydantic models.
- All 5 canonical `ASPECTS` present exactly once (no missing/duplicate aspects).
- `label` ∈ `{"positive", "negative", "no signal"}`.
- Probabilities/scores are finite `Decimal`s in `[0, 1]` summing to `1.0 ± 0.02` (normalize or reject outside tolerance).
- `cited_metric_keys` must be a subset of the keys actually supplied in the input envelope.
- For **Browser CLI Bridge** results: the frontend fetches an anonymized envelope from `POST /v1/insights/ai-analysis/prepare` and submits the raw agent JSON back to `POST /v1/insights/ai-analysis/validate` so the **backend** performs Pydantic validation, `verify_analysis_against_facts`, alias re-hydration, and provenance logging. Never trust raw client-side LLM output directly in the UI.

### 5.3 Reproducibility & Provenance Metadata

Store and return a `ReportProvenance` object with every cached/persisted analysis:

| Field                  | Purpose                                                                                          |
| ---------------------- | ------------------------------------------------------------------------------------------------ |
| `provider`             | e.g., `anthropic`, `google_gemini`, `cli:claude`, `cli:gemini`, `finsentqwen_llama`              |
| `transport`            | `api_key_rest` \| `sdk` \| `browser_cli` \| `lan_local`                                          |
| `model_id`             | Exact immutable model ID (reject `"auto"` / unpinned aliases when reproducibility is required)   |
| `source_kind`          | `calibrated_classifier` \| `generative_agent`                                                    |
| `prompt_version`       | Semver/hash of system prompt template                                                            |
| `schema_version`       | e.g., `report-schema-v1`                                                                         |
| `parameters`           | `{ "temperature": 0, "seed": ..., "max_tokens": ... }`                                           |
| `envelope_sha256`      | Hash of deterministic input snapshot (already computed in `ensemble_consensus.py`)               |
| `heuristic_version`    | Version of verbalizer/threshold rules                                                            |
| `latency_ms` / `usage` | Timing and token counts (when provided by API/SDK/CLI)                                           |
| `validation_attempts`  | `1` (clean) or `2` (after 1 schema-repair retry)                                                 |
| `fallback_used`        | `false` or degraded reason (e.g., `schema_validation_failed`, `timeout`, `provider_unavailable`) |

**Cache key update:** Extend the Redis cache key in `insights_ai_support.py` to include `(provider, model_id, prompt_version, schema_version)` alongside `(tenant_id, scope_sha256, cost_visible, compliance_enabled, window_sha256, latest_tx_id)` so switching agents never returns a stale report from a different model.

### 5.4 Retry, Repair & Fallback Policy

1. **Transport failures** (`408`, `429`, `5xx`, transient CLI timeout): retry using `papita.ai.retry` (`RetryPolicy`), staying within Piggies' 50s `_WALL_BUDGET_SECONDS`.
2. **Schema validation failure:** allow at most **1 repair retry** feeding back only the concise Pydantic error paths (not raw chain-of-thought). Never loop.
3. **Hard failure / budget exhausted:** degrade cleanly to `None` -> existing 4-tier fallback matrix (`Kev-0.8B` / deterministic heuristics only) with `degraded: true` and `degraded_reason` set.

---

## 6. Security & Deployment Considerations

- **No `localStorage` secrets or JWTs:** Auth stays strictly in httpOnly `vp_session` BFF cookie. API keys are sent over HTTPS once, encrypted at rest (Fernet using a server-managed key rotated via env/secret manager), and never returned in plaintext (`has_api_key`, `api_key_hint`).
- **Domain guardrails preserved:** No agent can invoke write tools, mutate the `input_transaction` ledger, auto-pick VFDs, or auto-approve replenishment.
- **Cost visibility / RBAC:** Build input envelopes **after** `InsightsAccessResolver` and `insights.cost.view` filtering — never rely on the LLM prompt to redact money figures.
- **Prompt injection defense:** Wrap all serialized facts/text in `<analysis_input_data>` XML delimiters, escape closing tags, disable all CLI tools (`--tools ""` for Claude, `--bare`), and validate output strictly against allowlisted enums and `ScopeRefAliasTable`.
- **SSRF defense:** Use `papita.ai.guard` / `papita.ai.pinning` (`validate_outbound_url` + DNS-pinned transport) on any user-supplied `base_url` (`allow_private_lan=False` for cloud providers).
- **Proxmox/Compose hardening:** Server-side `api_key_rest` / `sdk` transports require **no** extra container and respect `user: "10001"`, `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges`, and `/tmp` `tmpfs`. Only outbound HTTPS (`443`) to allowlisted provider domains is required (if egress is restricted by `edge-gw`/firewall, document those domains explicitly).

---

## 7. Parity Testing & Evaluation Strategy

Before switching the default away from `FinSentQwen-14B`:

1. **Golden Fixture Corpus:** Snapshot 20–50 anonymized `PiggiesFinanceInputEnvelope` fixtures spanning healthy sites, stockout-imminent, PPV breach, waste spike, expiry write-off, and low-signal/insufficient-data cases — plus `FinSentQwen-14B` reference outputs.
2. **Automated Evaluation Metrics (run offline in CI/manual benchmark, never blocking normal PRs):**
   - **Schema validity rate:** target `>= 99%` on first attempt, `100%` after 1 repair retry.
   - **Aspect label agreement:** macro-F1 and Cohen's κ against `FinSentQwen-14B` labels across all 5 aspects.
   - **Determinism / repeatability:** run each fixture 3× at `temperature=0` with pinned `model_id`; measure label flip rate (target `< 5%`).
   - **Fact-grounding pass rate:** `0%` invented `cited_metric_keys`, `0%` unauthorized entity references in `verify_analysis_against_facts`.
   - **Latency & cost budget:** confirm p95 fits comfortably inside `_WALL_BUDGET_SECONDS = 50.0` (including up to 3 distressed sites).
   - **Adversarial prompt-injection fixtures:** embed instruction-override text inside item/site notes and confirm zero schema escape or label hijacking.
3. **Shadow Mode Rollout:** Run the chosen generative agent alongside `FinSentQwen-14B` on opt-in test runs, logging agreement/divergence before retiring `:8080`.

---

## 8. Phased Migration Plan & Confirmed Decisions

### Phased Plan

1. **Phase 0 — Issue Context (Complete):** Reviewed `#152` and `#316`. Confirmed `FinSentQwen-14B` must be removed (not kept on `barely-ai-agent`) so `Kev-0.8B` can claim the GTX 1050 CUDA device, and `payload_jsonb.diagnostics` + `GET /v1/health` hardening are required.
2. **Phase 1 — Port Extension, Dual Thresholds, Diagnostics & Guardrail Reuse:**
   - Extend `FinancialAspectModelPort` (or add a sibling `ReportAnalysisBackbonePort`) to return `AspectScore` + optional `rationale`, `cited_metric_keys`, and `ReportProvenance` (`source_kind`).
   - Add **separate consensus threshold profiles** in `ensemble_consensus.py` for `calibrated_classifier` (legacy/reference) vs. `generative_agent` (Claude, Gemini, Cursor) to preserve quality levels.
   - Populate `payload_jsonb.diagnostics` in `insights_ai_assessment_snapshot` with per-call `latency_ms`, HTTP status, circuit-breaker state, and failure reason (covering both `Kev-0.8B` and the new agent backbone, per `#316`).
   - Port `papita.ai.{guard,pinning,retry}` and `papita.crypto.keyring` by bumping `papita-platform` from `v0.2.0` (`papita-project-framework#15`) instead of duplicating from `save-ma-money`.
   - Update AI cache key to include `(provider, transport, model_id, prompt_version, schema_version)`.
3. **Phase 2 — All Enabled Server-Side Options (REST API Key, Official SDKs & LAN Fallback):**
   - Add **tenant-admin-managed** encrypted provider config (Fernet at rest, no plaintext key responses, no `localStorage`).
   - Enable REST API-key adapters, official SDK adapters (`anthropic`, `google-genai`), and `lan_local` OpenAI-compatible fallback via `papita.ai.adapters` (`papita-project-framework#15`) with pinned model IDs, `temperature=0`, 1-shot schema repair, and `Null` fallback.
4. **Phase 3 — Browser-Native Local CLI Bridge (v1 Scope):**
   - Consume `@papita/browser-cli-bridge` from `papita-project-framework#15` (`claude` with `--json-schema --bare --tools ""`, `gemini` with `--output-format json`, and `cursor` in `--mode=ask --sandbox enabled`, **strictly without `--force`**).
   - Add two-step backend endpoints (`POST /v1/insights/ai-analysis/prepare` + `POST /v1/insights/ai-analysis/validate`) so browser-returned JSON passes identical Pydantic + `verify_analysis_against_facts` guardrails.
5. **Phase 4 — Golden-Fixture Parity Evaluation, `Kev-0.8B` CUDA Benchmark & Shadow Mode:**
   - Benchmark all enabled providers/transports against saved `FinSentQwen-14B` golden fixtures and calibrate the separate `generative_agent` consensus thresholds.
   - Re-benchmark `Kev-0.8B` on `pve-005` GTX 1050 CUDA, tune `KEV_TIMEOUT_SECONDS`, and verify `GET /v1/health` readiness monitoring (`#316`).
6. **Phase 5 — Remove `FinSentQwen-14B` Integration (`#152` / `#316`):** Delete `infrastructure/ai/finsentqwen_llama_client.py`, `FINSENTQWEN_*` env vars/settings, `configmap/piggies-finsentqwen-score-head`, and `degraded_reason: "finsentqwen_unavailable"`; run `Kev-0.8B` + deterministic KPI rules + optional user-configured agent backbone.

### Confirmed Decisions

1. **Config ownership:** **Tenant-admin-managed** encrypted API keys and provider settings (scoped by `tenant_id`).
2. **Backend transport options:** **Enable all options** — Direct REST API key, official provider SDKs (`anthropic`, `google-genai`), and LAN/local fallback.
3. **Consensus weighting for generative models:** **Separate thresholds** for `generative_agent` vs. `calibrated_classifier` to maintain quality levels (tuned via Phase 4 golden-fixture evaluation).
4. **Local CLI integration:** **Browser-native CLI bridge** is in scope (consuming `@papita/browser-cli-bridge` from `papita-project-framework#15`).
5. **Cursor CLI safety:** **DO NOT use `--force`** — enforce fail-closed read-only invocation.
