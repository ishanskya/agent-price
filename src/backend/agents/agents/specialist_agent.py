from collections.abc import Callable
from typing import Protocol

from agents.base_agent import Agent


class RemotePrice(Protocol):
    def remote(self, description: str) -> float: ...


class Pricer(Protocol):
    price: RemotePrice


def resolve_pricer(app: str) -> Pricer:
    import modal

    return modal.Cls.from_name(app, "Pricer")()


class SpecialistAgent(Agent):
    """Reuse a handle to the fine-tuned model for single-product estimates."""

    name = "Specialist Agent"

    def __init__(
        self, app: str = "pricer-service", *, resolve: Callable[[str], Pricer] = resolve_pricer
    ) -> None:
        self.log(f"Initializing Modal Pricer for {app}")
        self.pricer = resolve(app)

    def price(self, description: str) -> float:
        self.log("Calling remote fine-tuned model")
        result = self.pricer.price.remote(description)
        self.log(f"Predicted ${result:.2f}")
        return result
