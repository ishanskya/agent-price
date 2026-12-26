import math
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    known_cost_usd: float = 0.0
    unknown_cost_calls: int = 0

    @property
    def cost_usd(self) -> float | None:
        return None if self.unknown_cost_calls else self.known_cost_usd


class UsageTracker:
    def __init__(self):
        self._lock = Lock()
        self._usage = Usage()

    def snapshot(self) -> Usage:
        with self._lock:
            return self._usage

    def record(self, prompt: int, completion: int, cost: float | None) -> None:
        if type(cost) not in (int, float) or cost < 0 or not math.isfinite(cost):
            cost = None
        with self._lock:
            old = self._usage
            self._usage = Usage(
                old.calls + 1,
                old.prompt_tokens + (prompt if type(prompt) is int and prompt > 0 else 0),
                old.completion_tokens
                + (completion if type(completion) is int and completion > 0 else 0),
                old.known_cost_usd + (cost or 0),
                old.unknown_cost_calls + int(cost is None),
            )
