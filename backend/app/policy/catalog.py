"""Platform scope catalog loader. Unknown scopes are denied by default."""

import json
from functools import lru_cache
from importlib.resources import files


@lru_cache(maxsize=1)
def scope_catalog() -> dict[str, bool]:
    """Map each known scope to whether it is a write-class scope."""
    data = json.loads(files("app").joinpath("policy/scope_catalog.json").read_text(encoding="utf-8"))
    return {name: bool(spec["write"]) for name, spec in data["scopes"].items()}


def is_known(scope: str) -> bool:
    return scope in scope_catalog()


def is_write(scope: str) -> bool:
    return scope_catalog().get(scope, False)
