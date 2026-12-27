"""Optional run-local observer. No prompts, credentials or provider responses."""

from contextvars import ContextVar

observer = ContextVar("planner_progress", default=None)


def report(agent, detail, state="active"):
    callback = observer.get()
    if callback:
        callback(agent, detail, state)
