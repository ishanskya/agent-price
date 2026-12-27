from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DatasetName = Literal["lite", "full"]


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset: DatasetName


class Build(Selection):
    limit: int = Field(gt=0, strict=True)


class Job(Selection):
    id: str
    action: Literal["download", "rebuild"]
    state: Literal["running", "complete", "failed", "interrupted"]
    stage: str = "starting"
    limit: int | None = None
    done: int = 0
    total: int = 0
    error: str | None = None


class Status(Selection):
    rows: int
    index: str
    count: int
    limit: int
    job: Job | None


class ProjectionRequest(Selection):
    dimensions: Literal[2, 3] = 2


class Point(BaseModel):
    description: str
    category: str
    price: float
    coordinates: list[float]


class Projection(ProjectionRequest):
    total: int
    points: list[Point]
