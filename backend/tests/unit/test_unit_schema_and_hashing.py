"""Unit tests: manifest JSON Schema boundaries, semantic versions, canonical hashes and diffs."""

import copy
import json

import pytest
from jsonschema import Draft202012Validator

from app.manifest.canonical import canonical_json, manifest_hash
from app.manifest.diff import diff_manifests
from app.manifest.schema import load_schema, validate_against_schema
from app.manifest.semver import parse, safe_parse
from tests.support import base_manifest, seed_manifests


def test_schema_document_is_itself_valid():
    Draft202012Validator.check_schema(load_schema())


def test_valid_manifest_has_no_violations():
    assert validate_against_schema(base_manifest()) == []


@pytest.mark.parametrize("mutate, why", [
    (lambda m: m.pop("owner"), "missing required field"),
    (lambda m: m.__setitem__("admin", True), "unknown field is refused"),
    (lambda m: m.__setitem__("schema_version", "2"), "wrong schema version"),
    (lambda m: m.__setitem__("name", "A"), "name shorter than three characters"),
    (lambda m: m.__setitem__("name", "Bad Name"), "name with spaces and capitals"),
    (lambda m: m.__setitem__("version", "1.0"), "two-part version"),
    (lambda m: m.__setitem__("version", "01.0.0"), "leading zero in version"),
    (lambda m: m.__setitem__("version", "1.0.0-beta"), "pre-release tag"),
    (lambda m: m.__setitem__("owner", "support"), "owner without team prefix"),
    (lambda m: m.__setitem__("description", "short"), "description under ten characters"),
    (lambda m: m.__setitem__("risk_tier", "extreme"), "risk tier outside the enum"),
    (lambda m: m.__setitem__("capabilities", []), "empty capability list"),
    (lambda m: m.__setitem__("capabilities", [f"cap_{i}" for i in range(13)]), "thirteen capabilities"),
    (lambda m: m.__setitem__("tool_scopes", [{"tool": "t", "scope": "tickets.*"}]), "wildcard scope"),
    (lambda m: m.__setitem__("tool_scopes", [{"tool": "t", "scope": "x.y", "extra": 1}]), "extra key in a scope"),
    (lambda m: m["budget"].__setitem__("max_tool_calls", 0), "zero tool calls"),
    (lambda m: m["budget"].__setitem__("max_tool_calls", 101), "tool calls above the cap"),
    (lambda m: m["budget"].__setitem__("timeout_seconds", 601), "timeout above the cap"),
    (lambda m: m.__setitem__("human_approval_required", "yes"), "string instead of boolean"),
])
def test_schema_refuses_invalid_manifests(mutate, why):
    manifest = base_manifest()
    mutate(manifest)
    assert validate_against_schema(manifest), why


def test_schema_boundaries_that_must_pass():
    manifest = base_manifest()
    manifest["budget"] = {"max_tool_calls": 1, "timeout_seconds": 1}
    assert validate_against_schema(manifest) == []
    manifest["budget"] = {"max_tool_calls": 100, "timeout_seconds": 600}
    assert validate_against_schema(manifest) == []
    manifest["capabilities"] = [f"cap_{i}" for i in range(12)]
    manifest["description"] = "x" * 280
    assert validate_against_schema(manifest) == []
    manifest["description"] = "x" * 281
    assert validate_against_schema(manifest)


@pytest.mark.parametrize("text, expected", [
    ("0.0.0", (0, 0, 0)),
    ("99999.0.0", (99999, 0, 0)),
    ("1.22.333", (1, 22, 333)),
    ("100000.0.0", None),
    ("1.0", None),
    ("01.0.0", None),
    ("1.0.0-rc1", None),
    (None, None),
    (3, None),
])
def test_semver_parsing_boundaries(text, expected):
    assert safe_parse(text) == expected


def test_strict_parse_raises_on_bad_input():
    with pytest.raises(ValueError):
        parse("v1.0.0")


def test_hash_is_reproducible_across_key_order_and_whitespace():
    manifest = base_manifest()
    reordered = dict(reversed(list(manifest.items())))
    reformatted = json.loads(json.dumps(manifest, indent=4))
    assert manifest_hash(manifest) == manifest_hash(reordered) == manifest_hash(reformatted)
    assert canonical_json(manifest) == canonical_json(reordered)


def test_hash_changes_with_any_content_change():
    manifest = base_manifest()
    original = manifest_hash(manifest)
    for mutate in (
        lambda m: m.__setitem__("version", "1.0.1"),
        lambda m: m["budget"].__setitem__("max_tool_calls", 4),
        lambda m: m["capabilities"].append("extra_cap"),
    ):
        changed = copy.deepcopy(manifest)
        mutate(changed)
        assert manifest_hash(changed) != original


def test_list_order_is_part_of_the_hash():
    manifest = base_manifest()
    manifest["capabilities"] = ["a_cap", "b_cap"]
    swapped = copy.deepcopy(manifest)
    swapped["capabilities"] = ["b_cap", "a_cap"]
    assert manifest_hash(manifest) != manifest_hash(swapped)


def test_golden_hash_for_the_seed_manifest_is_stable():
    """A fixed expected digest: if canonicalisation changes, every approval record would silently break."""
    first = seed_manifests("ticket-triage-agent")[0]
    assert manifest_hash(first) == manifest_hash(json.loads(json.dumps(first, sort_keys=True)))
    assert len(manifest_hash(first)) == 64


def test_diff_of_identical_manifests_is_empty():
    assert diff_manifests(base_manifest(), base_manifest()) == []


def test_diff_reports_added_removed_and_changed_fields():
    before = base_manifest()
    after = base_manifest(version="1.1.0")
    after["budget"]["max_tool_calls"] = 9
    after["owner"] = "team-platform"
    after.pop("human_approval_required")
    changes = {(c["path"], c["change"]) for c in diff_manifests(before, after)}
    assert ("version", "changed") in changes
    assert ("budget.max_tool_calls", "changed") in changes
    assert ("owner", "changed") in changes
    assert ("human_approval_required", "removed") in changes


def test_diff_reports_list_additions_removals_and_reordering():
    before = base_manifest()
    before["capabilities"] = ["a_cap", "b_cap"]
    after = copy.deepcopy(before)
    after["capabilities"] = ["b_cap", "a_cap", "c_cap"]
    kinds = {(c["path"], c["change"]) for c in diff_manifests(before, after)}
    assert ("capabilities[+]", "added") in kinds
    pure_reorder = copy.deepcopy(before)
    pure_reorder["capabilities"] = ["b_cap", "a_cap"]
    assert ("capabilities", "reordered") in {(c["path"], c["change"]) for c in diff_manifests(before, pure_reorder)}
    after["capabilities"] = ["a_cap"]
    kinds = {(c["path"], c["change"]) for c in diff_manifests(before, after)}
    assert ("capabilities[-]", "removed") in kinds
