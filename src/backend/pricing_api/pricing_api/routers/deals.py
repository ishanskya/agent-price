import sqlite3
from functools import partial

from fastapi import APIRouter, Depends, HTTPException, Request

from deals.network import resolve
from deals.store import BATCH, Conflict, RateLimited
from pricing_api.dependencies import (
    MessengerDep,
    PlannerDep,
    ScannerDep,
    SettingsDep,
    StoreDep,
    delivery_enabled,
    get_messenger,
    scan_enabled,
)
from pricing_api.routers.admin import authenticate
from pricing_api.schemas.deals import (
    Categories,
    FeedInput,
    FeedResponse,
    Inbox,
    Launch,
    PlanRequest,
    PlanResponse,
    ScanRequest,
    ScanResponse,
    Selection,
)
from pricing_api.services import planner as runs
from pricing_core.deal_flow import notify, scan

router = APIRouter()
protected = APIRouter(prefix="/admin", dependencies=[Depends(authenticate)])


@router.get("/deals/categories")
def categories(settings: SettingsDep, store: StoreDep) -> Categories:
    return Categories(
        categories=sorted({f.category for f in store.feeds(enabled=True)}),
        available=scan_enabled(settings),
    )


@router.post("/deals/scan")
def scan_deals(
    body: ScanRequest, request: Request, store: StoreDep, agent: ScannerDep
) -> ScanResponse:
    if (
        request.headers.get("x-capstone-scan") != "1"
        or request.headers.get("origin", str(request.base_url).rstrip("/"))
        != str(request.base_url).rstrip("/")
        or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
    ):
        raise HTTPException(403, "Same-origin scan required.")
    try:
        return ScanResponse.model_validate(scan(store, agent, body.categories, body.offset))
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except RateLimited as exc:
        raise HTTPException(429, "Wait 30 seconds between scans.") from exc
    except Exception as exc:
        raise HTTPException(
            502, "Scan failed. Check feed access and Frontier GPT configuration."
        ) from exc


@protected.get("/feeds")
def list_feeds(store: StoreDep) -> list[FeedResponse]:
    return store.feeds()


def save_feed(body, store, feed_id=None):
    try:
        url, _ = resolve(body.url)
        return store.put(body.category, str(url), body.enabled, feed_id)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "This feed already exists.") from exc
    except Conflict as exc:
        raise HTTPException(404, "Unknown feed.") from exc
    except Exception as exc:
        raise HTTPException(
            400, "Enter a resolvable public HTTPS URL without credentials."
        ) from exc


@protected.post("/feeds", status_code=201)
def add_feed(body: FeedInput, store: StoreDep) -> FeedResponse:
    return save_feed(body, store)


@protected.put("/feeds/{feed_id}")
def edit_feed(feed_id: int, body: FeedInput, store: StoreDep) -> FeedResponse:
    return save_feed(body, store, feed_id)


@protected.delete("/feeds/{feed_id}", status_code=204)
def remove_feed(feed_id: int, store: StoreDep):
    try:
        store.remove(feed_id)
    except Conflict as exc:
        raise HTTPException(404, "Unknown feed.") from exc


@protected.get("/deals")
def recent(settings: SettingsDep, store: StoreDep) -> Inbox:
    return Inbox(available=delivery_enabled(settings), items=store.recent())


@protected.post("/deals/notify")
def send(body: Selection, store: StoreDep, agent: MessengerDep):
    try:
        notify(store, agent, body.scan_id, body.source_id)
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except RateLimited as exc:
        raise HTTPException(429, "Wait 10 seconds between notifications.") from exc
    except Exception as exc:
        raise HTTPException(502, "Pushover acceptance unconfirmed. No automatic resend.") from exc
    return {"accepted": True}


@protected.post("/planner/run")
def run_plan(
    body: PlanRequest, planner: PlannerDep, settings: SettingsDep, store: StoreDep
) -> PlanResponse:
    offset = (body.batch - 1) * BATCH
    if offset >= len(store.feeds(enabled=True)):
        raise HTTPException(409, "Refresh enabled feeds and select a valid batch.")
    send = partial(notify, store, get_messenger(settings)) if body.notify else None
    lease = runs.acquire(store)
    try:
        return PlanResponse.model_validate(planner.plan(send, offset=offset))
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except RateLimited as exc:
        raise HTTPException(429, "Wait 30 seconds between scans.") from exc
    except TimeoutError as exc:
        raise HTTPException(504, "Planner timed out. Check Notifications before retrying.") from exc
    except Exception as exc:
        raise HTTPException(
            502, "Planner stopped. Check feeds, GPT, Modal and the published index."
        ) from exc

    finally:
        lease.release()


@protected.get("/planner/latest")
def latest_plan(store: StoreDep):
    return runs.latest(store)


@protected.post("/planner/start", status_code=202)
def start_plan(body: Launch, planner: PlannerDep, settings: SettingsDep, store: StoreDep):
    sources = [f.category for f in store.feeds(enabled=True) if f.id in body.source_ids]
    if len(sources) != len(body.source_ids):
        raise HTTPException(409, "Choose distinct enabled sources.")
    send = partial(notify, store, get_messenger(settings)) if body.notify else None
    planner.scanner = partial(planner.scanner, source_ids=body.source_ids)
    return runs.start(store, partial(planner.plan, send), sources, body.notify)


router.include_router(protected)
