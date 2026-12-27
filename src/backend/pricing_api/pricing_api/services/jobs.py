import json
from threading import Thread
from uuid import UUID, uuid4

from filelock import Timeout

from deals.store import Store
from deals.workflows import Busy, Lease, active, snapshot
from pricing_api.schemas.admin import Job
from pricing_api.services.diagnostics import guidance
from pricing_api.services.diagnostics import record as log_event
from retrieval.service import Library


class Jobs:
    def __init__(self, library: Library, store=None):
        self.store = store or Store(library.root / "jobs.sqlite3")
        self.library = library
        self.folder = library.root / "jobs"
        self.folder.mkdir(exist_ok=True)

    def read(self, uid: UUID):
        data = snapshot(self.store, "library:lite", uid) or snapshot(
            self.store, "library:full", uid
        )
        if not data:
            # Read-only compatibility for existing local jobs.
            path = self.folder / f"{uid}.json"
            if not path.exists():
                return None
            data = json.loads(path.read_text())
        job = Job.model_validate(data)
        if job.state == "running" and not active(self.store, "library", job.id):
            fresh = snapshot(self.store, "library:" + job.dataset, uid)
            job = Job.model_validate(fresh or data)
            if job.state == "running":
                job.state = "interrupted"
                job.error = "Worker stopped. Retry the operation."
        return job

    def latest(self, name):
        data = snapshot(self.store, "library:" + name)
        if data:
            return self.read(UUID(data["id"]))
        path = self.folder / f"{name}.latest"
        return self.read(UUID(json.loads(path.read_text()))) if path.exists() else None

    def start(self, name, action, settings, limit, owner=""):
        lock = self.library.lock()
        lock.acquire()
        lease = None
        try:
            try:
                uid = str(uuid4())
                lease = Lease(self.store, "library", uid)
            except Busy as exc:
                raise Timeout("library") from exc
            if action == "rebuild":
                rows = self.library.status(name)["rows"]
                if not rows or limit > rows:
                    raise ValueError("Download the dataset and select a valid limit.")
            job = Job(
                id=uid,
                dataset=name,
                action=action,
                state="running",
                limit=limit if action == "rebuild" else None,
            )

            def persist(current):
                lease.save("library:" + name, owner, current.model_dump())

            persist(job)
            log_event(self.folder, job, "start")
            Thread(
                target=self.work,
                args=(job.model_copy(), persist, settings, limit, lock, lease),
                daemon=True,
            ).start()
            return job
        except BaseException:
            lock.release()
            if lease:
                lease.release()
            raise

    def work(self, job, persist, settings, limit, lock, lease):
        def stage(name):
            if name != job.stage:
                job.stage = name
                persist(job)
                log_event(self.folder, job, "stage")

        def progress(done, total):
            job.done, job.total = done, total
            log_event(self.folder, job, "progress")
            persist(job)

        try:
            self.library.run(
                job.dataset,
                job.action,
                limit,
                settings.retrieval_batch,
                settings.encode_batch,
                progress,
                stage=stage,
            )
            job.state = "complete"
            log_event(self.folder, job, "complete")
        except Exception as exc:  # noqa: BLE001 - redact provider messages at the worker boundary
            job.state = "failed"
            job.error = guidance(job.stage, exc)
            log_event(self.folder, job, "failed", exc)
        finally:
            try:
                persist(job)
            finally:
                lock.release()
                lease.release()
