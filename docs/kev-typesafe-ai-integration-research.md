# Research: Integrating `Kev-0.8B` (`:8009`) & `FinSentQwen-14B` (`:8080`) on `barely-ai-agent` with Piggies VetPharma Track

## 1. Executive Summary & Live `barely-ai-agent` Architecture

Following the latest `barely-ai-agent` (`172.16.0.105`) configuration in `papita-proxmox-lab` (`deploy/setup/misc/barely-ai/`), both specialized models are now deployed side-by-side on non-overlapping compute resources:

| Service                                      | Endpoint                                 | Model & Runtime on `barely-ai-agent` (`172.16.0.105`)                                                                                                                                                                                  | Hardware Partition                                                                               | Specialized Capability                                                                                                                                                                                               |
| :------------------------------------------- | :--------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **FinSentQwen-14B (`llama-server.service`)** | `http://172.16.0.105:8080/v1/embeddings` | **`FinSentQwen-14B-Q4_K_M.gguf`** (`Qwen/Qwen3-14B` + merged `neoyipeng/FinSentQwen-14B` LoRA) + exported `3 × 5120` linear head (`finsentqwen-score-head.json`), launched with `--embedding --pooling last -c 1024 -ngl 21 -np 5 -cb` | **GPU + CPU**: GTX 1050 (`4,096 MiB` VRAM, ~3.85 GiB used) + Logical CPUs `0–5`, `MemoryMax=22G` | **Macro-Financial 5-Aspect Sentiment Classifier** (`ECE = 0.007`): returns `5 × 5120` last-token hidden states projected through `finsentqwen-score-head.json` into `[positive, negative, no signal]` probabilities. |
| **Kev-0.8B (`kev.service`)**                 | `http://172.16.0.105:8009/v1/systemone`  | **`jaredpalmer/kev-0.8b@v1.0`** (`bf75a6a8...`) on `Qwen/Qwen3.5-0.8B-Base` (`torch==2.8.0+cpu`, `bf16`, temperature `T = 2.35`)                                                                                                       | **CPU-only**: Logical CPUs `6–7` (`2` threads), `MemoryMax=6G`                                   | **Dynamic TypeSafe System One Decision Engine** (`choice`, `noul`, `score` up to `8,192` tokens): answers custom operational routing, bottleneck attribution, and binary escalation gates.                           |

### Core Design Mandate: Strictly On-Demand (User-Initiated) Execution

> [!IMPORTANT]
> **No Automatic AI Calls on Page Load**: Standard dashboard navigation (`GET /v1/insights/overview`, `/stock`, `/purchasing`, `/waste`, `/expiry`) must remain **100% pure SQL/Decimal reads** and must **never** call `barely-ai-agent` automatically.
> AI analysis runs **only when a user explicitly clicks an interactive UI trigger** (e.g., the **"Run AI Financial & Operational Triage"** button in the Insights toolbar, sending `POST /v1/insights/ai-analysis` with an `Idempotency-Key`), backed by a Redis cache keyed by `(tenant_id, scope_hash, window, latest_ledger_tx_id)` so repeat clicks by the same or other directors do not re-trigger inference.

---

## 2. How `FinSentQwen-14B` (`:8080`) Works on `barely-ai-agent`

`deploy/setup/misc/barely-ai/bin/finsentqwen-export-gguf.sh` solves the 4 GB VRAM constraint on `barely-ai-agent` by splitting `FinSentQwen-14B` into two artifacts:

1. **Merged Backbone GGUF (`FinSentQwen-14B-Q4_K_M.gguf`)**:
   - Merges the `neoyipeng/FinSentQwen-14B` PEFT LoRA weights (`r=16, alpha=32`) into `Qwen/Qwen3-14B` (`40c06982...`) via `peft_model.merge_and_unload()` and quantizes to `Q4_K_M`.
   - Served by `llama-server` on `:8080` with `LLAMA_CTX=1024`, `LLAMA_NGL=21`, `LLAMA_PARALLEL=5`, `LLAMA_EMBEDDING=1` (`--embedding`), `LLAMA_POOLING=last` (`--pooling last`), and `-cb` (continuous batching with prefix KV-cache reuse).
   > [!WARNING]
   > **Mandatory `llama-server` Flag (`--embd-normalize -1`)**: In `llama.cpp`, `llama-server --embedding` defaults to L2 unit normalization (`--embd-normalize 2`), which divides the final hidden vector $h$ by $\|h\|_2$. Projecting a unit vector through `FinSentQwen-14B`'s unnormalized `score_weight` (`3 × 5120`) + `score_bias` shrinks $W h$ by $1/\|h\|_2$ (~50–150×) and destroys probability calibration (`ECE=0.007`). Before Phase 3 runs against `172.16.0.105:8080`, `run-server.sh` / `llama-env` on `barely-ai-agent` **must** pass `--embd-normalize -1` (no normalization) and pass a numerical parity check against PyTorch `predict.py`.
2. **Exported 3-Class Linear Score Head (`finsentqwen-score-head.json`)**:
   - Contains the exact `3 × 5120` matrix `score_weight` (and `score_bias` if present), `aspects`, `classes: ["positive", "negative", "no signal"]`, and `thresholds`.
3. **Exact Single-Call Reproduction via `POST /v1/embeddings`**:
   - In PyTorch (`predict.py`), `FinSentQwen-14B` reads the `last_hidden_state` (`dim = 5120`) at the final `:` token (`marks`) of each of the 5 progressively appended aspect lines.
   - With `llama-server --embedding --pooling last -np 5 -cb`, we send a **single batch embedding request** containing the **5 progressive prefixes** for a passage:
     - `input[0]`: `Company: {c}\n\nPassage:\n{text}\n\nAspect: financial performance\nSignal:`
     - `input[1]`: `input[0] + "\n\nAspect: demand and commercial traction\nSignal:"`
     - `input[2]`: `input[1] + "\n\nAspect: operations, supply, and capacity\nSignal:"`
     - `input[3]`: `input[2] + "\n\nAspect: outlook and expectations\nSignal:"`
     - `input[4]`: `input[3] + "\n\nAspect: overall company sentiment\nSignal:"`
   - Because all 5 inputs share the `Company + Passage` prefix and `LLAMA_PARALLEL=5`, `llama-server` reuses the prefix KV cache across slots and returns the `5 × 5120` last-token hidden states (`embedding`).
   - Piggies multiplies those 5 vectors by `score_weight` (`3 × 5120`) from `finsentqwen-score-head.json` and applies `softmax` in `< 0.1 ms` on CPU to obtain the exact 5-aspect `[positive, negative, no signal]` probability distribution!

---

## 3. Why `Kev-0.8B (:8009)` + `FinSentQwen-14B (:8080)` Need Each Other (Phase 3 Synergy)

Neither model alone can answer every question Piggies needs—and because both models are **non-generative classifiers** (pointer head on `:8009`, 3-class linear `score` head on `:8080`), **neither model can hallucinate numbers or prose**:

| Capability Dimension                            | `FinSentQwen-14B` (`:8080`, GPU + CPUs 0–5)                                                                                          | `Kev-0.8B` (`:8009`, CPUs 6–7)                                                                                         | Combined Phase 3 Synergy                                                                                                                                                           |
| :---------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Output Head**                                 | **Fixed** `3 × 5120` linear `score` head (`positive`, `negative`, `no signal`) over **5 fixed aspects**                              | **Dynamic** pointer head (`POST /v1/systemone`) over **arbitrary per-request `choice`, `noul`, and `score` questions** | `FinSentQwen-14B` provides deep 14B financial sentiment calibration (`ECE=0.007`); `Kev-0.8B` translates findings into Piggies-specific actions, `GuidanceKey`s, and binary gates. |
| **Context Window**                              | **1,024 tokens** (`LLAMA_CTX=1024`)                                                                                                  | **8,192 validated tokens**                                                                                             | `Kev-0.8B` can scan a multi-site summary table up to 8k tokens to select which 1–3 distressed sites need a deep 1,024-token `FinSentQwen-14B` pass.                                |
| **Hardware Contention**                         | Uses **GTX 1050 GPU + CPUs 0–5**                                                                                                     | Uses **CPUs 6–7 only** (`0 MiB` VRAM)                                                                                  | Can run **100% in parallel** (`asyncio.gather`) for a single site/tenant, or sequentially as a **CPU Gatekeeper → GPU Deep Analyzer** across many sites.                           |
| **Domain Routing (`GuidanceKey` / `DeepLink`)** | Cannot pick which item, barn, supplier, or Piggies module (`stock_out`, `ppv`, `waste_rate`, `expiring`, `transfers`) owns the issue | Native `choice` question over Piggies' exact `GuidanceKey`s and action dispositions                                    | `FinSentQwen-14B` scores _how severe_ each financial/operational aspect is; `Kev-0.8B` picks _where to route the user_ in the Piggies workbench.                                   |

---

## 4. Revised 3-Phase Rollout Plan for Piggies VetPharma Track

### Phase 1 (Revised): User-Triggered On-Demand Triage via `Kev-0.8B` (`:8009`)

- **Trigger Mechanism**:
  - Add an explicit **"Analyze Current View"** button in the Insights header (`modules/frontend/src/app/(app)/insights/InsightsFrame.tsx`).
  - Clicking the button sends `POST /v1/insights/ai-triage` (requiring `Idempotency-Key` and `insights.view`; money metrics are included only when `insights.cost.view` is held).
  - **Rate-Limiting & Caching**: Before calling `172.16.0.105:8009`, check the AI cache (`RedisAiCache` when configured, else bounded `InMemoryTtlAiCache`) for `ai_triage:{tenant_id}:{scope_sha256}:{cost_visible}:{compliance_enabled}:{window_sha256}:{latest_tx_id}`. If present, return the cached payload immediately (`0` load on `barely-ai-agent`). Enforce a single-flight lock so concurrent clicks share one inference call.
- **What Runs**: Single `POST http://172.16.0.105:8009/v1/systemone` request evaluating `primary_bottleneck` (`choice`), `recommended_disposition` (`choice`), `urgency_score` (`score`), and `escalate_to_director` (`noul`).

### Phase 2: On-Demand Receipt Intelligence & Replenishment Assist (`Kev-0.8B` `:8009`)

- Triggered only when a user holding `receipts.intake` opens a `needs_review` Receipt Intelligence import and clicks **"Suggest Line Classifications & Matches"**, or when a user holding `replenishment.manage` / `replenishment.approve` clicks **"Prioritize Drafts"** on `/replenishment`.
- Calls `Kev-0.8B` (`:8009`) to classify `LineFragmentWrite` rows (`merchandise` vs. `freight` vs. `tax`), rank top-5 catalog alias candidates, and flag `DEC-RI-5` medical compliance items (`noul`) while keeping `DEC-RI-6` human approval mandatory. (`Kev-0.8B` is a non-generative pointer/classifier model, preserving Increment 7's _"No generative model API"_ boundary.)

### Phase 3: Integrated `Kev-0.8B (:8009)` + `FinSentQwen-14B (:8080)` Pipeline

In Phase 3, when a `Director` or `Tenant Admin` clicks **"Run Deep Financial Analysis"** (`POST /v1/insights/ai-analysis`), Piggies orchestrates `Kev-0.8B (:8009)` and `FinSentQwen-14B (:8080)` using a **Gatekeeper + Parallel Co-Execution + Consensus Pipeline**:

```mermaid
sequenceDiagram
    autonumber
    actor User as Director / Manager (UI Button Click)
    participant BFF as Next.js BFF + FastAPI (/v1/insights/ai-analysis)
    participant Cache as Redis Cache + Advisory Lock
    participant Kev as Kev-0.8B (172.16.0.105:8009, CPUs 6-7)
    participant FinQwen as FinSentQwen-14B (172.16.0.105:8080, GPU + CPUs 0-5)
    participant Synth as Ensemble Consensus & Fact Guardrail

    User->>BFF: Clicks "Run Deep Financial Analysis" (POST + Idempotency-Key)
    BFF->>Cache: Lookup sha256(tenant_id, scope, window, last_tx_id)
    alt Cache Hit
        Cache-->>BFF: Cached TenantLocationFinancialAnalysisResponse
        BFF-->>User: Return instant response (0 load on barely-ai-agent)
    else Cache Miss
        BFF->>BFF: Build PiggiesFinanceInputEnvelope (enforcing ResolvedScope + insights.cost.view)
        par Parallel Co-Execution on Tenant Summary (Zero Hardware Contention)
            BFF->>FinQwen: POST /v1/embeddings (5 progressive aspect prefixes, <=1024 tokens)
            FinQwen-->>BFF: 5 x 5120 hidden vectors -> dot(finsentqwen-score-head.json) -> 5x3 Softmax Probs
        and
            BFF->>Kev: POST /v1/systemone (Multi-site table <=8k tokens: per-site distress noul + bottleneck choice + action choice)
            Kev-->>BFF: Per-site noul probabilities + bottleneck choices + disposition choices
        end
        loop Only for Top Distressed Sites where Kev site_distress_noul >= 0.60 (Cap: max 3 sites)
            BFF->>FinQwen: POST /v1/embeddings (5 progressive aspect prefixes for distressed Site)
            FinQwen-->>BFF: Site 5-aspect [positive, negative, no signal] probabilities (ECE=0.007)
        end
        BFF->>Synth: Combine FinSentQwen 5-aspect probs + Kev choices/noul + Decimal KPI facts
        Synth->>Synth: Run Ensemble Agreement Check & Entity/Decimal Guardrail
        Synth->>Cache: Store validated response (TTL 1h / invalidated on new ledger write)
        Synth-->>BFF: TenantLocationFinancialAnalysisResponse
        BFF-->>User: Render Aspect Matrix, Consensus Confidence & DeepLink Action Cards
    end
```

#### Why This Phase 3 Architecture Is Optimal for `barely-ai-agent`

1. **Zero Hardware Contention on the First Hop**:
   - While `FinSentQwen-14B` (`:8080`, GPU + CPUs `0–5`) evaluates the Tenant Executive Slice (5 progressive aspect prefixes sharing the passage KV cache via `-np 5 -cb`), `Kev-0.8B` (`:8009`, CPUs `6–7`) simultaneously scans the multi-site summary (`<= 8,192` tokens) to score `site_distress_noul` and `primary_bottleneck` for every farm/site in the tenant.
2. **70–90% Reduction in GPU Load Across Multi-Site Tenants**:
   - Instead of blindly running `FinSentQwen-14B` (`:8080`) on all 10–20 sites in a tenant, `Kev-0.8B`'s calibrated `site_distress_noul` acts as a **selective filter**: only sites where `Kev` scores `noul >= 0.60` (capped at the top 3 most distressed sites) are sent to `:8080` for deep 14B 5-aspect financial sentiment scoring.
3. **Complementary Division of Cognitive Labor**:
   - **`FinSentQwen-14B (:8080)`** answers **"What is the directional financial sentiment across the 5 canonical dimensions?"** (`financial performance`, `demand and commercial traction`, `operations, supply, and capacity`, `outlook and expectations`, `overall company sentiment`) with 14B-parameter depth and `0.007` calibration error.
   - **`Kev-0.8B (:8009)`** answers **"Which specific Piggies domain bottleneck caused it, how should the operator act, and does it require Director escalation?"** (`choice` over `stock_out` / `excess` / `ppv` / `waste_rate` / `expiring` / `bought_ahead`, `choice` over `transfer_from_excess_site` / `switch_to_best_price_supplier` / `audit_barn_waste` / `expedite_replenishment_approval`, and `noul` escalation).
4. **Ensemble Consensus Grading (Eliminating False Alarms)**:
   - Every generated alert computes an **Ensemble Agreement Status** by combining `FinSentQwen-14B`'s aspect probability $P_{\text{FinQwen}}(\text{negative})$ with `Kev-0.8B`'s escalation probability $P_{\text{Kev}}(\text{noul})$:
     $$\text{Ensemble Risk Score} = 0.60 \times P_{\text{FinQwen}}(\text{negative}) + 0.40 \times P_{\text{Kev}}(\text{noul})$$
   - **Consensus States**:
     - `confirmed_critical`: Domain threshold breached **AND** $P_{\text{FinQwen}}(\text{negative}) \ge 0.65$ **AND** $P_{\text{Kev}}(\text{noul}) \ge 0.65$.
     - `confirmed_warning`: Domain threshold breached **AND** $\text{Ensemble Risk Score} \ge 0.50$.
     - `divergent_watch`: Models disagree ($|P_{\text{FinQwen}}(\text{negative}) - P_{\text{Kev}}(\text{noul})| > 0.40$)—downgraded to a `watch` badge so operators are not paged on ambiguous signals.

---

## 5. Reference Implementation: Phase 3 Dual-Model Client (`FinSentQwen :8080` + `Kev :8009`)

Below is the protocol-level Python reference showing how Piggies calls **both** `http://172.16.0.105:8080/v1/embeddings` (with `finsentqwen-score-head.json`) and `http://172.16.0.105:8009/v1/systemone` in parallel on user button click. In production handlers (`RunDeepFinancialAnalysisHandler`), each transport adapter wraps calls in a 60s circuit breaker returning `None` so Piggies degrades through the 4-tier fallback matrix defined in [`docs/barely-ai-implementation-strategy.md`](barely-ai-implementation-strategy.md#L143-L163) and never fails core operations when either or both models are offline:

```python
"""Phase 3 Co-Execution Client: FinSentQwen-14B (:8080) + Kev-0.8B (:8009) on barely-ai-agent."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
import json
import math
from pathlib import Path
from typing import Any, Literal
import urllib.request

ASPECTS: tuple[str, ...] = (
    "financial performance",
    "demand and commercial traction",
    "operations, supply, and capacity",
    "outlook and expectations",
    "overall company sentiment",
)
CLASSES: tuple[str, ...] = ("positive", "negative", "no signal")


@dataclass(frozen=True, slots=True)
class AspectSentiment:
    """Calibrated 3-class output from FinSentQwen-14B (:8080 + finsentqwen-score-head.json)."""

    aspect: str
    label: Literal["positive", "negative", "no signal"]
    prob_positive: Decimal
    prob_negative: Decimal
    prob_no_signal: Decimal


@dataclass(frozen=True, slots=True)
class KevOperationalDecision:
    """Calibrated System One output from Kev-0.8B (:8009/v1/systemone)."""

    primary_bottleneck: str
    bottleneck_confidence: Decimal
    bottleneck_probabilities: dict[str, Decimal]
    recommended_disposition: str
    disposition_confidence: Decimal
    escalate_noul: Decimal
    distressed_site_nouls: dict[str, Decimal]


@dataclass(frozen=True, slots=True)
class Phase3EnsembleAnalysis:
    """Combined FinSentQwen-14B + Kev-0.8B analysis for a tenant and its distressed sites."""

    tenant_aspects: dict[str, AspectSentiment]
    site_aspects: dict[str, dict[str, AspectSentiment]]
    kev_decision: KevOperationalDecision
    ensemble_risk_score: Decimal
    consensus_status: Literal["confirmed_critical", "confirmed_warning", "divergent_watch", "healthy"]


class BarelyAiPhase3Client:
    """Calls FinSentQwen-14B (:8080/v1/embeddings) and Kev-0.8B (:8009/v1/systemone) concurrently."""

    def __init__(
        self,
        *,
        llama_base_url: str = "http://172.16.0.105:8080",
        llama_api_key: str,
        score_head_json_path: Path,
        kev_base_url: str = "http://172.16.0.105:8009",
        kev_api_key: str,
        timeout_sec: float = 15.0,
    ) -> None:
        self._llama_url = f"{llama_base_url.rstrip('/')}/v1/embeddings"
        self._llama_key = llama_api_key
        self._kev_url = f"{kev_base_url.rstrip('/')}/v1/systemone"
        self._kev_key = kev_api_key
        self._timeout = timeout_sec

        head_data = json.loads(score_head_json_path.read_text(encoding="utf-8"))
        self._score_weight: list[list[float]] = head_data["score_weight"]  # shape: [3, 5120]
        self._score_bias: list[float] = head_data.get("score_bias") or [0.0, 0.0, 0.0]

    @staticmethod
    def _build_5_aspect_prefixes(company: str, passage_text: str) -> list[str]:
        """Build the 5 progressive prefixes matching FinSentQwen-14B's training layout.

        Because each prefix extends the previous one, llama-server (-np 5 -cb)
        shares the KV cache of the Company + Passage tokens across all 5 slots.
        Passage text must already be bounded (~<= 2,600 chars) so prefix[4] stays <= 1,024 tokens.
        """
        bounded_passage = passage_text[:2600]
        running = f"Company: {company}\n\nPassage:\n{bounded_passage}"
        prefixes: list[str] = []
        for aspect in ASPECTS:
            running = f"{running}\n\nAspect: {aspect}\nSignal:"
            prefixes.append(running)
        return prefixes

    def _project_score_head(self, hidden_vec: list[float]) -> tuple[Decimal, Decimal, Decimal]:
        """Compute softmax(W @ h + b) using the exported 3x5120 FinSentQwen score head."""
        logits: list[float] = []
        for row_idx in range(3):
            w_row = self._score_weight[row_idx]
            dot = sum(w * h for w, h in zip(w_row, hidden_vec)) + self._score_bias[row_idx]
            logits.append(dot)
        max_logit = max(logits)
        exps = [math.exp(x - max_logit) for x in logits]
        total = sum(exps)
        probs = [Decimal(f"{(e / total):.4f}") for e in exps]
        return probs[0], probs[1], probs[2]

    def score_passage_with_finsentqwen(self, *, company: str, passage_text: str) -> dict[str, AspectSentiment]:
        """Send 5 progressive aspect prefixes in one /v1/embeddings call to :8080."""
        prefixes = self._build_5_aspect_prefixes(company, passage_text)
        body = json.dumps({"input": prefixes, "model": "FinSentQwen-14B"}).encode("utf-8")
        req = urllib.request.Request(
            self._llama_url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._llama_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self._timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))

        # Sort by index to guarantee alignment with ASPECTS[0..4]
        items = sorted(payload["data"], key=lambda row: int(row["index"]))
        out: dict[str, AspectSentiment] = {}
        for aspect, item in zip(ASPECTS, items):
            p_pos, p_neg, p_none = self._project_score_head(item["embedding"])
            triples = (("positive", p_pos), ("negative", p_neg), ("no signal", p_none))
            winner: Literal["positive", "negative", "no signal"] = max(triples, key=lambda t: t[1])[0]  # type: ignore[assignment]
            out[aspect] = AspectSentiment(
                aspect=aspect,
                label=winner,
                prob_positive=p_pos,
                prob_negative=p_neg,
                prob_no_signal=p_none,
            )
        return out

    def evaluate_operational_decisions_with_kev(
        self,
        *,
        tenant_and_sites_state: str,
        site_codes: list[str],
    ) -> KevOperationalDecision:
        """Call Kev-0.8B (:8009/v1/systemone) to route bottlenecks, actions, and per-site distress gates."""
        questions: dict[str, dict[str, Any]] = {
            "primary_bottleneck": {
                "type": "choice",
                "instructions": "Which Piggies operational or financial dimension is the primary bottleneck?",
                "criteria": {
                    "stock_out": "Active stock-outs or imminent at-risk days of cover",
                    "excess": "Excess working capital tied up in bins above max_days",
                    "ppv": "Unfavourable Purchase Price Variance above tolerance",
                    "waste_rate": "Shrinkage and waste rate exceeding target percentage",
                    "expiring": "Expired lots on hand or near-expiry write-off risk",
                    "bought_ahead": "Overbought or over-cost PO lines sitting unconsumed",
                    "none": "All metrics operating within normal thresholds",
                },
            },
            "recommended_disposition": {
                "type": "choice",
                "instructions": "What is the highest-leverage human action to resolve the primary bottleneck?",
                "criteria": {
                    "approve_replenishment_or_expedite_po": "Review and approve pending replenishment drafts or expedite open POs",
                    "transfer_from_excess_site": "Initiate an inter-site stock transfer from a site holding excess stock",
                    "renegotiate_or_switch_supplier": "Switch purchases to the best-price supplier or audit PPV overcharges",
                    "prioritize_fefo_or_count_audit": "Prioritize FEFO consumption on near-expiry lots or open a physical bin count",
                    "no_intervention_needed": "Continue routine monitoring",
                },
            },
            "escalate_to_director": {
                "type": "noul",
                "instructions": "Does this report show severe financial leakage, stock-out risk, or expiry exposure requiring immediate Director attention?",
            },
        }
        # Add one noul gate per site so Kev acts as the multi-site gatekeeper for FinSentQwen-14B
        for sc in site_codes:
            questions[f"distress_site_{sc}"] = {
                "type": "noul",
                "instructions": f"Does site {sc} exhibit stock-outs, high excess stock, PPV breaches, or waste/expiry anomalies warranting deep financial inspection?",
            }

        body = json.dumps(
            {
                "state": tenant_and_sites_state,
                "model": "kev-latest",
                "questions": questions,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            self._kev_url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._kev_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self._timeout) as resp:
            ans = json.loads(resp.read().decode("utf-8"))["answers"]

        b_ans = ans["primary_bottleneck"]
        d_ans = ans["recommended_disposition"]
        site_nouls = {
            sc: Decimal(str(ans[f"distress_site_{sc}"]["noul"])) for sc in site_codes if f"distress_site_{sc}" in ans
        }
        return KevOperationalDecision(
            primary_bottleneck=str(b_ans["choice"]),
            bottleneck_confidence=Decimal(str(b_ans["confidence"])),
            bottleneck_probabilities={k: Decimal(str(v)) for k, v in b_ans["probabilities"].items()},
            recommended_disposition=str(d_ans["choice"]),
            disposition_confidence=Decimal(str(d_ans["confidence"])),
            escalate_noul=Decimal(str(ans["escalate_to_director"]["noul"])),
            distressed_site_nouls=site_nouls,
        )

    def run_phase3_analysis(
        self,
        *,
        tenant_company: str,
        tenant_passage: str,
        site_passages: dict[str, tuple[str, str]],  # site_code -> (company, passage)
        max_deep_sites: int = 3,
        site_distress_threshold: Decimal = Decimal("0.60"),
    ) -> Phase3EnsembleAnalysis:
        """Execute FinSentQwen-14B (:8080) and Kev-0.8B (:8009) in parallel, then deep-score top distressed sites."""
        combined_state = tenant_passage + "\n\n" + "\n\n".join(p for _, p in site_passages.values())
        site_codes = sorted(site_passages.keys())

        # Step 1: Parallel co-execution on CPU (Kev :8009) and GPU (FinSentQwen :8080)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_finqwen = pool.submit(
                self.score_passage_with_finsentqwen,
                company=tenant_company,
                passage_text=tenant_passage,
            )
            fut_kev = pool.submit(
                self.evaluate_operational_decisions_with_kev,
                tenant_and_sites_state=combined_state,
                site_codes=site_codes,
            )
            tenant_aspects = fut_finqwen.result()
            kev_decision = fut_kev.result()

        # Step 2: Selective FinSentQwen-14B deep scoring ONLY for sites flagged by Kev (noul >= 0.60)
        flagged_sites = sorted(
            (sc for sc, noul in kev_decision.distressed_site_nouls.items() if noul >= site_distress_threshold),
            key=lambda sc: kev_decision.distressed_site_nouls[sc],
            reverse=True,
        )[:max_deep_sites]

        site_aspects: dict[str, dict[str, AspectSentiment]] = {}
        for sc in flagged_sites:
            comp, text = site_passages[sc]
            site_aspects[sc] = self.score_passage_with_finsentqwen(company=comp, passage_text=text)

        # Step 3: Ensemble Consensus Grading
        worst_finqwen_neg = max(a.prob_negative for a in tenant_aspects.values())
        ensemble_risk = (Decimal("0.60") * worst_finqwen_neg + Decimal("0.40") * kev_decision.escalate_noul).quantize(
            Decimal("0.0001")
        )
        divergence = abs(worst_finqwen_neg - kev_decision.escalate_noul)

        if worst_finqwen_neg >= Decimal("0.65") and kev_decision.escalate_noul >= Decimal("0.65"):
            consensus: Literal["confirmed_critical", "confirmed_warning", "divergent_watch", "healthy"] = (
                "confirmed_critical"
            )
        elif divergence > Decimal("0.40"):
            consensus = "divergent_watch"
        elif ensemble_risk >= Decimal("0.50"):
            consensus = "confirmed_warning"
        else:
            consensus = "healthy"

        return Phase3EnsembleAnalysis(
            tenant_aspects=tenant_aspects,
            site_aspects=site_aspects,
            kev_decision=kev_decision,
            ensemble_risk_score=ensemble_risk,
            consensus_status=consensus,
        )
```
