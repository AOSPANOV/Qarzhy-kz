from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from enum import Enum

from qarzhy.domain import validate_month


class AnalyticsStrategy(ABC):
    """Selects the period used for comparison with the current month."""

    @abstractmethod
    def comparison_month(self, month: str) -> str | None:
        raise NotImplementedError


class PreviousCalendarMonthStrategy(AnalyticsStrategy):
    def comparison_month(self, month: str) -> str:
        validate_month(month)
        year, month_number = map(int, month.split("-"))
        if month_number == 1:
            return f"{year - 1:04d}-12"
        return f"{year:04d}-{month_number - 1:02d}"


class NoComparisonStrategy(AnalyticsStrategy):
    def comparison_month(self, month: str) -> None:
        validate_month(month)
        return None


class BudgetStatus(str, Enum):
    NORMAL = "normal"
    WARNING = "warning"
    EXCEEDED = "exceeded"


class BudgetState(ABC):
    status: BudgetStatus

    @abstractmethod
    def progress_percent(self, spent: int, limit: int) -> int:
        raise NotImplementedError


class WithinLimitState(BudgetState):
    status = BudgetStatus.NORMAL

    def progress_percent(self, spent: int, limit: int) -> int:
        return min(round(spent / limit * 100), 100)


class ApproachingLimitState(BudgetState):
    status = BudgetStatus.WARNING

    def progress_percent(self, spent: int, limit: int) -> int:
        return min(round(spent / limit * 100), 100)


class ExceededLimitState(BudgetState):
    status = BudgetStatus.EXCEEDED

    def progress_percent(self, spent: int, limit: int) -> int:
        return min(round(spent / limit * 100), 100)


@dataclass(frozen=True)
class BudgetLimit:
    spent: int
    limit: int
    state: BudgetState

    @classmethod
    def evaluate(cls, spent: int, limit: int) -> "BudgetLimit":
        if limit <= 0:
            raise ValueError("A budget limit must be greater than zero.")
        ratio = spent / limit
        if ratio >= 1:
            state: BudgetState = ExceededLimitState()
        elif ratio >= 0.8:
            state = ApproachingLimitState()
        else:
            state = WithinLimitState()
        return cls(spent=spent, limit=limit, state=state)

    def as_dict(self, category: str) -> dict[str, int | str]:
        return {
            "category": category,
            "limit": self.limit,
            "spent": self.spent,
            "status": self.state.status.value,
            "progress": self.state.progress_percent(self.spent, self.limit),
        }


def month_bounds(month: str) -> tuple[str, str]:
    validate_month(month)
    year, month_number = map(int, month.split("-"))
    start = f"{month}-01"
    end = (
        date(year + 1, 1, 1)
        if month_number == 12
        else date(year, month_number + 1, 1)
    )
    return start, end.isoformat()
