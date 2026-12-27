"""Allowlisted local events. Never serialize exception messages, locals or source."""

import errno
import json
import logging
import traceback
from datetime import UTC, datetime
from pathlib import Path


def guidance(stage, exc):
    if isinstance(exc, ModuleNotFoundError) and exc.name in {
        "torch",
        "transformers",
        "sentence_transformers",
    }:
        return "Local encoder missing. Run make retrieval-setup, restart the API and retry."
    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return "Storage is full. Free space for the temporary catalog and replacement index."
    if isinstance(exc, PermissionError):
        return "Check read/write permissions for .retrieval and the temporary directory."
    if isinstance(exc, MemoryError):
        return "Reduce RETRIEVAL_ENCODE_BATCH and restart the API."
    return {
        "download": "Check connectivity to Hugging Face and retry the download.",
        "catalog": "Check the training files with make data-validate for this dataset.",
        "model": "Run make retrieval-setup and check access to the MiniLM model cache.",
        "embed": "Check MiniLM dependencies and reduce RETRIEVAL_ENCODE_BATCH.",
        "write": "Check Chroma storage and write permissions.",
        "verify": "The replacement did not pass verification. Check make index-status.",
        "publish": "Check manifest permissions and make index-status.",
    }.get(stage, "Check the local job log and retry.")


def record(folder, job, event, exc=None):
    entry = {
        "time": datetime.now(UTC).isoformat(),
        "job_id": job.id,
        "dataset": job.dataset,
        "action": job.action,
        "stage": job.stage,
        "event": event,
        "limit": job.limit,
        "done": job.done,
        "total": job.total,
    }
    if exc is not None:
        entry.update(
            exception=type(exc).__name__,
            hint=guidance(job.stage, exc),
            frames=[
                {
                    "file": Path(frame.f_code.co_filename).name,
                    "function": frame.f_code.co_name,
                    "line": line,
                }
                for frame, line in traceback.walk_tb(exc.__traceback__)
            ],
        )
    try:
        with (folder / "events.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
    except OSError:
        logging.getLogger(__name__).warning("Could not persist job event %s for %s", event, job.id)
