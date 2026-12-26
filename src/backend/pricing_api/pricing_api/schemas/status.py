from typing import Literal

from pydantic import BaseModel


class StatusResponse(BaseModel):
    mode: Literal["demo", "modal"]
    cleanup: bool
