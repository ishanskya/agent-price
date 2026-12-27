"""Durable last-run snapshot. A process-safe lease covers both planner endpoints."""

import json
from threading import Thread
from time import time
from uuid import uuid4

from fastapi import HTTPException
from filelock import FileLock, Timeout

from agents.progress import observer
from deals.store import Conflict, RateLimited
from pricing_api.schemas.deals import PlanResponse


def acquire(store):
    lock = FileLock(str(store.path) + ".planner.lock", thread_local=False)
    try:
        lock.acquire(timeout=0)
    except Timeout as exc:
        raise HTTPException(409, "A planner run is already active.") from exc
    return lock


def latest(store):
    path = store.path.with_suffix(".planner.json")
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    if data["state"] == "running":
        try:
            lock = acquire(store)
        except HTTPException:
            return data
        try:
            data = json.loads(path.read_text())
            if data["state"] == "running":
                data.update(
                    state="failed",
                    error="Run interrupted. Check Notifications before retrying.",
                    ended=data["events"][-1]["at"],
                )
        finally:
            lock.release()
    return data


def start(store, action, sources, notify):
    lock = acquire(store)
    path = store.path.with_suffix(".planner.json")
    data = {
        "id": uuid4().hex,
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
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(data))
        temp.replace(path)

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
