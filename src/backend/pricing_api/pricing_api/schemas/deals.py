from pydantic import BaseModel, ConfigDict, Field


class FeedInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    category: str = Field(min_length=1, max_length=60)
    url: str = Field(min_length=1, max_length=1500)
    enabled: bool = True


class FeedResponse(FeedInput):
    id: int


class Categories(BaseModel):
    categories: list[str]
    available: bool


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    categories: list[str] = Field(default_factory=list)
    offset: int = Field(default=0, ge=0)


class Deal(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    source_id: str
    category: str
    title: str
    description: str
    cents: int
    url: str


class ScanResponse(BaseModel):
    scan_id: str
    deals: list[Deal]
    failed_feeds: int
    skipped_links: int
    feeds_checked: int
    feeds_total: int
    next_offset: int | None


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scan_id: str = Field(pattern="^[a-f0-9]{32}$")
    source_id: str = Field(pattern="^[0-9]+-[0-9]+$", max_length=50)


class Recent(BaseModel):
    scan_id: str
    deal: Deal
    state: str | None


class Inbox(BaseModel):
    available: bool
    items: list[Recent]


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    notify: bool = False
    batch: int = Field(default=1, ge=1)


class PlanResponse(BaseModel):
    deal: Deal | None
    estimated: int | None
    savings: int | None
    count: int
    failed: int
    more: bool
    notification: str


class Launch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source_ids: list[int] = Field(min_length=1, max_length=4)
    notify: bool = False
