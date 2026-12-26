from functools import lru_cache
from threading import Lock

from agents import SpecialistAgent

_init_lock = Lock()


@lru_cache(maxsize=1)
def _specialist(app: str) -> SpecialistAgent:
    return SpecialistAgent(app)


def modal_price(app: str, description: str) -> float:
    # Concurrent cache misses can otherwise initialize multiple handles.
    with _init_lock:
        agent = _specialist(app)
    return agent.price(description)
