"""Per-admin run history. A process-safe lease covers both planner endpoints."""

from threading import Thread
from time import time

from fastapi import HTTPException

from agents.progress import observer
from deals.store import Conflict, RateLimited
from deals.workflows import Busy, Lease, active, snapshot
from pricing_api.schemas.deals import PlanResponse


def acquire(store, owner):
    try:
        return Lease(store, "planner:" + owner)
    except Busy as exc:
        raise HTTPException(409, "A planner run is already active.") from exc


def latest(store, owner=""):
    scope = "planner:" + owner
    data = snapshot(store, scope, owner=owner)
    if data and data["state"] == "running" and not active(store, scope, data["id"]):
        data = snapshot(store, scope, uid=data["id"], owner=owner)
        if data["state"] == "running":
            data.update(
                state="failed",
                error="Run interrupted. Check Notifications before retrying.",
                ended=data["events"][-1]["at"],
            )
    return data


def start(store, action, sources, notify, owner=""):
    lock = acquire(store, owner)
    data = {
        "id": lock.token,
        "state": "running",
        "started": time(),
        "ended": None,
        "events": [],
        "sources": sources,
        "notify": notify,
        "result": None,
        "error": None,
    }

    def save():
        lock.save("planner:" + owner, owner, data)

    def event(agent, detail, state="active"):
        data["events"].append({"agent": agent, "detail": detail, "state": state, "at": time()})
        save()

    def worker():
        token = observer.set(event)
        try:
            data["result"] = PlanResponse.model_validate(action()).model_dump(mode="json")
            data.update(state="completed", ended=time())
            save()
        except Exception as exc:  # noqa: BLE001 - never persist raw provider errors
            error = "Run stopped. Check feeds, GPT, Modal and the published index."
            if isinstance(exc, Conflict):
                error = str(exc)
            elif isinstance(exc, RateLimited):
                error = "Wait 30 seconds between scans."
            elif isinstance(exc, TimeoutError):
                error = "Run timed out. Check Notifications before retrying."
            data.update(state="failed", error=error, ended=time())
            event(data["events"][-1]["agent"], error, "failed")
        finally:
            observer.reset(token)
            lock.release()

    try:
        event("Planning", "Run started")
        Thread(target=worker, daemon=True).start()
    except BaseException:
        lock.release()
        raise
    return {"id": data["id"]}
