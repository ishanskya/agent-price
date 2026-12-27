from pydantic import BaseModel, ConfigDict, Field


class EstimateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    description: str = Field(min_length=1, max_length=4000)
    cleanup: bool = False


class EstimateResponse(BaseModel):
    description: str
    amount: float
    currency: str


class PricingOptions(BaseModel):
    frontier: bool
    ensemble: bool
    dataset: str
    specialist_weight: float
    frontier_weight: float


class ComparableResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    description: str
    category: str
    price: float = Field(gt=0, allow_inf_nan=False)


class FrontierResponse(EstimateResponse):
    comparables: list[ComparableResponse] = Field(min_length=5, max_length=5)


class EnsembleResponse(FrontierResponse):
    specialist_amount: float
    frontier_amount: float
    specialist_weight: float
    frontier_weight: float
