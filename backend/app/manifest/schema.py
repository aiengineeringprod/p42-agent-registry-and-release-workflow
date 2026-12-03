"""Loads the v1 manifest JSON Schema and reports violations as readable paths."""

import json
from functools import lru_cache
from importlib.resources import files

from jsonschema import Draft202012Validator


@lru_cache(maxsize=1)
def load_schema() -> dict:
    text = files("app").joinpath("schemas/agent_manifest.schema.json").read_text(encoding="utf-8")
    return json.loads(text)


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    Draft202012Validator.check_schema(load_schema())
    return Draft202012Validator(load_schema())


def validate_against_schema(document: object) -> list[str]:
    """Return up to five human-readable violations. An empty list means the document is valid."""
    errors = sorted(_validator().iter_errors(document), key=lambda e: [str(p) for p in e.absolute_path])
    out = []
    for error in errors[:5]:
        location = "/".join(str(part) for part in error.absolute_path) or "<root>"
        out.append(f"{location}: {error.message}")
    return out
