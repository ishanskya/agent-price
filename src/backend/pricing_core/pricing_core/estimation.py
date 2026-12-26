import math
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Estimate:
    description: str
    amount: float
    currency: str = "USD"


def estimate(
    description: str, price: Callable[[str], float], cleanup: Callable[[str], str] | None = None
) -> Estimate:
    text = description.strip()
    if not 1 <= len(text) <= 4000:
        raise ValueError("Invalid description")
    if cleanup:
        text = cleanup(text).strip()
        if not 1 <= len(text) <= 4000:
            raise ValueError("Invalid cleanup result")
    amount = price(text)
    if isinstance(amount, bool) or not math.isfinite(amount) or amount <= 0:
        raise ValueError("Invalid price")
    return Estimate(text, round(amount, 2))
