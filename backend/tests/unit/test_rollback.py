from datetime import UTC, datetime

import pytest

from app.contracts import DomainError
from app.db import AgentVersionRow
from app.manifest.canonical import manifest_hash
from app.releases import validate_target
from tests.support import base_manifest


def target(**changes):
    manifest = base_manifest(version="1.0.0")
    digest = manifest_hash(manifest)
    return AgentVersionRow(
        **{
            "version": "1.0.0",
            "manifest": manifest,
            "state": "published",
            "manifest_hash": digest,
            "approved_hash": digest,
            "approved_by": "reviewer",
            "published_at": datetime.now(UTC),
            **changes,
        }
    )


def test_rollback_accepts_earlier_unchanged_approved_published_catalog_entry():
    row = target()
    validate_target("1.1.0", row, row.manifest_hash)


@pytest.mark.parametrize(
    "changes",
    [
        {"state": "approved"},
        {"state": "deprecated"},
        {"approved_hash": "f" * 64},
        {"manifest_hash": "f" * 64},
        {"approved_by": None},
        {"published_at": None},
    ],
)
def test_rollback_rejects_unapproved_unpublished_deprecated_or_changed_targets(changes):
    row = target(**changes)
    with pytest.raises(DomainError) as error:
        validate_target("1.1.0", row, row.manifest_hash)
    assert error.value.code == "invalid_rollback_target"


@pytest.mark.parametrize("current", ["1.0.0", "0.9.0"])
def test_rollback_cannot_select_same_or_forward_version_or_unregistered_hash(current):
    row = target()
    with pytest.raises(DomainError):
        validate_target(current, row, row.manifest_hash)
    with pytest.raises(DomainError):
        validate_target("1.1.0", row, None)
