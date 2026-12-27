from hashlib import sha256
from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from filelock import Timeout

from pricing_api.credentials import verify_password
from pricing_api.dependencies import SettingsDep, StoreDep
from pricing_api.schemas.admin import (
    Build,
    DatasetName,
    Job,
    Projection,
    ProjectionRequest,
    Selection,
    Status,
)
from pricing_api.services.jobs import Jobs
from retrieval.projection import Unavailable, project
from retrieval.service import Library


def authenticate(
    request: Request,
    response: Response,
    settings: SettingsDep,
    store: StoreDep,
    credentials: Annotated[HTTPBasicCredentials | None, Depends(HTTPBasic(auto_error=False))],
):
    username = settings.admin_username.get_secret_value()
    encoded = settings.admin_password_hash.get_secret_value()
    if credentials and credentials.username != username:
        account = store.account(credentials.username)
        if account:
            username, encoded = account
    if (not username or not encoded) and not store.configured():
        raise HTTPException(503, "Admin access is not configured.")
    if credentials is None or not (
        compare_digest(credentials.username.encode(), username.encode())
        & verify_password(encoded, credentials.password)
    ):
        raise HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Basic"})
    if request.method in {"POST", "PUT", "DELETE", "PATCH"} and (
        request.headers.get("x-capstone-admin") != "1"
        or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
        or request.headers.get("origin", str(request.base_url).rstrip("/"))
        != str(request.base_url).rstrip("/")
    ):
        raise HTTPException(403, "Same-origin admin request required")
    response.headers["Cache-Control"] = "no-store"
    # Stable, case-sensitive ownership even on case-insensitive SQL collations.
    kind = (
        "bootstrap"
        if credentials.username == settings.admin_username.get_secret_value()
        else "account"
    )
    request.state.admin = sha256(f"{kind}:{credentials.username}".encode()).hexdigest()
    return request.state.admin


router = APIRouter(prefix="/admin", dependencies=[Depends(authenticate)])


AdminDep = Annotated[str, Depends(authenticate)]


def get_jobs(store: StoreDep):
    return Jobs(Library(), store)


JobsDep = Annotated[Jobs, Depends(get_jobs)]


@router.get("/status")
def status(dataset: DatasetName, jobs: JobsDep, settings: SettingsDep) -> Status:
    return Status(
        **jobs.library.status(dataset), limit=settings.retrieval_limit, job=jobs.latest(dataset)
    )


@router.get("/jobs/{uid}")
def job(uid: UUID, jobs: JobsDep) -> Job:
    result = jobs.read(uid)
    if not result:
        raise HTTPException(404, "Unknown job")
    return result


def start(jobs, settings, name, action, limit, admin):
    try:
        return jobs.start(name, action, settings, limit, admin)
    except Timeout as exc:
        raise HTTPException(409, "Another library task is running.") from exc
    except ValueError as exc:
        raise HTTPException(409, "Download first and check the row limit.") from exc


@router.post("/download", status_code=202)
def download(body: Selection, jobs: JobsDep, settings: SettingsDep, admin: AdminDep) -> Job:
    return start(jobs, settings, body.dataset, "download", settings.retrieval_limit, admin)


@router.post("/rebuild", status_code=202)
def rebuild(body: Build, jobs: JobsDep, settings: SettingsDep, admin: AdminDep) -> Job:
    return start(jobs, settings, body.dataset, "rebuild", body.limit, admin)


@router.post("/projection")
def projection(body: ProjectionRequest, jobs: JobsDep) -> Projection:
    # FastAPI dispatches synchronous endpoints to its worker pool.
    try:
        return Projection.model_validate(project(jobs.library, body.dataset, body.dimensions))
    except Timeout as exc:
        raise HTTPException(409, "A library operation is running. Retry shortly.") from exc
    except Unavailable as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, "Unable to project the stored index. Check its status.") from exc
