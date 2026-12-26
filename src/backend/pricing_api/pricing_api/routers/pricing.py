from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from pricing_api.dependencies import SettingsDep, get_preprocessor, get_price_provider
from pricing_api.schemas.pricing import EstimateRequest, EstimateResponse
from pricing_core import estimate

router = APIRouter()


@router.post("/estimate")
def predict(
    listing: EstimateRequest,
    settings: SettingsDep,
    price: Annotated[Callable[[str], float], Depends(get_price_provider)],
) -> EstimateResponse:
    cleanup = None
    if listing.cleanup:
        processor = get_preprocessor(settings)
        if processor is None:
            raise HTTPException(400, "Description cleanup is unavailable.")
        cleanup = processor.preprocess
    try:
        result = estimate(listing.description, price, cleanup)
    except Exception as exc:
        raise HTTPException(502, "Estimate failed. Check the configured providers.") from exc
    return EstimateResponse.model_validate(result, from_attributes=True)
