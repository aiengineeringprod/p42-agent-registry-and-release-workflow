"""Field-level diff between two manifests.

Objects are compared key by key. Lists are compared as collections: an element present on one side only
is reported as added ([+]) or removed ([-]). A list with the same elements in a different order is reported
as reordered, because the order of a list is part of what is approved.
"""

from .canonical import canonical_json


def diff_manifests(base: dict, target: dict) -> list[dict]:
    changes: list[dict] = []
    _walk("", base, target, changes)
    return changes


def _walk(path: str, before: object, after: object, out: list[dict]) -> None:
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            child = f"{path}.{key}" if path else key
            if key not in before:
                out.append({"path": child, "change": "added", "before": None, "after": after[key]})
            elif key not in after:
                out.append({"path": child, "change": "removed", "before": before[key], "after": None})
            else:
                _walk(child, before[key], after[key], out)
        return
    if isinstance(before, list) and isinstance(after, list):
        if before == after:
            return
        left = {canonical_json(item): item for item in before}
        right = {canonical_json(item): item for item in after}
        for key in sorted(set(right) - set(left)):
            out.append({"path": f"{path}[+]", "change": "added", "before": None, "after": right[key]})
        for key in sorted(set(left) - set(right)):
            out.append({"path": f"{path}[-]", "change": "removed", "before": left[key], "after": None})
        if set(left) == set(right):
            out.append({"path": path, "change": "reordered", "before": before, "after": after})
        return
    if before != after:
        out.append({"path": path, "change": "changed", "before": before, "after": after})
