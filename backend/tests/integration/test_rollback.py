import asyncio

import pytest

from tests.conftest import KEY_OPERATOR, KEY_OTHER_OPERATOR, KEY_READER
from tests.integration.test_api import hdr, move, release_to_approved, state_of

pytestmark = pytest.mark.db
NAME = "rollback-agent"


async def test_revision_rejects_stale_rollback_even_when_active_version_returns_to_same_value(client):
    await published_pair(client)
    assert (await rollback(client)).status_code == 200
    await release_to_approved(client, NAME, "1.2.0")
    assert (await move(client, KEY_OPERATOR, NAME, "1.2.0", "published")).status_code == 200
    returned = await rollback(
        client, key="return-to-same-version", target_version="1.1.0",
        expected_active_version="1.2.0", expected_revision=4,
    )
    assert returned.status_code == 200 and returned.json()["revision"] == 5
    stale = await rollback(client, key="stale-aba-request")
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "active_release_changed"


async def published_pair(client):
    for version in ("1.0.0", "1.1.0"):
        await release_to_approved(client, NAME, version)
        assert (await move(client, KEY_OPERATOR, NAME, version, "published")).status_code == 200


async def rollback(client, key="rollback-key-001", **changes):
    return await client.post(
        f"/api/v1/registry/agents/{NAME}/rollback",
        headers=hdr(KEY_OPERATOR, key),
        json={
            "target_version": "1.0.0",
            "expected_active_version": "1.1.0",
            "expected_revision": 2,
            "reason": "Contain release regression",
            **changes,
        },
    )


async def test_rollback_atomically_selects_previous_hash_and_preserves_immutable_versions(client):
    await published_pair(client)
    before = [await state_of(client, KEY_READER, NAME, version) for version in ("1.0.0", "1.1.0")]
    response = await rollback(client)
    assert response.status_code == 200, response.text
    active = response.json()
    assert active["version"] == "1.0.0" and active["revision"] == 3
    assert active["manifest_hash"] == before[0]["manifest_hash"]
    after = [await state_of(client, KEY_READER, NAME, version) for version in ("1.0.0", "1.1.0")]
    assert after == before
    events = (await client.get(f"/api/v1/registry/agents/{NAME}/release-events", headers=hdr(KEY_READER))).json()
    assert events[0]["operation"] == "rollback" and events[0]["outcome"] == "applied"
    assert events[0]["from_manifest_hash"] == before[1]["manifest_hash"]
    assert events[0]["manifest_hash"] == before[0]["manifest_hash"]
    assert events[0]["from_version"] == "1.1.0" and events[0]["to_version"] == "1.0.0"
    assert events[0]["reason"] == "Contain release regression" and events[0]["actor"] == "ops-operator"
    assert events[0]["request_id"]


async def test_concurrent_identical_rollback_replays_once_and_changed_body_conflicts(client):
    await published_pair(client)
    responses = await asyncio.gather(*(rollback(client) for _ in range(4)))
    assert all(response.status_code == 200 for response in responses)
    assert all(response.json()["revision"] == 3 for response in responses)
    assert (await rollback(client, reason="A different reason")).status_code == 409
    events = (await client.get(f"/api/v1/registry/agents/{NAME}/release-events", headers=hdr(KEY_READER))).json()
    assert sum(event["operation"] == "rollback" and event["outcome"] == "applied" for event in events) == 1


async def test_stale_rollback_and_deprecated_target_never_change_active_release(client):
    await release_to_approved(client, NAME, "0.9.0")
    await published_pair(client)
    active_path = f"/api/v1/registry/agents/{NAME}/active-release"
    before = (await client.get(active_path, headers=hdr(KEY_READER))).json()
    refused = await rollback(client, key="unpublished-rollback-key", target_version="0.9.0")
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "invalid_rollback_target"
    assert (await client.get(active_path, headers=hdr(KEY_READER))).json() == before
    assert (await state_of(client, KEY_READER, NAME, "0.9.0"))["state"] == "approved"
    assert (await rollback(client, expected_revision=1)).status_code == 409
    assert (
        await move(client, KEY_OPERATOR, NAME, "1.0.0", "deprecated", reason="Unsafe old release")
    ).status_code == 200
    assert (await rollback(client, key="another-rollback-key")).status_code == 422
    active = (await client.get(f"/api/v1/registry/agents/{NAME}/active-release", headers=hdr(KEY_READER))).json()
    assert active["version"] == "1.1.0" and active["revision"] == 2
    await move(client, KEY_OPERATOR, NAME, "1.1.0", "deprecated", reason="Withdraw current release")
    active = (await client.get(f"/api/v1/registry/agents/{NAME}/active-release", headers=hdr(KEY_READER))).json()
    assert active["version"] is None and active["revision"] == 3


async def test_rollback_enforces_role_tenant_header_and_strict_request_contract(client):
    await published_pair(client)
    endpoint = f"/api/v1/registry/agents/{NAME}/rollback"
    body = {
        "target_version": "1.0.0",
        "expected_active_version": "1.1.0",
        "expected_revision": 2,
        "reason": "Contain release regression",
    }
    assert (await client.post(endpoint, headers=hdr(KEY_READER, "role-test-001"), json=body)).status_code == 403
    assert (
        await client.post(endpoint, headers=hdr(KEY_OTHER_OPERATOR, "foreign-test-001"), json=body)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/registry/agents/{NAME}/release-events", headers=hdr(KEY_OTHER_OPERATOR))
    ).status_code == 404
    assert (await client.post(endpoint, headers=hdr(KEY_OPERATOR), json=body)).status_code == 422
    for invalid in ({"expected_revision": True}, {"reason": "x"}, {"target_version": "bad"}, {"role": "operator"}):
        assert (await rollback(client, **invalid)).status_code == 422
