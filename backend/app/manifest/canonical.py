"""Canonical JSON and manifest hashes.

The hash is SHA-256 over canonical JSON: sorted keys, no insignificant whitespace, UTF-8. Two manifests
with the same content hash identically regardless of key order or formatting. Lists keep their order,
because order is part of what gets approved.
"""

import hashlib
import json


def canonical_json(document: object) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def manifest_hash(document: object) -> str:
    return hashlib.sha256(canonical_json(document).encode("utf-8")).hexdigest()
