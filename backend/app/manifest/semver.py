"""Strict MAJOR.MINOR.PATCH parsing. Pre-release tags are refused in v1 to keep ordering unambiguous."""

import re

_SEMVER = re.compile(r"^(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})$")


def safe_parse(version: object) -> tuple[int, int, int] | None:
    if not isinstance(version, str):
        return None
    match = _SEMVER.match(version)
    if match is None:
        return None
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def parse(version: str) -> tuple[int, int, int]:
    parsed = safe_parse(version)
    if parsed is None:
        raise ValueError(f"not a MAJOR.MINOR.PATCH version: {version!r}")
    return parsed
