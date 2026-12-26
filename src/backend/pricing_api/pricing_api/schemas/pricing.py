from pydantic import BaseModel, ConfigDict, Field


class EstimateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    description: str = Field(min_length=1, max_length=4000)
    cleanup: bool = False


class EstimateResponse(BaseModel):
    description: str
    amount: float
    currency: str
