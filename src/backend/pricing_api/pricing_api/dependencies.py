from collections.abc import Callable
from functools import cache, lru_cache, partial
from threading import Lock
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from agents import EnsembleAgent, FrontierAgent, MessagingAgent, ScannerAgent
from agents.planning_agent import AutonomousPlanningAgent
from deals.store import Store
from llm import LLMClient, Preprocessor
from notifications.pushover import Pushover
from pricing_api.settings import Settings, get_settings
from pricing_core import modal_price
from pricing_core.cleanup import legacy_preprocessor
from pricing_core.deal_flow import scan
from retrieval.search import search

SettingsDep = Annotated[Settings, Depends(get_settings)]
PriceProvider = Callable[[str], float]


def demo_price(_: str) -> float:
    return 129.0


def get_price_provider(settings: SettingsDep) -> PriceProvider:
    if settings.mode == "modal":
        return partial(modal_price, settings.modal_app)
    return demo_price


PriceProviderDep = Annotated[PriceProvider, Depends(get_price_provider)]


def cleanup_available(settings: Settings) -> bool:
    return bool(settings.preprocessor_model or settings.cleanup_model)


_init_lock = Lock()


@lru_cache(maxsize=1)
def _build_preprocessor(settings: Settings) -> Preprocessor:
    if settings.preprocessor_model:
        client = LLMClient(
            settings.preprocessor_model,
            base_url=settings.preprocessor_base_url,
            api_key=settings.preprocessor_key.get_secret_value(),
            reasoning_effort=settings.preprocessor_reasoning_effort,
        )
        return Preprocessor(client, settings.preprocessor_prompt)
    return legacy_preprocessor(
        settings.cleanup_model, settings.cleanup_url, settings.cleanup_key.get_secret_value()
    )


def get_preprocessor(settings: Settings) -> Preprocessor | None:
    if not cleanup_available(settings):
        return None
    # Serialize initial construction only, never provider calls.
    with _init_lock:
        return _build_preprocessor(settings)


def frontier_enabled(settings: Settings) -> bool:
    return settings.frontier_enabled and bool(settings.frontier_key.get_secret_value().strip())


@lru_cache(maxsize=1)
def _frontier_client(settings: Settings) -> LLMClient:
    return LLMClient(
        settings.frontier_model,
        api_key=settings.frontier_key.get_secret_value(),
        reasoning_effort=settings.frontier_reasoning_effort,
    )


@lru_cache(maxsize=1)
def _frontier(settings: Settings) -> FrontierAgent:
    return FrontierAgent(
        _frontier_client(settings), partial(search, dataset=settings.frontier_dataset)
    )


def get_frontier(settings: SettingsDep) -> FrontierAgent:
    if not frontier_enabled(settings):
        raise HTTPException(503, "Frontier pricing is disabled or missing credentials.")
    return _frontier(settings)


FrontierDep = Annotated[FrontierAgent, Depends(get_frontier)]


def get_ensemble(
    settings: SettingsDep,
    frontier: FrontierDep,
    price: PriceProviderDep,
) -> EnsembleAgent:
    if settings.mode != "modal":
        raise HTTPException(503, "Ensemble requires live Specialist pricing.")
    return EnsembleAgent(price, frontier)


EnsembleDep = Annotated[EnsembleAgent, Depends(get_ensemble)]


@cache
def database(url, root):
    return Store(root / ".deals/deals.sqlite3", url=url.get_secret_value())


def get_store(settings: SettingsDep) -> Store:
    from pathlib import Path

    return database(settings.database_url, Path.cwd())


StoreDep = Annotated[Store, Depends(get_store)]


def scan_enabled(settings: Settings) -> bool:
    return frontier_enabled(settings) and settings.frontier_model.startswith(
        ("openai/gpt-", "gpt-")
    )


def delivery_enabled(settings: Settings) -> bool:
    return scan_enabled(settings) and all(
        value.get_secret_value().strip()
        for value in (settings.pushover_token, settings.pushover_user)
    )


def get_scanner(settings: SettingsDep) -> ScannerAgent:
    if not scan_enabled(settings):
        raise HTTPException(503, "Enable Frontier with a GPT model and server key.")
    return ScannerAgent(_frontier_client(settings))


def get_messenger(settings: SettingsDep) -> MessagingAgent:
    if not delivery_enabled(settings):
        raise HTTPException(503, "Configure Frontier GPT and Pushover first.")
    return MessagingAgent(
        _frontier_client(settings),
        Pushover(
            settings.pushover_token.get_secret_value(), settings.pushover_user.get_secret_value()
        ),
    )


ScannerDep = Annotated[ScannerAgent, Depends(get_scanner)]
MessengerDep = Annotated[MessagingAgent, Depends(get_messenger)]


def get_planner(
    request: Request,
    settings: SettingsDep,
    store: StoreDep,
    scanner: ScannerDep,
    ensemble: EnsembleDep,
):
    return AutonomousPlanningAgent(
        _frontier_client(settings),
        partial(scan, store, scanner, [], unseen=True, owner=request.state.admin),
        ensemble,
        store,
    )


PlannerDep = Annotated[AutonomousPlanningAgent, Depends(get_planner)]
