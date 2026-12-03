"""API contract tests against PostgreSQL: the release workflow, authorization, idempotency and operations.

Requires TEST_DATABASE_URL (a database whose name contains p42_test). Skipped otherwise.
"""

import pytest

from tests.conftest import (
    KEY_ALICE_AUTHOR,
    KEY_ALICE_REVIEWER,
    KEY_AUTHOR,
    KEY_OPERATOR,
    KEY_READER,
    KEY_REVIEWER,
    running_app,
)
from tests.support import base_manifest, fixture_manifest, headers, idem

pytestmark = pytest.mark.db
NAME = "docs-helper"


def hdr(key: str, idem_key: str | None = None) -> dict[str, str]:
    return headers(key, **({"Idempotency-Key": idem_key} if idem_key else {}))


async def create_draft(client, key, manifest, idem_key=None):
    return await client.post(f"/api/v1/registry/agents/{manifest['name']}/versions", json=manifest,
                             headers=hdr(key, idem_key))


async def move(client, key, name, version, to_state, reason=None, idem_key=None):
    body = {"to_state": to_state}
    if reason is not None:
        body["reason"] = reason
    return await client.post(f"/api/v1/registry/agents/{name}/versions/{version}/transitions",
                             json=body, headers=hdr(key, idem_key))


async def state_of(client, key, name, version):
    response = await client.get(f"/api/v1/registry/agents/{name}/versions/{version}", headers=hdr(key))
    return response.json()


async def release_to_approved(client, name=NAME, version="1.0.0"):
    manifest = base_manifest(name=name, version=version)
    assert (await create_draft(client, KEY_AUTHOR, manifest)).status_code == 201
    assert (await move(client, KEY_AUTHOR, name, version, "review")).status_code == 200
    assert (await move(client, KEY_REVIEWER, name, version, "approved")).status_code == 200


# ---------------------------------------------------------------- operations and documentation

async def test_health_endpoints_report_ok(client):
    assert (await client.get("/health/live")).json()["status"] == "ok"
    ready = await client.get("/health/ready")
    assert ready.status_code == 200 and ready.json()["database"] == "ok"


def create_draft_op(spec):
    return spec["paths"]["/api/v1/registry/agents/{name}/versions"]["post"]


async def test_openapi_documents_every_operation_with_summaries_tags_and_examples(client):
    spec = (await client.get("/openapi.json")).json()
    assert spec["info"]["title"].startswith("P42")
    operations = [(method, op) for methods in spec["paths"].values() for method, op in methods.items()]
    assert len(operations) >= 15
    for method, op in operations:
        assert op.get("summary"), f"{method} lacks a summary"
        assert op.get("tags"), f"{method} lacks tags"
    transitions = spec["paths"]["/api/v1/registry/agents/{name}/versions/{version}/transitions"]["post"]
    assert spec["components"]["schemas"]["TransitionRequest"]["examples"]
    assert "Idempotency-Key" in str(transitions["parameters"])
    assert "requestBody" in create_draft_op(spec)


async def test_missing_or_wrong_key_is_401_with_error_envelope(client):
    for request_headers in ({}, {"X-API-Key": "not-a-real-key-000000000000000"}):
        response = await client.get("/api/v1/registry/agents", headers=request_headers)
        assert response.status_code == 401
        body = response.json()
        assert body["error"]["code"] == "authentication_required"
        assert body["request_id"]


async def test_me_reports_tenant_role_and_the_transitions_the_role_may_request(client):
    body = (await client.get("/api/v1/me", headers=hdr(KEY_REVIEWER))).json()
    assert body == {"tenant_id": "acme", "caller_id": "rey-reviewer", "role": "reviewer",
                    "may": ["return_for_changes", "approve"]}


async def test_request_id_is_echoed_and_present_in_errors(client):
    response = await client.get("/api/v1/registry/agents", headers={"X-Request-ID": "trace-abc-123"})
    assert response.headers["X-Request-ID"] == "trace-abc-123"
    missing = await client.get("/api/v1/registry/agents/unknown-agent/versions", headers=hdr(KEY_READER))
    assert missing.status_code == 404
    assert missing.json()["request_id"]


# ---------------------------------------------------------------- drafts and validation

async def test_reader_cannot_create_a_draft_and_author_can(client):
    refused = await create_draft(client, KEY_READER, base_manifest())
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "forbidden_role"
    created = await create_draft(client, KEY_AUTHOR, base_manifest())
    assert created.status_code == 201
    assert created.json()["state"] == "draft" and len(created.json()["manifest_hash"]) == 64


async def test_duplicate_version_is_a_conflict(client):
    await create_draft(client, KEY_AUTHOR, base_manifest())
    again = await create_draft(client, KEY_AUTHOR, base_manifest())
    assert again.status_code == 409 and again.json()["error"]["code"] == "version_conflict"


async def test_schema_violation_on_draft_returns_checks(client):
    manifest = base_manifest()
    manifest["unexpected_field"] = True
    response = await create_draft(client, KEY_AUTHOR, manifest)
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    failed = [c["check"] for c in body["details"]["checks"] if not c["passed"] and not c["detail"].startswith("not evaluated")]
    assert failed == ["r01_schema"]


async def test_manifest_filed_under_another_agent_is_refused(client):
    response = await client.post("/api/v1/registry/agents/other-agent/versions", json=base_manifest(),
                                 headers=hdr(KEY_AUTHOR))
    assert response.status_code == 422
    failed = [c["check"] for c in response.json()["error"]["details"]["checks"] if not c["passed"] and not c["detail"].startswith("not evaluated")]
    assert failed == ["r02_name_matches_path"]


async def test_validate_endpoint_reports_each_rule_without_storing(client):
    response = await client.post("/api/v1/registry/validate", json=fixture_manifest("breaks-high-risk-approval"),
                                 headers=hdr(KEY_READER))
    body = response.json()
    assert body["valid"] is False
    assert [c["check"] for c in body["checks"] if not c["passed"]] == ["r07_high_risk_human_approval"]
    assert (await client.get("/api/v1/registry/agents", headers=hdr(KEY_READER))).json() == []


async def test_invalid_path_pattern_is_a_validation_error(client):
    response = await client.get("/api/v1/registry/agents/Bad_Name/versions", headers=hdr(KEY_READER))
    assert response.status_code == 422 and response.json()["error"]["code"] == "validation_error"


# ---------------------------------------------------------------- release workflow

async def test_full_release_path_draft_to_deprecated(client):
    await release_to_approved(client)
    published = await move(client, KEY_OPERATOR, NAME, "1.0.0", "published")
    assert published.status_code == 200 and published.json()["outcome"] == "applied"
    detail = await state_of(client, KEY_READER, NAME, "1.0.0")
    assert detail["state"] == "published"
    assert detail["catalog"] == {"status": "registered", "attempts": 1, "registered_hash": detail["manifest_hash"]}
    deprecated = await move(client, KEY_OPERATOR, NAME, "1.0.0", "deprecated", reason="Superseded by 1.1.0")
    assert deprecated.status_code == 200
    assert (await state_of(client, KEY_READER, NAME, "1.0.0"))["state"] == "deprecated"


async def test_illegal_transition_is_refused_and_audited(client):
    await create_draft(client, KEY_AUTHOR, base_manifest())
    response = await move(client, KEY_OPERATOR, NAME, "1.0.0", "published")
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "illegal_transition" and error["details"]["allowed"] == ["review"]
    audit = (await client.get(f"/api/v1/audit/events?agent={NAME}", headers=hdr(KEY_READER))).json()
    assert audit[0]["outcome"] == "illegal_transition" and audit[0]["to_state"] == "published"


async def test_wrong_role_for_a_legal_transition_is_forbidden(client):
    await create_draft(client, KEY_AUTHOR, base_manifest())
    await move(client, KEY_AUTHOR, NAME, "1.0.0", "review")
    response = await move(client, KEY_AUTHOR, NAME, "1.0.0", "approved")
    assert response.status_code == 403 and response.json()["error"]["code"] == "forbidden_role"
    assert (await state_of(client, KEY_READER, NAME, "1.0.0"))["state"] == "review"


async def test_four_eyes_blocks_the_submitter_from_approving(client):
    await create_draft(client, KEY_ALICE_AUTHOR, base_manifest())
    await move(client, KEY_ALICE_AUTHOR, NAME, "1.0.0", "review")
    response = await move(client, KEY_ALICE_REVIEWER, NAME, "1.0.0", "approved")
    assert response.status_code == 422
    failed = [c["check"] for c in response.json()["error"]["details"]["checks"] if not c["passed"]]
    assert failed == ["four_eyes"]


async def test_gate_failure_keeps_the_state_and_names_the_rule(client):
    manifest = fixture_manifest("breaks-high-risk-approval")
    manifest["name"] = NAME
    await create_draft(client, KEY_AUTHOR, manifest)
    response = await move(client, KEY_AUTHOR, NAME, manifest["version"], "review")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "gate_failed"
    failed = [c["check"] for c in response.json()["error"]["details"]["checks"] if not c["passed"]]
    assert failed == ["r07_high_risk_human_approval"]
    assert (await state_of(client, KEY_READER, NAME, manifest["version"]))["state"] == "draft"


async def test_return_for_changes_requires_a_reason(client):
    await release_to_approved(client)
    await create_draft(client, KEY_AUTHOR, base_manifest(version="1.1.0"))
    await move(client, KEY_AUTHOR, NAME, "1.1.0", "review")
    refused = await move(client, KEY_REVIEWER, NAME, "1.1.0", "draft")
    assert refused.status_code == 422
    assert [c["check"] for c in refused.json()["error"]["details"]["checks"] if not c["passed"]] == ["reason_present"]
    accepted = await move(client, KEY_REVIEWER, NAME, "1.1.0", "draft", reason="Describe the rollback plan")
    assert accepted.status_code == 200


async def test_transition_replay_with_the_same_key_returns_the_stored_result(client):
    await create_draft(client, KEY_AUTHOR, base_manifest())
    key = idem()
    first = await move(client, KEY_AUTHOR, NAME, "1.0.0", "review", idem_key=key)
    replay = await move(client, KEY_AUTHOR, NAME, "1.0.0", "review", idem_key=key)
    assert first.status_code == 200 and replay.json() == first.json()


async def test_draft_replay_creates_one_version_and_reused_key_with_new_body_conflicts(client):
    key = idem()
    manifest = base_manifest()
    first = await create_draft(client, KEY_AUTHOR, manifest, idem_key=key)
    replay = await create_draft(client, KEY_AUTHOR, manifest, idem_key=key)
    assert first.status_code == 201 and replay.status_code == 201 and replay.json() == first.json()
    versions = (await client.get(f"/api/v1/registry/agents/{NAME}/versions", headers=hdr(KEY_READER))).json()
    assert len(versions) == 1
    other = base_manifest(version="1.0.1")
    conflict = await create_draft(client, KEY_AUTHOR, other, idem_key=key)
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "idempotency_key_reused"


async def test_publish_timeout_is_an_unknown_outcome_and_reconciles_on_retry(db_url):
    async with running_app(db_url, catalog_mode="timeout", deadline_ms=50) as client:
        await release_to_approved(client)
        response = await move(client, KEY_OPERATOR, NAME, "1.0.0", "published")
        assert response.status_code == 502
        assert response.json()["error"]["code"] == "unknown_remote_outcome"
        detail = await state_of(client, KEY_READER, NAME, "1.0.0")
        assert detail["state"] == "approved"
        assert detail["catalog"]["status"] == "registered", "the write landed even though the ack was lost"
        audit = (await client.get(f"/api/v1/audit/events?agent={NAME}", headers=hdr(KEY_READER))).json()
        assert audit[0]["outcome"] == "unknown_remote_outcome"
        # Reconcile: the catalog is healthy again. Publishing again is idempotent for the same hash.
        app = client._transport.app
        app.state.service._catalog.mode = "ok"
        retry = await move(client, KEY_OPERATOR, NAME, "1.0.0", "published")
        assert retry.status_code == 200
        assert (await state_of(client, KEY_READER, NAME, "1.0.0"))["state"] == "published"


async def test_flaky_catalog_read_is_retried_and_the_attempts_are_reported(db_url):
    async with running_app(db_url, catalog_mode="flaky_read") as client:
        await release_to_approved(client)
        assert (await move(client, KEY_OPERATOR, NAME, "1.0.0", "published")).status_code == 200
        catalog = (await state_of(client, KEY_READER, NAME, "1.0.0"))["catalog"]
        assert catalog["status"] == "registered" and catalog["attempts"] == 2


async def test_catalog_read_reports_unavailable_when_retries_are_exhausted(db_url):
    async with running_app(db_url, catalog_mode="flaky_read", read_retries=0) as client:
        await release_to_approved(client)
        assert (await move(client, KEY_OPERATOR, NAME, "1.0.0", "published")).status_code == 200
        catalog = (await state_of(client, KEY_READER, NAME, "1.0.0"))["catalog"]
        assert catalog == {"status": "unavailable", "attempts": 1, "registered_hash": None}


# ---------------------------------------------------------------- tenancy

async def test_other_tenant_cannot_see_or_change_the_agent(client):
    await create_draft(client, KEY_AUTHOR, base_manifest())
    other = headers("test-other-author-key-0123456789ab")
    assert (await client.get(f"/api/v1/registry/agents/{NAME}/versions/1.0.0", headers=other)).status_code == 404
    assert (await client.get("/api/v1/registry/agents", headers=other)).json() == []
    assert (await move(client, "test-other-operator-key-0123456789", NAME, "1.0.0", "review")).status_code == 404
    assert (await client.get(f"/api/v1/audit/events?agent={NAME}", headers=other)).json() == []


async def test_diff_and_gates_are_tenant_scoped(client):
    await create_draft(client, KEY_AUTHOR, base_manifest())
    other = headers("test-other-author-key-0123456789ab")
    diff = await client.get(f"/api/v1/registry/agents/{NAME}/diff?base=1.0.0&target=1.0.0", headers=other)
    gates = await client.get(f"/api/v1/registry/agents/{NAME}/versions/1.0.0/gates", headers=other)
    assert diff.status_code == 404 and gates.status_code == 404


# ---------------------------------------------------------------- seed, diff, gates, operations

async def test_seed_is_operator_only_and_runs_once(client):
    assert (await client.post("/api/v1/fixtures/seed", headers=hdr(KEY_AUTHOR))).status_code == 403
    first = (await client.post("/api/v1/fixtures/seed", headers=hdr(KEY_OPERATOR))).json()
    assert first == {"seeded": True, "agents": 3, "versions": 5}
    second = (await client.post("/api/v1/fixtures/seed", headers=hdr(KEY_OPERATOR))).json()
    assert second["seeded"] is False


async def test_seeded_registry_supports_diff_and_gate_dry_run(client):
    await client.post("/api/v1/fixtures/seed", headers=hdr(KEY_OPERATOR))
    diff = (await client.get("/api/v1/registry/agents/ticket-triage-agent/diff?base=1.1.0&target=1.2.0",
                             headers=hdr(KEY_READER))).json()
    assert diff["identical"] is False
    assert any(c["path"] == "capabilities[+]" and c["after"] == "draft_reply" for c in diff["changes"])
    gates = (await client.get("/api/v1/registry/agents/ticket-triage-agent/versions/1.2.0/gates",
                              headers=hdr(KEY_AUTHOR))).json()
    assert gates["state"] == "review"
    by_target = {t["to_state"]: t for t in gates["transitions"]}
    assert by_target["approved"]["required_role"] == "reviewer"
    assert by_target["approved"]["caller_may_apply"] is False
    assert by_target["approved"]["would_pass"] is True


async def test_seeded_agents_are_listed_with_their_latest_state(client):
    await client.post("/api/v1/fixtures/seed", headers=hdr(KEY_OPERATOR))
    agents = {a["name"]: a for a in (await client.get("/api/v1/registry/agents", headers=hdr(KEY_READER))).json()}
    assert agents["ticket-triage-agent"]["latest_version"] == "1.2.0"
    assert agents["ticket-triage-agent"]["latest_state"] == "review"
    assert agents["invoice-reconciler"]["latest_state"] == "draft"


async def test_fixture_helpers_are_disabled_outside_fixture_mode(db_url):
    async with running_app(db_url, fixture_mode=False) as client:
        assert (await client.post("/api/v1/fixtures/seed", headers=hdr(KEY_OPERATOR))).status_code == 404
        assert (await client.get("/api/v1/fixtures/manifests", headers=hdr(KEY_READER))).status_code == 404


async def test_fixture_manifests_list_the_valid_candidate_and_every_breaker(client):
    entries = (await client.get("/api/v1/fixtures/manifests", headers=hdr(KEY_READER))).json()["entries"]
    assert len(entries) == 10
    assert entries[0]["expected_failure"] is None


async def test_audit_is_newest_first_and_filters_by_agent(client):
    await release_to_approved(client, name="other-helper", version="1.0.0")
    await release_to_approved(client, name=NAME)
    events = (await client.get(f"/api/v1/audit/events?agent={NAME}", headers=hdr(KEY_READER))).json()
    assert events and all(e["agent"] == NAME for e in events)
    ids = [e["at"] for e in events]
    assert ids == sorted(ids, reverse=True)
    assert all(e["request_id"] for e in events)


async def test_metrics_require_a_key_and_expose_the_transition_counter(client):
    assert (await client.get("/metrics")).status_code == 401
    await release_to_approved(client)
    text = (await client.get("/metrics", headers=hdr(KEY_READER))).text
    assert "p42_transitions_total" in text


async def test_rules_endpoint_lists_ten_rules_and_five_transitions(client):
    body = (await client.get("/api/v1/registry/rules", headers=hdr(KEY_READER))).json()
    assert len(body["rules"]) == 10 and len(body["transitions"]) == 5
    assert [t for t in body["transitions"] if t["requires_catalog"]][0]["name"] == "publish"


async def test_knowledge_code_is_allowlisted(client):
    ok = await client.get("/api/v1/code/lifecycle", headers=hdr(KEY_READER))
    assert ok.status_code == 200 and "MODULES" in ok.json()["source"]
    refused = await client.get("/api/v1/code/config", headers=hdr(KEY_READER))
    assert refused.status_code == 404


async def test_request_purpose_is_recorded_in_the_audit_trail_after_sanitising(client):
    await create_draft(client, KEY_AUTHOR, base_manifest())
    response = await client.post(
        f"/api/v1/registry/agents/{NAME}/versions/1.0.0/transitions", json={"to_state": "review"},
        headers={**hdr(KEY_AUTHOR), "X-Request-Purpose": "ticket <script>review</script> 42"},
    )
    assert response.status_code == 200
    await client.post(f"/api/v1/registry/agents/{NAME}/versions/1.0.0/transitions", json={"to_state": "approved"},
                      headers=hdr(KEY_AUTHOR))
    events = (await client.get(f"/api/v1/audit/events?agent={NAME}", headers=hdr(KEY_READER))).json()
    assert events[1]["purpose"] == "ticket scriptreview/script 42"
    assert events[0]["purpose"] == ""
