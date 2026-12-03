"""Unit tests for the release state machine and its gate checks. Illegal transitions are the focus."""

import copy
import itertools

import pytest

from app.lifecycle import machine
from app.lifecycle.checks import four_eyes, hash_unchanged, reason_present
from app.lifecycle.types import TransitionContext
from app.manifest.canonical import manifest_hash
from app.validation.types import RuleContext
from tests.support import base_manifest

STATES = ("draft", "review", "approved", "published", "deprecated")
LEGAL = {("draft", "review"), ("review", "draft"), ("review", "approved"),
         ("approved", "published"), ("published", "deprecated")}


def tctx(manifest=None, actor="rey", submitted_by="ana", reason=None, approved_hash=None):
    manifest = manifest or base_manifest()
    return TransitionContext(
        manifest=manifest,
        rule_ctx=RuleContext(name_in_path=manifest["name"], prior_versions=(), baseline=None),
        actor=actor, submitted_by=submitted_by, reason=reason,
        current_hash=manifest_hash(manifest), approved_hash=approved_hash,
    )


def test_exactly_five_transitions_exist():
    assert set(machine.TRANSITIONS) == LEGAL


@pytest.mark.parametrize("pair", [p for p in itertools.product(STATES, STATES) if p not in LEGAL])
def test_every_other_pair_is_illegal(pair):
    assert machine.find(*pair) is None


def test_published_cannot_go_back_to_draft_and_deprecated_is_terminal():
    assert machine.find("published", "draft") is None
    assert machine.allowed_from("deprecated") == []


def test_draft_cannot_skip_review_or_publish_directly():
    assert machine.find("draft", "approved") is None
    assert machine.find("draft", "published") is None


def test_allowed_transitions_from_each_state():
    assert machine.allowed_from("draft") == ["review"]
    assert sorted(machine.allowed_from("review")) == ["approved", "draft"]
    assert machine.allowed_from("approved") == ["published"]
    assert machine.allowed_from("published") == ["deprecated"]


def test_each_transition_names_one_role():
    roles = {(m.FROM, m.TO): m.ROLE for m in machine.MODULES}
    assert roles == {
        ("draft", "review"): "author", ("review", "draft"): "reviewer", ("review", "approved"): "reviewer",
        ("approved", "published"): "operator", ("published", "deprecated"): "operator",
    }


def test_only_publish_calls_the_catalog():
    assert [m.NAME for m in machine.MODULES if m.REQUIRES_CATALOG] == ["publish"]


def test_four_eyes_refuses_self_approval_and_accepts_a_different_reviewer():
    assert four_eyes.check(tctx(actor="ana", submitted_by="ana")).passed is False
    assert four_eyes.check(tctx(actor="rey", submitted_by="ana")).passed is True


def test_hash_unchanged_refuses_a_manifest_edited_after_approval():
    manifest = base_manifest()
    approved = manifest_hash(manifest)
    assert hash_unchanged.check(tctx(manifest, approved_hash=approved)).passed is True
    edited = copy.deepcopy(manifest)
    edited["budget"]["max_tool_calls"] = 99
    assert hash_unchanged.check(tctx(edited, approved_hash=approved)).passed is False


def test_hash_unchanged_refuses_when_nothing_was_approved():
    assert hash_unchanged.check(tctx(approved_hash=None)).passed is False


@pytest.mark.parametrize("reason, passes", [(None, False), ("", False), ("   ", False), ("Missing a rollback plan", True)])
def test_reason_present_boundaries(reason, passes):
    assert reason_present.check(tctx(reason=reason)).passed is passes


def test_approve_gate_fails_when_the_approver_submitted_the_version():
    module = machine.find("review", "approved")
    checks = module.gate(tctx(actor="ana", submitted_by="ana"))
    assert [c.check for c in checks if not c.passed] == ["four_eyes"]


def test_publish_gate_recheck_is_limited_to_schema_and_version():
    module = machine.find("approved", "published")
    manifest = base_manifest()
    checks = module.gate(tctx(manifest, approved_hash=manifest_hash(manifest)))
    assert [c.check for c in checks] == ["r01_schema", "r03_version_increments", "hash_unchanged"]
    assert all(c.passed for c in checks)


def test_return_and_deprecate_gates_require_a_reason():
    for pair in (("review", "draft"), ("published", "deprecated")):
        module = machine.find(*pair)
        assert [c.check for c in module.gate(tctx(reason=None)) if not c.passed] == ["reason_present"]
