"""Port: FinSentQwen-14B 5-aspect financial sentiment classifier."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Protocol

ASPECTS: tuple[str, ...] = (
    "financial performance",
    "demand and commercial traction",
    "operations, supply, and capacity",
    "outlook and expectations",
    "overall company sentiment",
)
SENTIMENT_CLASSES: tuple[Literal["positive", "negative", "no signal"], ...] = (
    "positive",
    "negative",
    "no signal",
)


@dataclass(frozen=True, slots=True)
class AspectScore:
    """Calibrated 3-class probabilities for one FinSentQwen-14B aspect."""

    aspect: str
    label: Literal["positive", "negative", "no signal"]
    prob_positive: Decimal
    prob_negative: Decimal
    prob_no_signal: Decimal
    confidence: Decimal


class FinancialAspectModelPort(Protocol):
    """Non-generative 5-aspect sentiment classifier. Implementations return ``None`` on outage."""

    def score_passage(
        self,
        *,
        company: str,
        passage_text: str,
    ) -> Mapping[str, AspectScore] | None:
        """Score a bounded <=2,600-char passage across the 5 canonical financial aspects."""
