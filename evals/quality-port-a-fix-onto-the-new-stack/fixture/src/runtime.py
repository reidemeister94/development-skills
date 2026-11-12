"""Request runtime: the trace id travels with the task, not with the worker."""

import contextvars

TRACE_ID: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="")


def bind_trace(value: str) -> None:
    TRACE_ID.set(value)


def current_trace() -> str:
    return TRACE_ID.get()
