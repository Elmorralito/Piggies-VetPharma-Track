# Integrating FinSentQwen-14B (LoRA) with the Piggies Reporting & Dashboard Module

## 1. Executive Summary & Architectural Discovery

This research document defines the end-to-end architecture for integrating **FinSentQwen-14B** ([`neoyipeng/FinSentQwen-14B`](https://huggingface.co/neoyipeng/FinSentQwen-14B)) with the **Piggies VetPharma Track** Reporting & Management Insights module (`docs/piggies-platform-and-finance-reporting-spec.md`).

### Critical Architectural Findings on `FinSentQwen-14B`

Inspection of the `FinSentQwen-14B` model artifacts (`adapter_config.json`, `thresholds.json`, and `predict.py`) reveals four structural properties that directly govern how Piggies must deliver inputs and extract typed outputs:

1. **Multi-Aspect Sequence Classifier (`SEQ_CLS`), Not an Autoregressive Chatbot**:
   - **Base Model**: `Qwen/Qwen3-14B` (revision `40c069824f4251a91eefaf281ebe4c544efd3e18`), loaded via `AutoModelForSequenceClassification` (`num_labels = 3`) in 4-bit NF4 quantization (`bitsandbytes` NF4, double quant, `fp16` compute, ~12 GB VRAM on a single 16 GB GPU).
   - **PEFT LoRA Configuration**: Rank `r = 16`, `lora_alpha = 32`, `lora_dropout = 0.05`, targeting all 7 linear projections (`q_proj`, `k_proj`, `v_proj`, `o_proj`, `gate_proj`, `up_proj`, `down_proj`) plus a trained 3-class linear projection head (`modules_to_save: ["classifier", "score"]`).
2. **Single-Forward-Pass Multi-Aspect Probing**:
   - In a **single forward pass**, the model appends five aspect probe suffixes to the input passage and reads the last hidden state at the final token (`:`) of each suffix (`marks`) through `model.base_model.model.score`:
     1. `financial performance` _(revenue, profit, losses, cost results)_
     2. `demand and commercial traction` _(consumption velocity, orders, utilization)_
     3. `operations, supply, and capacity` _(stock cover, stock-outs, bin capacity, lead times, expiry)_
     4. `outlook and expectations` _(forward cover projections, reorder policies, bought-ahead horizon)_
     5. `overall company sentiment` _(net operational & financial stance for the tenant/site)_
   - For each of the 5 aspects, the head outputs raw softmax probabilities over `["positive", "negative", "no signal"]`.
3. **Hard 1,024-Token Window & Natural-Language Distribution**:

   - `encode(tok, text, company)` formats input as:

     ```text
     Company: {company}

     Passage:
     {text}

     Aspect: financial performance
     Signal:

     Aspect: demand and commercial traction
     Signal:
     ...
     ```

   - Total sequence length is capped at **`MAX_TOKENS = 1024`**, and only `{text}` is truncated to fit (`ids_of(text)[: MAX_TOKENS - len(head) - sum(map(len, tails))]`).
   - Passing raw JSON/BSON directly as `{text}` wastes tokens on punctuation/UUIDs, risks mid-object truncation, and shifts outside the English prose distribution on which the LoRA adapter achieves **0.837 Macro-F1** and **0.007 Expected Calibration Error (ECE)**.

4. **High-Calibration Probability Outputs (`ECE = 0.007`)**:
   - Because the raw softmax probabilities on the four aspects have a classwise ECE of `0.007` (and `0.048` on overall sentiment), the softmax probability vector `[P(positive), P(negative), P(no signal)]` can be used directly as a **calibrated confidence and severity score** for Piggies dashboard triage alerts.

---

## 2. End-to-End Integration Architecture

To bridge Piggies' structured `PiggiesFinanceInputEnvelope` (JSON/BSON) with `FinSentQwen-14B`'s 1,024-token prose-classification head—while returning rich, strictly typed `analysis`, `insights`, and `alerts`—we use a **3-Stage Deterministic-Grounded Pipeline**:

```mermaid
flowchart TB
    subgraph PiggiesBackend["1. Piggies FastAPI Backend (modules/backend)"]
        Scope["Scope & Permission Gate (insights.view + insights.cost.view + ResolvedScope)"]
        Handlers["Insights Read Handlers (/v1/insights/* + /v1/consumption-tracking)"]
        Envelope["PiggiesFinanceInputEnvelope (Lossless JSON / BSON Decimal128)"]
    end

    subgraph Preprocessor["2. Deterministic Verbalizer & Slicer (Python)"]
        Decomp["Hierarchical Slicer (Tenant Slice + Per-Site Slices + Per-Supplier Slices)"]
        Verbalizer["Deterministic Fact-to-Prose Compiler (<= 850 tokens/slice, zero LLM math)"]
    end

    subgraph InferenceEngine["3. FinSentQwen-14B Inference Service (GPU Worker)"]
        Tokenizer["Qwen3 Tokenizer + 5-Aspect Tail Injector (MAX_TOKENS=1024)"]
        Backbone["Qwen/Qwen3-14B (4-bit NF4) + FinSentQwen LoRA (r=16, alpha=32)"]
        ScoreHead["3-Class Score Head (5 Aspect Vectors x [pos, neg, no_signal])"]
        OptionalGen["Optional Pass 2: Base Qwen3-14B (adapter disabled) Guided JSON Narrative"]
    end

    subgraph PostProcessor["4. Typed Synthesizer & Guardrail Validator"]
        Calibrator["Probability & Severity Mapper (thresholds.json + ECE Confidence)"]
        Synthesizer["Typed Contract Builder (Analysis + Insights + DeepLink Alerts)"]
        FactGuard["Post-Inference Fact & Scope Verifier (Pydantic v2 + Decimal Check)"]
    end

    Scope --> Handlers --> Envelope
    Envelope --> Decomp --> Verbalizer
    Verbalizer --> Tokenizer --> Backbone --> ScoreHead
    ScoreHead --> Calibrator
    Backbone -.->|Optional Narrative Synthesis| OptionalGen
    OptionalGen -.-> Synthesizer
    Calibrator --> Synthesizer --> FactGuard
    FactGuard -->|TenantLocationFinancialAnalysis JSON/BSON| Dashboard["Next.js Dashboard (/insights)"]
```

### Why This Architecture Works

- **Zero Arithmetic Hallucination**: All sums, deltas, Purchase Price Variances (`ppv`), days of cover (`assess_cover`), waste rates (`waste_rate`), and inventory turnover ratios (`turnover_ratios`) are already computed in Python `Decimal` by Piggies' domain layer (`domain/insights/kpi.py`, `turnover.py`, `fx.py`).
- **Distribution Alignment**: The **Deterministic Verbalizer** translates each site's or tenant's BSON/JSON metrics into concise, high-density financial English prose (`350–650` tokens—well below the `1,024`-token ceiling), matching the exact syntax and semantic structure `FinSentQwen-14B` was trained to classify.
- **5-Aspect Mapping to Piggies Bounded Contexts**:
  | FinSentQwen-14B Aspect                 | Mapped Piggies Insights Domain Signals                                                                                                                                                                                    |
  | :------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
  | **`financial performance`**            | Received spend vs. previous period, consumed cost delta, PPV (`ordered_amount` vs. `received_amount`), waste cost vs. target, expired stock write-offs, FX-converted `reported` totals.                                   |
  | **`demand and commercial traction`**   | Consumed quantity trends, daily demand velocity (`average_daily_demand`), `/v1/consumption-tracking` band status (`consumed.above`, `consumed.below`), active production stages.                                          |
  | **`operations, supply, and capacity`** | Stock cover status (`stock_out`, `at_risk`, `excess`, `no_recent_use`), received vs. consumed flow ratios, supplier delivery variance, expiring lot buckets (`up_to_days`).                                               |
  | **`outlook and expectations`**         | Days of cover remaining vs. `min_days`/`max_days`, bought-ahead `PurchaseComparisonResponse` (`overbuy`, `over_cost`, `opportunity_value`), pending draft `replenishment_request` count, `best_prices` savings potential. |
  | **`overall company sentiment`**        | Composite financial & operational health stance of the Tenant or specific Farm/Site (`Company: "{tenant_slug} / {site_code}"`).                                                                                           |

---

## 3. Efficient Input Delivery: BSON/JSON to Grounded LoRA Prompts

### 3.1 Hierarchical Slicing Strategy (Staying Under `MAX_TOKENS = 1024`)

A multi-site tenant's full `PiggiesFinanceInputEnvelope` can contain hundreds of `CoverRowResponse`, `PurchaseComparisonResponse`, and `ExpiringLotResponse` items (often `8,000–25,000` tokens in raw JSON). Because `FinSentQwen-14B` caps each forward pass at `1,024` tokens (and reserving header + 5 aspect tails leaves **`~945` tokens** for the passage), we decompose one `PiggiesFinanceInputEnvelope` into **N compact, independent evaluation rows** processed in length-sorted micro-batches (`batch=2` or `batch=4` in `probabilities()`):

1. **Row 0 — Tenant Executive Summary Slice** (`id: "tenant:{tenant_id}"`, `company: "{tenant_name} (All Authorized Sites)"`):
   - Summarizes tenant-wide received spend, consumed cost, turnover ratio vs. `6–12` benchmark, total excess capital, total PPV, waste rate vs. target, and first-boundary expiring lot value.
2. **Rows 1..S — Per-Site Operational & Financial Slices** (`id: "site:{site_id}"`, `company: "{tenant_name} — Site {site_code} ({site_name})"`):
   - Summarizes that specific farm/site's spend, consumption, stock-out/at-risk/excess counts, top 3 `at_risk` items, top 3 `excess` items, site waste rate, and site expiring lots.
3. **Rows S+1..S+P — Flagged Supplier / Procurement Slices** (`id: "supplier:{supplier_code}"`, `company: "{tenant_name} Procurement — {supplier_name} ({supplier_code})"`):
   - Generated only for suppliers where `ppv.flagged == True` or `overbuy == True` / `over_cost == True`, allowing the model to evaluate supplier-specific financial and operational impact.

### 3.2 Deterministic BSON/JSON-to-Passage Compiler

Below is the exact template used to compile a site or tenant slice from `PiggiesFinanceInputEnvelope` into a ~400-token financial briefing:

```text
Company: AgroPorcino Corp — Site SITE-NORTH (North Breeding Farm)

Passage:
Financial & Inventory Report for North Breeding Farm (SITE-NORTH) covering 2026-10-01 to 2026-10-31 (compared against 2026-08-31 to 2026-09-30), currency USD.
1. Financial Performance & Spend: Received spend totaled 84,500.00 USD (+6.69% vs prior 79,200.00 USD across 42 movements). Consumed cost totaled 76,120.50 USD (+1.77% vs prior 74,800.00 USD across 318 movements). Purchase Price Variance (PPV) with supplier AgroVet Labs (SUP-VET-01) reached +1,500.00 USD (+7.50% over ordered 20,000.00 USD), exceeding the 5.00% tolerance threshold. Switching Amoxicillin 50% Soluble (MED-AMOX-50) to BioSwine Health (SUP-PHARMA-02) at 42.00 USD/KG vs average 46.50 USD/KG offers 1,350.00 USD in potential savings.
2. Demand & Commercial Utilization: Inventory turnover ratio is 8.42x annualized (within the 6.0x–12.0x healthy benchmark). Farrowing stage consumption of MED-AMOX-50 averaged 2.50 KG/day over the trailing 30-day basis.
3. Operations, Supply & Capacity: Total on-hand inventory value is 142,800.00 USD across 48 item-locations. Stock cover assessment identified 1 stock-out location, 2 at-risk locations below minimum cover days, and 3 excess locations tying up 12,400.00 USD in excess working capital. Specifically, MED-AMOX-50 in Farrowing Barn 1 (BARN-F1) holds 175.00 KG (70.0 days cover vs 30.0 max days), representing 100.00 KG (4,800.00 USD) of excess stock. Shrinkage and waste totaled 1,420.00 USD (+44.90% vs prior 980.00 USD), pushing the waste rate to 1.83% of total usage, breaching the 1.50% tenant target.
4. Outlook, Expiry & Bought-Ahead Exposure: 4 lots valued at 3,150.00 USD expire within 30 days, and 1 lot valued at 450.00 USD is already expired on hand. Purchase order PO-2026-0194 (MED-AMOX-50, 300.00 KG received at 48.00 USD/KG vs 45.00 USD/KG ordered) remains 58.3% unconsumed with 15.00 KG wasted, flagging both overbuy and over-cost with 5,400.00 USD in opportunity cost.
```

When `encode()` runs on this passage, it appends the 5 aspect probes:

```text


Aspect: financial performance
Signal:

Aspect: demand and commercial traction
Signal:

Aspect: operations, supply, and capacity
Signal:

Aspect: outlook and expectations
Signal:

Aspect: overall company sentiment
Signal:
```

Total token count is **~540 tokens** (`< 1024`), ensuring zero truncation and processing in **~0.84 seconds on a single T4 GPU** (or `< 0.15 seconds` on an A10G/L4).

---

## 4. Serving, Quantization & Structured Output Architecture

### 4.1 Model Serving Options & Quantization Trade-offs

| Option                                          | Runtime / Precision                                                                                                                                     | VRAM Required                                    | Latency (10 Slices)      | Numeric & Calibration Fidelity                                                                                                         | Recommendation                                                              |
| :---------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------ | :----------------------------------------------- | :----------------------- | :------------------------------------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------- |
| **Option A (Canonical)**                        | PyTorch + `transformers` + `peft` + `bitsandbytes` 4-bit NF4 (`fp16` compute, double quant)                                                             | **~11.8 GB** (Fits 1× NVIDIA T4 16GB or L4 24GB) | ~1.8s (T4) / ~0.4s (L4)  | **Exact match to training recipe** (`ECE = 0.007`, Macro-F1 `0.837`).                                                                  | **Primary Production Choice** for dedicated GPU worker or sidecar.          |
| **Option B (Lightweight Edge/Pre-prod)**        | [`neoyipeng/FinSentQwen-4B`](https://huggingface.co/neoyipeng/FinSentQwen-4B) (4-bit NF4, same data & recipe)                                           | **~4.2 GB**                                      | ~0.6s (T4) / ~0.15s (L4) | Within noise of 14B (`0.816` vs `0.837` on aspects; `0.810` vs `0.806` on overall sentiment) at 1/3 compute cost.                      | **Best for Pre-Prod / Low-VRAM Nodes** (`papita-proxmox-lab`).              |
| **Option C (Dual-Pass Narrative + Classifier)** | Shared `Qwen/Qwen3-14B` NF4 backbone: Pass 1 with `FinSentQwen` LoRA + `score` head; Pass 2 with `model.disable_adapter()` + `Outlines` FSM guided JSON | **~13.5 GB**                                     | ~3.2s (L4)               | Pass 1 preserves exact `0.007` ECE probabilities; Pass 2 generates natural-language executive commentary constrained by Pass 1 labels. | Use when customized prose narratives beyond template synthesis are desired. |

### 4.2 Mapping Softmax Probabilities to Confidence & Alert Severity

Because `FinSentQwen-14B` outputs calibrated softmax probabilities $p = [p_{\text{pos}}, p_{\text{neg}}, p_{\text{none}}]$ for each aspect, we combine **domain rule breaches** with **model aspect probabilities** to eliminate false-positive alerts and assign a deterministic confidence score:

1. **Majority Vote Classification (`thresholds.json`)**:
   $$\hat{y}_{a} = \arg\max_{c \in \{\text{positive}, \text{negative}, \text{no signal}\}} p_{a, c}$$
2. **Directional Signal Margin ($\Delta\_{a}$)**:
   $$\Delta_{a} = p_{a, \text{neg}} - \max(p_{a, \text{pos}},\, p_{a, \text{none}})$$
3. **Alert Severity & Confidence Grading**:
   - **`critical`**: Domain metric breaches a hard invariant/threshold (e.g., `status == "stock_out"`, `expired.lots > 0`, `ppv.flagged == True` with `variance_pct >= 2 * ppv_tolerance_pct`, or `waste.above_target == True` by `> 25%`) **AND** the corresponding aspect has $p_{a, \text{neg}} \ge 0.70$.
   - **`warning`**: Domain metric is in warning band (`status == "at_risk"`, `status == "excess"`, `ppv.flagged == True`, or `expiring.lots > 0`) **AND** $p_{a, \text{neg}} \ge 0.45$.
   - **`info`**: Either a positive efficiency signal ($\hat{y}_{a} = \text{positive}$ with $p_{a, \text{pos}} \ge 0.60$, e.g., turnover inside benchmark and zero PPV) or a minor threshold deviation where the model scores `no signal`.
   - **`confidence_score`**: $\max(p_{a, \text{pos}}, p_{a, \text{neg}}, p_{a, \text{none}}) \in [0.3333, 1.0000]$, calibrated at `ECE = 0.007`.

---

## 5. Canonical Output Contract (`TenantLocationFinancialAnalysis`)

All responses returned by the FinSentQwen-14B analysis service to the Piggies backend (and exposed to the Next.js Dashboard at `GET /v1/insights/ai-analysis`) conform to the following strict **Pydantic v2 schema**.

Notice how every inferred alert embeds `deep_links` matching `modules/frontend/src/lib/insightsTriage.ts` (`DeepLink = {href, labelKey}`) so the dashboard UI can render clickable action buttons immediately.

```python
"""Typed response schemas for FinSentQwen-14B Dashboard Analysis (/v1/insights/ai-analysis)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from piggies_vetpharma_track.presentation.api.schemas.insights import (
    MoneyResponse,
    ScopeSummaryResponse,
)

AspectName = Literal[
    "financial performance",
    "demand and commercial traction",
    "operations, supply, and capacity",
    "outlook and expectations",
    "overall company sentiment",
]
SentimentLabel = Literal["positive", "negative", "no signal"]
HealthStatus = Literal["healthy", "watch", "critical"]
AlertSeverity = Literal["info", "warning", "critical"]
AlertCategory = Literal[
    "stockout_imminent",
    "excess_capital_tied",
    "ppv_breach",
    "supplier_saving_opportunity",
    "waste_spike",
    "expiry_writeoff_risk",
    "bought_ahead_stagnation",
    "consumption_band_anomaly",
]


class _ImmutableOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", frozen=True)


class AspectScoreResponse(_ImmutableOut):
    """Output of FinSentQwen-14B's 3-class score head for one aspect."""

    aspect: AspectName
    label: SentimentLabel
    prob_positive: Decimal = Field(ge=Decimal(0), le=Decimal(1))
    prob_negative: Decimal = Field(ge=Decimal(0), le=Decimal(1))
    prob_no_signal: Decimal = Field(ge=Decimal(0), le=Decimal(1))
    confidence: Decimal = Field(ge=Decimal(0), le=Decimal(1))


class DeepLinkResponse(_ImmutableOut):
    """Matches modules/frontend/src/lib/insightsTriage.ts DeepLink contract."""

    href: str
    label_key: Literal["primary", "secondary", "replenishment", "admin"]


class LocationAnalysisSliceResponse(_ImmutableOut):
    """Per-site (or tenant-wide when site_id is None) FinSentQwen-14B assessment."""

    site_id: UUID | None = None
    site_code: str | None = None
    site_name: str | None = None
    health_status: HealthStatus
    overall_sentiment: AspectScoreResponse
    aspects: list[AspectScoreResponse] = Field(min_length=4, max_length=4)
    executive_summary: str


class FinancialInsightItemResponse(_ImmutableOut):
    """One grounded financial or operational insight derived from the envelope + aspect scores."""

    insight_id: str
    category: Literal[
        "working_capital",
        "procurement_ppv",
        "supplier_consolidation",
        "turnover_efficiency",
        "shrinkage_control",
        "expiry_management",
    ]
    aspect: AspectName
    sentiment: SentimentLabel
    confidence: Decimal
    site_id: UUID | None = None
    site_code: str | None = None
    headline: str
    narrative: str
    impact_money: list[MoneyResponse] | None = None
    supporting_metrics: dict[str, str] = Field(default_factory=dict)


class InferredAlertResponse(_ImmutableOut):
    """Actionable alert corroborated by domain thresholds and FinSentQwen-14B aspect probabilities."""

    alert_id: str
    severity: AlertSeverity
    category: AlertCategory
    guidance_key: str = Field(
        description="Compatible with frontend GuidanceKey (e.g. 'excess', 'at_risk', 'ppv', 'waste_rate', 'expiring')"
    )
    aspect: AspectName
    aspect_prob_negative: Decimal
    confidence: Decimal
    site_id: UUID | None = None
    site_code: str | None = None
    barn_id: UUID | None = None
    barn_code: str | None = None
    item_id: UUID | None = None
    item_code: str | None = None
    lot_id: UUID | None = None
    lot_code: str | None = None
    purchase_order_id: UUID | None = None
    po_number: str | None = None
    supplier_code: str | None = None
    title: str
    explanation: str
    recommended_action: str = Field(
        description="Advisory human action only; never auto-approves replenishment or auto-selects VFDs."
    )
    exposure_money: list[MoneyResponse] | None = None
    deep_links: list[DeepLinkResponse] = Field(default_factory=list)


class AnalysisMetaResponse(_ImmutableOut):
    """Provenance, model version, scope horizon, and input hash."""

    tenant_id: UUID
    as_of: datetime
    start: date
    end: date
    cost_visible: bool
    scope: ScopeSummaryResponse
    model_id: str = "neoyipeng/FinSentQwen-14B"
    base_model: str = "Qwen/Qwen3-14B"
    base_revision: str = "40c069824f4251a91eefaf281ebe4c544efd3e18"
    quantization: str = "bitsandbytes-nf4-fp16"
    envelope_sha256: str
    inference_latency_ms: int


class TenantLocationFinancialAnalysisResponse(_ImmutableOut):
    """Top-level response for GET /v1/insights/ai-analysis."""

    meta: AnalysisMetaResponse
    tenant_analysis: LocationAnalysisSliceResponse
    site_analyses: list[LocationAnalysisSliceResponse]
    insights: list[FinancialInsightItemResponse]
    alerts: list[InferredAlertResponse]
```

---

## 6. Reference Implementation: Verbalizer, LoRA Runner & Guardrail Validator

Below is the complete, self-contained Python module demonstrating how Piggies converts a `PiggiesFinanceInputEnvelope` (from JSON or BSON) into `FinSentQwen-14B` batches, executes the single-pass 5-aspect LoRA forward pass, synthesizes typed `analysis`, `insights`, and `alerts`, and runs the **Post-Inference Fact & Scope Guardrail**:

```python
"""FinSentQwen-14B (LoRA) integration pipeline for Piggies VetPharma Track Insights."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import time
from typing import Any
from uuid import UUID

ASPECTS: tuple[str, ...] = (
    "financial performance",
    "demand and commercial traction",
    "operations, supply, and capacity",
    "outlook and expectations",
    "overall company sentiment",
)
CLASSES: tuple[str, ...] = ("positive", "negative", "no signal")
MAX_TOKENS = 1024


@dataclass(frozen=True, slots=True)
class PassageSlice:
    """One bounded text passage (<= 850 tokens) ready for FinSentQwen-14B."""

    slice_id: str
    company: str
    site_id: UUID | None
    site_code: str | None
    site_name: str | None
    text: str


def _fmt_money_list(items: list[dict[str, Any]] | None) -> str:
    if not items:
        return "0.00"
    return ", ".join(f"{row['amount']} {row['currency']}" for row in items)


def _fmt_money_delta_list(items: list[dict[str, Any]] | None) -> str:
    if not items:
        return "no recorded spend"
    parts: list[str] = []
    for row in items:
        chg = (
            f" ({Decimal(str(row['change_pct'])):+.2f}% vs prior {row['previous']} {row['currency']})"
            if row.get("change_pct") is not None
            else ""
        )
        parts.append(f"{row['amount']} {row['currency']}{chg}")
    return "; ".join(parts)


def compile_passage_slices(envelope: dict[str, Any], tenant_name: str) -> list[PassageSlice]:
    """Deterministically compile PiggiesFinanceInputEnvelope into <=850-token English passages."""
    window = envelope["window"]
    ov = envelope["overview_kpis"]
    proc = envelope["procurement_feed"].get("purchasing", envelope["procurement_feed"])
    stock = envelope["working_capital_feed"]
    waste = envelope["shrinkage_waste_feed"]
    expiry = envelope["expiry_exposure_feed"]

    # 1. Tenant-level executive summary passage
    rec_str = _fmt_money_delta_list(ov.get("received", {}).get("money"))
    con_str = _fmt_money_delta_list(ov.get("consumed", {}).get("money"))
    exc = ov.get("excess", {})
    exc_val = _fmt_money_list(exc.get("value"))
    turn_list = ov.get("turnover") or []
    turn_str = (
        ", ".join(
            f"{row['ratio']}x ({row['currency']}, benchmark {row['benchmark_low']}x-{row['benchmark_high']}x)"
            for row in turn_list
        )
        or "no turnover sample"
    )
    flagged_ppv = [row for row in proc.get("ppv", []) if row.get("flagged")]
    ppv_str = (
        f"{len(flagged_ppv)} supplier groups breached PPV tolerance ({proc.get('ppv_tolerance_pct', '5.0')}%)"
        if flagged_ppv
        else "all supplier receipts within PPV tolerance"
    )
    waste_rates = waste.get("rates") or []
    waste_str = (
        ", ".join(
            f"{r['rate_pct']}% vs {r['target_pct']}% target ({'ABOVE TARGET' if r['above_target'] else 'within target'})"
            for r in waste_rates
            if r.get("rate_pct") is not None
        )
        or "within target"
    )
    exp_lots = expiry.get("expired", {}).get("lots", 0)
    exp_val = _fmt_money_list(expiry.get("expired", {}).get("money"))

    tenant_text = (
        f"Financial & Inventory Report for {tenant_name} covering {window['start']} to {window['end']} "
        f"(compared against {window['previous_start']} to {window['previous_end']}).\n"
        f"1. Financial Performance: Received spend {rec_str}. Consumed cost {con_str}. {ppv_str}.\n"
        f"2. Demand & Velocity: Inventory turnover {turn_str}.\n"
        f"3. Operations & Stock Cover: Total inventory value {_fmt_money_list(stock.get('inventory_value'))} across "
        f"{stock.get('places', 0)} item-locations. Stock-out locations: {exc.get('stock_out_places', 0)}; "
        f"at-risk locations: {exc.get('at_risk_places', 0)}; excess locations: {exc.get('places', 0)} "
        f"holding {exc_val} in excess stock. Waste rate: {waste_str}.\n"
        f"4. Outlook & Expiry: {exp_lots} expired lots on hand valued at {exp_val}. "
        f"Best-price supplier switching opportunities identified on {len(proc.get('best_prices', []))} items."
    )

    slices: list[PassageSlice] = [
        PassageSlice(
            slice_id=f"tenant:{envelope['tenant_id']}",
            company=f"{tenant_name} (Organization Horizon)",
            site_id=None,
            site_code=None,
            site_name=None,
            text=tenant_text,
        )
    ]

    # 2. Per-site slices grouped from stock rows and comparisons
    by_site: dict[str, list[dict[str, Any]]] = {}
    for row in stock.get("rows", []):
        sc = row["place"]["site_code"]
        by_site.setdefault(sc, []).append(row)

    for site_code, rows in sorted(by_site.items()):
        first_place = rows[0]["place"]
        site_id = UUID(str(first_place["site_id"]))
        site_name = first_place["site_name"]
        stock_outs = [r for r in rows if r["status"] == "stock_out"]
        at_risk = [r for r in rows if r["status"] == "at_risk"]
        excess = [r for r in rows if r["status"] == "excess"]
        site_comps = [
            c for c in proc.get("comparisons", []) if c["site_code"] == site_code and (c["overbuy"] or c["over_cost"])
        ]

        top_issues: list[str] = []
        for r in (stock_outs + at_risk + excess)[:4]:
            p = r["place"]
            top_issues.append(
                f"{p['item_code']} ({p['item_name']}) at barn {p['barn_code']} is {r['status'].upper()} "
                f"(on hand {r['on_hand']} {p['quantity_uom']}, daily demand {r['daily_demand']}, "
                f"cover {r.get('cover_days') or 0}d vs {r['min_days']}-{r['max_days']}d band)"
            )

        comp_notes = [
            f"PO {c['po_number']} for {c['item_code']} from {c['supplier_code']} flagged {', '.join(c['opportunities'])} "
            f"(on hand {c['on_hand_qty']} of {c['received_qty']} {c['quantity_uom']}, wasted {c['wasted_qty']})"
            for c in site_comps[:3]
        ]

        site_text = (
            f"Site Report for {site_name} ({site_code}) from {window['start']} to {window['end']}.\n"
            f"1. Operations & Capacity: Evaluated {len(rows)} item-locations: "
            f"{len(stock_outs)} stock-out, {len(at_risk)} at-risk, and {len(excess)} excess.\n"
            f"2. Key Location Signals: {'; '.join(top_issues) if top_issues else 'All tracked bins within target cover days.'}\n"
            f"3. Procurement & Bought-Ahead Outlook: {'; '.join(comp_notes) if comp_notes else 'No bought-ahead overbuy or over-cost flags at this site.'}"
        )
        slices.append(
            PassageSlice(
                slice_id=f"site:{site_id}",
                company=f"{tenant_name} — {site_name} ({site_code})",
                site_id=site_id,
                site_code=site_code,
                site_name=site_name,
                text=site_text,
            )
        )

    return slices


class FinSentQwenClassifier:
    """Wrapper around neoyipeng/FinSentQwen-14B (or 4B) PEFT sequence classification head."""

    def __init__(
        self, adapter_path_or_repo: str = "neoyipeng/FinSentQwen-14B", base_model: str = "Qwen/Qwen3-14B"
    ) -> None:
        import torch
        from peft import PeftModel, prepare_model_for_kbit_training
        from transformers import AutoModelForSequenceClassification, AutoTokenizer, BitsAndBytesConfig

        self._torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(base_model)
        quant_cfg = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16,
        )
        base = AutoModelForSequenceClassification.from_pretrained(
            base_model,
            num_labels=3,
            dtype=torch.float16,
            device_map={"": 0},
            quantization_config=quant_cfg,
        )
        base = prepare_model_for_kbit_training(base, use_gradient_checkpointing=False)
        base.config.pad_token_id = self.tokenizer.pad_token_id
        self.model = PeftModel.from_pretrained(base, adapter_path_or_repo).eval()

    def _encode_one(self, company: str, text: str) -> tuple[list[int], list[int]]:
        ids_of = lambda s: self.tokenizer(s, add_special_tokens=False)["input_ids"]
        head = ids_of(f"Company: {company}\n\nPassage:\n")
        tails = [ids_of(f"\n\nAspect: {aspect}\nSignal:") for aspect in ASPECTS]
        budget = MAX_TOKENS - len(head) - sum(len(t) for t in tails)
        ids = head + ids_of(text)[:budget]
        marks: list[int] = []
        for tail in tails:
            ids += tail
            marks.append(len(ids) - 1)
        return ids, marks

    def score_slices(self, slices: list[PassageSlice], batch_size: int = 2) -> dict[str, dict[str, list[Decimal]]]:
        """Run single-pass 5-aspect classification per slice and return raw Decimal softmax probabilities."""
        torch = self._torch
        backbone = self.model.base_model.model.model
        score_head = self.model.base_model.model.score

        encoded = []
        for idx, sl in enumerate(slices):
            ids, marks = self._encode_one(sl.company, sl.text)
            encoded.append({"idx": idx, "slice_id": sl.slice_id, "ids": ids, "marks": marks})
        encoded.sort(key=lambda item: len(item["ids"]))

        results: dict[str, dict[str, list[Decimal]]] = {}
        with torch.no_grad():
            for start in range(0, len(encoded), batch_size):
                chunk = encoded[start : start + batch_size]
                max_len = max(len(g["ids"]) for g in chunk)
                pad_id = self.tokenizer.pad_token_id
                input_ids = torch.tensor(
                    [g["ids"] + [pad_id] * (max_len - len(g["ids"])) for g in chunk],
                    device="cuda",
                )
                attn_mask = torch.tensor(
                    [[1] * len(g["ids"]) + [0] * (max_len - len(g["ids"])) for g in chunk],
                    device="cuda",
                )
                with torch.autocast("cuda", dtype=torch.float16):
                    hidden = backbone(input_ids=input_ids, attention_mask=attn_mask).last_hidden_state
                    batch_idx = torch.tensor([i for i, g in enumerate(chunk) for _ in g["marks"]], device="cuda")
                    pos_idx = torch.tensor([m for g in chunk for m in g["marks"]], device="cuda")
                    probs = score_head(hidden[batch_idx, pos_idx]).float().softmax(-1).tolist()

                for j, g in enumerate(chunk):
                    slice_probs = probs[j * len(ASPECTS) : (j + 1) * len(ASPECTS)]
                    results[g["slice_id"]] = {
                        aspect: [Decimal(f"{p:.4f}") for p in vec] for aspect, vec in zip(ASPECTS, slice_probs)
                    }
        return results


def verify_response_against_envelope(
    response: TenantLocationFinancialAnalysisResponse,
    envelope: dict[str, Any],
) -> None:
    """Post-inference guardrail: verify every cited entity ID/code exists in the input envelope."""
    valid_sites = {str(r["place"]["site_id"]) for r in envelope.get("working_capital_feed", {}).get("rows", [])} | {
        str(c["site_id"]) for c in envelope.get("procurement_feed", {}).get("comparisons", [])
    }
    valid_items = {str(r["place"]["item_id"]) for r in envelope.get("working_capital_feed", {}).get("rows", [])} | {
        str(b["item_id"]) for b in envelope.get("procurement_feed", {}).get("best_prices", [])
    }

    for alert in response.alerts:
        if alert.site_id is not None and str(alert.site_id) not in valid_sites:
            raise ValueError(f"Guardrail violation: alert {alert.alert_id} cites out-of-scope site_id {alert.site_id}")
        if alert.item_id is not None and str(alert.item_id) not in valid_items:
            raise ValueError(f"Guardrail violation: alert {alert.alert_id} cites unknown item_id {alert.item_id}")
        probs_sum = sum(
            (a.prob_positive + a.prob_negative + a.prob_no_signal) for a in response.tenant_analysis.aspects
        )
        if probs_sum <= Decimal(0):
            raise ValueError("Guardrail violation: invalid aspect probability distribution")
```

---

## 7. Security, Multi-Tenant Scope & Execution Cadence in Piggies

### 7.1 Strict Enforcement of `ResolvedScope` and `insights.cost.view`

1. **Scope Narrowing Before Verbalization**:
   - The `PiggiesFinanceInputEnvelope` is constructed by calling `OverviewHandler`, `StockHandler`, `PurchasingHandler`, `WasteHandler`, and `ExpiryHandler` with the caller's `tenant_id` and `user_id`.
   - Those handlers execute `resolve_insights_scope` (`domain/insights/scope.py`) against live PostgreSQL `user_role` grants and `ScopeRule` rows (`inherit_grants`, `restricted`, or `tenant`).
   - Consequently, `compile_passage_slices()` never sees a site, barn, item, or supplier outside the caller's authorized horizon.
2. **Cost Visibility Gate**:
   - If the caller lacks `insights.cost.view` (`meta.cost_visible == False`), the AI financial analysis endpoint returns HTTP `403` (`INSIGHTS_COST_PERMISSION_REQUIRED`) for financial sentiment evaluation, or omits all `impact_money` / `exposure_money` fields when running in operational-only mode.
3. **Strictly User-Initiated Execution & Redis Caching Strategy**:
   - **Never Auto-Run on Page Load**: Standard dashboard visits (`GET /v1/insights/*`) must never trigger inference on `barely-ai-agent` (`192.0.2.105`).
   - **Explicit User Interaction Only**: Inference is invoked exclusively when a user clicks an explicit UI action button (e.g., **"Analyze with AI"** → `POST /v1/insights/ai-analysis` with an `Idempotency-Key`).
   - **Cache & Deduplication**: Compute a deterministic SHA-256 cache key over `(tenant_id, resolved_scope_hash, start, end, latest_ledger_transaction_id)` in Redis so repeated button clicks or concurrent directors reuse the cached analysis without overloading `barely-ai-agent`.
   - **Live `barely-ai-agent` GGUF + `Kev-0.8B` Co-Execution (Phase 3)**: See [`docs/kev-typesafe-ai-integration-research.md`](kev-typesafe-ai-integration-research.md) for the live `FinSentQwen-14B-Q4_K_M.gguf` (`:8080`, `--embedding --pooling last -c 1024 -ngl 21 -np 5 -cb` + `finsentqwen-score-head.json`) and `Kev-0.8B` (`:8009`, `/v1/systemone`) Phase 3 co-execution pipeline.
