# Verification

## Current fixture Compose evidence: audited rollback

Run date: 2026-12-05. Isolated namespace: `ci-p42-e104ddc246e9`.
Source SHA-256: `cc36de5bcff5856af22e86f96171b0acbe9d4fa2a2de2038087212c8dfc4526b`.
The source fingerprint matched before and after the run. This was a working-tree
fixture run, not a clean checkout, hosted Actions run or independent acceptance.

| Check | Result |
|---|---|
| Compose configuration, image builds and readiness | passed |
| Backend pytest | **193 passed** |
| Frontend Vitest and test-profile build/type check | **22 passed** |
| HTTP, actual OpenAPI and Swagger | passed; **20 paths** |
| Playwright, including authorized two-version rollback | **5 passed** |
| Complete backend `ruff check app tests` | passed |
| Owned Compose stack and volume cleanup | passed |

Repeat from the project folder:

```bash
python3 .github/scripts/compose_ci.py --project-id p42 --browser
```

The portfolio campaign retains [JSON evidence and redacted logs](../../../quality/ci-checks/p42-audited-rollback/results.json).
The [current OpenAPI snapshot](../api/openapi.json) was exported from the tested API
image. The [working rollback screenshot](screenshots/active-release-rollback.png)
shows version 1.0.0 active at revision 3 while version 1.1.0 remains published.
The original 13 screenshots below remain historical native evidence.

Focused rollback tests establish:

- Successful selection records both previous/target versions and manifest hashes,
  actor, reason and request ID without rewriting version records or approval.
- Concurrent identical requests replay one committed selection; a changed body
  with the same key conflicts.
- An earlier approved-but-unpublished target is refused with the active pointer
  unchanged. Deprecated targets and stale revisions are also refused.
- Revision checks reject an old request even after the same version becomes
  active again; deprecating the active version clears its selection and increments
  the revision.
- Tenant isolation, operator authorization, required idempotency header and
  strict request validation are enforced.

The active pointer and release audit use PostgreSQL transactions, with a common
per-tenant/agent lock across publication, deprecation and rollback. This selects
only the durable fixture-catalog release: no external traffic switch or Azure
deployment rollback is performed. Existing published rows are not guessed to be
active; no legacy backfill or existing-volume migration was verified.

Still unverified: clean-checkout execution, hosted Actions, live Azure deployment,
external runtime/catalog integration, collector trace queries, load thresholds,
process-kill recovery, existing-volume upgrades and independent production sign-off.
This project has no model or embedding calls.

## Historical native evidence

Date of run: 2026-12-03. Environment: macOS (Darwin 27.2), Python 3.14 venv for the backend, Node 26 for the frontend,
PostgreSQL 17 (Homebrew) on 127.0.0.1:55466 for the database tests and the live API. Docker did not respond.

## Results

| Check | Result |
|---|---|
| Backend pytest (`backend/tests`, with `TEST_DATABASE_URL` on `p42_test`) | **179 passed, 0 failed** (134 unit, 34 integration, 11 adversarial) |
| Backend pytest without a database | 134 passed, 45 skipped (database tests skip by design) |
| Backend lint (`ruff check app tests`) | passed |
| Frontend `tsc --noEmit` | passed |
| Frontend Vitest (3 files) | **22 passed, 0 failed**. Run from a colon-free mirror (see below) |
| Frontend `npm run build` | passed |
| Playwright end-to-end (`frontend/e2e`) against the live native stack | **4 passed, 0 failed** |
| Playwright screenshots (`frontend/scripts/screenshots.mjs`) | **13 captured** into `docs/screenshots/` |
| Mobile overflow at 390 px | 0 px horizontal overflow |
| `api/openapi.json` | exported from the running API: 17 paths, 18 operations |
| Docker (`timeout 15 docker info`) | no response. `docker compose config` and `up --build` **not run** |

Vitest note: the workspace path contains a colon, which breaks Vitest's jsdom suites. The frontend was mirrored to a
colon-free scratch folder, `node_modules` was cloned into it, and Vitest ran there. The project folder was not changed.

## Acceptance criteria (PRD section 12)

| Criterion | Evidence | Status |
|---|---|---|
| Setup and execution work from a clean checkout using documented commands | Native path run end to end: API on 8242, UI on 5242, seed, diff, gates, screenshots, e2e. Compose path not run | **Partial**: native only |
| API contracts and configuration are versioned | `/api/v1` prefix; `schema_version: "1"` in the manifest JSON Schema; `POLICY_VERSION` and `CONTRACT_VERSION` returned by `GET /api/v1/registry/rules`; `test_rules_endpoint_lists_ten_rules_and_five_transitions`; `api/openapi.json` | Verified |
| At least 10 positive, negative and boundary test cases | 134 unit tests with explicit boundaries: `test_schema_boundaries_that_must_pass`, `test_schema_refuses_invalid_manifests` (19 cases), `test_semver_parsing_boundaries`, `test_r03_version_boundaries`, `test_r06_write_scope_floor_boundaries`, `test_r07_human_approval_boundaries`, `test_r09_budget_ceiling_boundaries`, `test_r10_*`, `test_illegal` pair enumeration (20 pairs) | Verified |
| Authorization and tenant isolation tests pass | `test_other_tenant_cannot_see_or_change_the_agent`, `test_diff_and_gates_are_tenant_scoped`, `test_reader_cannot_create_a_draft_and_author_can`, `test_wrong_role_for_a_legal_transition_is_forbidden`, `test_four_eyes_blocks_the_submitter_from_approving`, adversarial file: `test_cross_tenant_operator_cannot_publish_another_tenants_version`, `test_cross_tenant_audit_trail_is_empty`, `test_tenant_header_from_the_caller_is_ignored`, `test_reader_cannot_escalate_by_naming_a_role_in_the_body`, `test_reviewer_cannot_publish_and_operator_cannot_approve` | Verified |
| Timeout, retry and unknown-outcome behaviour is demonstrated | `test_publish_timeout_is_an_unknown_outcome_and_reconciles_on_retry` (502, state stays approved, catalog shows the landed write, retry publishes); `test_flaky_catalog_read_is_retried_and_the_attempts_are_reported` (2 attempts); `test_catalog_read_reports_unavailable_when_retries_are_exhausted`; unit `test_read_*`, `test_write_timeout_is_an_unknown_outcome_and_is_never_retried` | Verified |
| Traces and operational metrics are queryable | `GET /metrics` returns `p42_transitions_total` (`test_metrics_require_a_key_and_expose_the_transition_counter`). Spans are created in code; Jaeger was not run | **Partial**: metrics verified; traces not viewed in Jaeger |
| README includes architecture, local run, test, security and troubleshooting | `README.md` sections: Run with Docker Compose, Architecture, Local run, Tests, Security, Troubleshooting | Verified (document review) |
| Known limitations and deferred production controls documented | `README.md` "Known limitations and deferred controls"; `docs/architecture.md` "Deferred" | Verified (document review) |

## PRD functional requirements (section 5)

| Requirement | Evidence |
|---|---|
| 1. Validated request with tenant, caller, purpose and correlation | Tenant and caller from the key; `X-Request-ID` echoed; `X-Request-Purpose` sanitised and stored (`test_request_purpose_is_recorded_in_the_audit_trail_after_sanitising`, `test_request_id_is_echoed_and_present_in_errors`) |
| 2. Execute through explicit, versioned contracts | Versioned routes and JSON Schema v1; `test_openapi_documents_every_operation_with_summaries_tags_and_examples` |
| 3. Validate all proposals before use | Schema and ten rules on draft, submit, approve, publish; `test_each_fixture_fails_exactly_its_named_rule` (10 fixtures) |
| 4. Deadlines, budgets, retry limits, cancellation | Catalog deadline (`CATALOG_DEADLINE_MS`) cancels the write; read retries bounded by `READ_RETRIES`; budgets validated (r09), not enforced at runtime (no agent runtime) |
| 5. Persist state for idempotency, recovery and audit | `test_draft_replay_creates_one_version_and_reused_key_with_new_body_conflicts`, `test_transition_replay_with_the_same_key_returns_the_stored_result`, `test_illegal_transition_is_refused_and_audited` |
| 6. Structured result with status, evidence and actionable errors | Check lists with ids, hashes, error codes (`test_gate_failure_keeps_the_state_and_names_the_rule`) |
| 7. Health, readiness and metrics | `test_health_endpoints_report_ok`, `test_metrics_require_a_key...` |
| 8. Deterministic fixtures and replayable scenarios | `fixtures/manifests.json`, `fixtures/seed.json`, `test_seed_is_operator_only_and_runs_once`, `test_fixture_manifests_list_the_valid_candidate_and_every_breaker` |

## Requirements beyond the PRD

| Requirement | Evidence |
|---|---|
| Manifest fields: name, version, owner, capabilities, tool scopes, risk tier | `backend/app/schemas/agent_manifest.schema.json` |
| Release workflow draft -> review -> approved -> published -> deprecated, gates enforced in code | `backend/app/lifecycle/`; `test_full_release_path_draft_to_deprecated` |
| Manifests validated against a JSON Schema | `test_schema_refuses_invalid_manifests` |
| One file per lifecycle transition and per validation rule | `lifecycle/transitions/*.py` (5 files); `validation/rules/r01..r10` (10 files) |
| UI: animated pipeline per version, manifest diff, gate checks passed/failed | `ReleasePipeline.tsx`, `ManifestDiff.tsx`; screenshots 02, 04, 05 |
| Tests for illegal transitions | `test_illegal_transition_is_refused_and_audited`; `test_every_other_pair_is_illegal` (20 pairs); `test_draft_cannot_skip_review_or_publish_directly` |
| Tests for a manifest that breaks a gate | `test_each_fixture_fails_exactly_its_named_rule`; `test_gate_failure_keeps_the_state_and_names_the_rule`; `test_author_cannot_widen_write_access_of_a_published_agent_without_approval` |
| Tests for reproducible manifest hashes | `test_hash_is_reproducible_across_key_order_and_whitespace`, `test_golden_hash_for_the_seed_manifest_is_stable`, `test_hash_changes_with_any_content_change`, `test_list_order_is_part_of_the_hash` |
| Knowledge Base: About, Code Explained, Tools, Glossary, API Explorer; Check My Understanding at the bottom | `App.tsx` navigation; e2e `knowledge base menu lists its items in order`; screenshots 06 to 11 |
| Check My Understanding: at least 7 questions in at least 4 tracks | 4 tracks x 7 questions; `knowledge-data.test.ts` and `Quiz.test.tsx` |
| Injected-text refusal and adversarial input | `test_instruction_like_text_is_refused_at_submission`; `test_malformed_or_oversized_bodies_are_validation_errors`; `test_path_traversal_and_bad_idempotency_keys_are_refused` |

## Not verified during the historical native run

- **Docker Compose:** not run. Docker did not respond to `docker info` within 15 seconds, and the instruction was not to restart it. `compose.yaml` parses as YAML and names the services and ports, but has not been built or started.
- **Live Azure:** not reachable from this environment. Azure OpenAI, Container Apps, PostgreSQL Flexible Server and managed identity are not exercised. `deploy/azure/main.bicep` has not been built or deployed.
- **Traces in Jaeger:** spans are created, but no OTLP collector was running, so they were not viewed.
- **Performance:** no latency, throughput or p50/p95/p99 measurements. No load test.
- **Containers for the test profile:** `api-tests` and `ui-tests` were not run through Compose. The same suites were run natively.
- **Azure OpenAI and LLM behaviour:** not applicable; this project has no model calls.
