import math
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from agents.base_agent import Agent
from agents.frontier_agent import FrontierAgent, FrontierQuote
from agents.progress import report

SPECIALIST_WEIGHT = Decimal("0.80")
FRONTIER_WEIGHT = Decimal("0.20")


@dataclass(frozen=True)
class EnsembleQuote:
    amount: float
    specialist: float
    frontier: FrontierQuote


class EnsembleAgent(Agent):
    name = "Ensemble Agent"

    def __init__(self, specialist: Callable[[str], float], frontier: FrontierAgent):
        self.specialist = specialist
        self.frontier = frontier

    def quote(self, description: str) -> EnsembleQuote:
        # Retrieve first so missing indexes never trigger a Modal inference.
        frontier = self.frontier.quote(description)
        report("Specialist", "Requesting Modal estimate")
        specialist = self.specialist(description)
        if type(specialist) not in (int, float) or not math.isfinite(specialist) or specialist <= 0:
            raise ValueError("Invalid specialist amount")
        report("Specialist", f"Modal estimate ${specialist:,.2f} · 80%", "completed")
        amount = (
            Decimal(str(specialist)) * SPECIALIST_WEIGHT
            + Decimal(str(frontier.amount)) * FRONTIER_WEIGHT
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount <= 0:
            raise ValueError("Invalid combined amount")
        return EnsembleQuote(float(amount), specialist, frontier)

    def price(self, description: str) -> float:
        return self.quote(description).amount
