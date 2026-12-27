from fastapi import APIRouter, HTTPException

from agents.ensemble_agent import FRONTIER_WEIGHT, SPECIALIST_WEIGHT
from pricing_api.dependencies import (
    EnsembleDep,
    FrontierDep,
    PriceProviderDep,
    SettingsDep,
    frontier_enabled,
    get_preprocessor,
)
from pricing_api.schemas.pricing import (
    EnsembleResponse,
    EstimateRequest,
    EstimateResponse,
    FrontierResponse,
    PricingOptions,
)
from pricing_core import estimate
from pricing_core.estimation import prepare_description
from retrieval.search import IndexUnavailable

router = APIRouter()


@router.post("/estimate")
def predict(
    listing: EstimateRequest,
    settings: SettingsDep,
    price: PriceProviderDep,
) -> EstimateResponse:
    cleanup = cleanup_for(listing, settings)
    try:
        result = estimate(listing.description, price, cleanup)
    except Exception as exc:
        raise HTTPException(502, "Estimate failed. Check the configured providers.") from exc
    return EstimateResponse.model_validate(result, from_attributes=True)


def cleanup_for(listing: EstimateRequest, settings: SettingsDep):
    cleanup = None
    if listing.cleanup:
        processor = get_preprocessor(settings)
        if processor is None:
            raise HTTPException(400, "Description cleanup is unavailable.")
        cleanup = processor.preprocess
    return cleanup


@router.get("/pricing/options")
def options(settings: SettingsDep) -> PricingOptions:
    enabled = frontier_enabled(settings)
    return PricingOptions(
        frontier=enabled,
        ensemble=enabled and settings.mode == "modal",
        dataset=settings.frontier_dataset,
        specialist_weight=float(SPECIALIST_WEIGHT),
        frontier_weight=float(FRONTIER_WEIGHT),
    )


def quote(listing, settings, agent):
    cleanup = cleanup_for(listing, settings)
    try:
        text = prepare_description(listing.description, cleanup)
        return text, agent.quote(text)
    except IndexUnavailable as exc:
        raise HTTPException(
            503, "The product index or local encoder is unavailable or busy."
        ) from exc
    except TimeoutError as exc:
        raise HTTPException(504, "Pricing timed out.") from exc
    except Exception as exc:
        raise HTTPException(502, "Pricing failed. Check the configured providers.") from exc


@router.post("/estimate/frontier")
def frontier_estimate(
    listing: EstimateRequest, settings: SettingsDep, agent: FrontierDep
) -> FrontierResponse:
    text, result = quote(listing, settings, agent)
    return FrontierResponse(
        description=text, amount=result.amount, currency="USD", comparables=result.comparables
    )


@router.post("/estimate/ensemble")
def ensemble_estimate(
    listing: EstimateRequest, settings: SettingsDep, agent: EnsembleDep
) -> EnsembleResponse:
    text, result = quote(listing, settings, agent)
    return EnsembleResponse(
        description=text,
        amount=result.amount,
        currency="USD",
        comparables=result.frontier.comparables,
        specialist_amount=result.specialist,
        frontier_amount=result.frontier.amount,
        specialist_weight=float(SPECIALIST_WEIGHT),
        frontier_weight=float(FRONTIER_WEIGHT),
    )
