import json
from threading import Thread
from uuid import UUID, uuid4

from filelock import Timeout

from pricing_api.schemas.admin import Job
from pricing_api.services.diagnostics import guidance
from pricing_api.services.diagnostics import record as log_event
from retrieval.repository import save
from retrieval.service import Library


class Jobs:
    def __init__(self, library: Library):
        self.library = library
        self.folder = library.root / "jobs"
        self.folder.mkdir(exist_ok=True)

    def read(self, uid: UUID):
        path = self.folder / f"{uid}.json"
        if not path.exists():
            return None
        job = Job.model_validate_json(path.read_text())
        if job.state == "running":
            try:
                with self.library.lock():
                    job = Job.model_validate_json(path.read_text())
                    if job.state == "running":
                        job.state = "interrupted"
                        job.error = "Worker stopped. Retry the operation."
                        save(path, job.model_dump())
                        log_event(self.folder, job, "interrupted")
            except Timeout:
                pass
        return job

    def latest(self, name):
        path = self.folder / f"{name}.latest"
        return self.read(UUID(json.loads(path.read_text()))) if path.exists() else None

    def start(self, name, action, settings, limit):
        lock = self.library.lock()
        lock.acquire()
        try:
            # Under the exclusive lock any previous running record lost its worker.
            for dataset in ("lite", "full"):
                pointer = self.folder / f"{dataset}.latest"
                if pointer.exists():
                    previous = self.folder / (str(UUID(json.loads(pointer.read_text()))) + ".json")
                    record = Job.model_validate_json(previous.read_text())
                    if record.state == "running":
                        record.state = "interrupted"
                        record.error = "Worker stopped. Retry the operation."
                        save(previous, record.model_dump())
                        log_event(self.folder, record, "interrupted")
            if action == "rebuild":
                rows = self.library.status(name)["rows"]
                if not rows or limit > rows:
                    raise ValueError("Download the dataset and select a valid limit.")
            job = Job(
                id=str(uuid4()),
                dataset=name,
                action=action,
                state="running",
                limit=limit if action == "rebuild" else None,
            )
            path = self.folder / f"{job.id}.json"
            save(path, job.model_dump())
            save(self.folder / f"{name}.latest", job.id)
            log_event(self.folder, job, "start")
            Thread(
                target=self.work, args=(job.model_copy(), path, settings, limit, lock), daemon=True
            ).start()
            return job
        except BaseException:
            lock.release()
            raise

    def work(self, job, path, settings, limit, lock):
        def stage(name):
            if name != job.stage:
                job.stage = name
                save(path, job.model_dump())
                log_event(self.folder, job, "stage")

        def progress(done, total):
            job.done, job.total = done, total
            log_event(self.folder, job, "progress")
            save(path, job.model_dump())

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
                save(path, job.model_dump())
            finally:
                lock.release()
