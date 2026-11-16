"""Port: typed System One decision engine (Kev-0.8B)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ChoiceQuestion:
    """Discrete single-choice question over named criteria."""

    instructions: str
    criteria: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class NoulQuestion:
    """Calibrated binary yes/no gate returning a probability in ``[0, 1]``."""

    instructions: str


@dataclass(frozen=True, slots=True)
class ScoreQuestion:
    """Scalar score question returning a calibrated value in ``[0, 1]``."""

    instructions: str


SystemOneQuestion = ChoiceQuestion | NoulQuestion | ScoreQuestion


@dataclass(frozen=True, slots=True)
class ChoiceAnswer:
    """Selected option and per-option probabilities."""

    choice: str
    confidence: Decimal
    probabilities: Mapping[str, Decimal] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class NoulAnswer:
    """Calibrated probability for a binary ``noul`` gate."""

    noul: Decimal


@dataclass(frozen=True, slots=True)
class ScoreAnswer:
    """Calibrated scalar score."""

    score: Decimal


SystemOneAnswer = ChoiceAnswer | NoulAnswer | ScoreAnswer


@dataclass(frozen=True, slots=True)
class SystemOneResponse:
    """Typed answers returned by ``POST /v1/systemone``."""

    model: str
    answers: Mapping[str, SystemOneAnswer]


class DecisionModelPort(Protocol):
    """Non-generative pointer/classifier port. Implementations must return ``None`` on outage."""

    def evaluate(
        self,
        *,
        state: str,
        questions: Mapping[str, SystemOneQuestion],
    ) -> SystemOneResponse | None:
        """Evaluate ``questions`` against ``state``, returning ``None`` when unavailable."""
