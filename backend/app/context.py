"""Request-scoped context: the request ID travels with audit events and log lines."""

from contextvars import ContextVar

_request_id: ContextVar[str] = ContextVar("request_id", default="")
_purpose: ContextVar[str] = ContextVar("purpose", default="")


def set_request_id(value: str) -> None:
    _request_id.set(value)


def current_request_id() -> str:
    return _request_id.get()


def set_purpose(value: str) -> None:
    _purpose.set(value)


def current_purpose() -> str:
    return _purpose.get()
