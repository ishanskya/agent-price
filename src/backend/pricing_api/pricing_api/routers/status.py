from fastapi import APIRouter

from pricing_api.dependencies import SettingsDep, cleanup_available
from pricing_api.schemas.status import StatusResponse

router = APIRouter()


@router.get("/status")
def status(settings: SettingsDep) -> StatusResponse:
    return StatusResponse(mode=settings.mode, cleanup=cleanup_available(settings))
