# Architecture

## Components

| Component | Role | Where |
|---|---|---|
| API (FastAPI) | Routes, API-key identity, error envelope, operations endpoints | `backend/app/main.py` |
| Service | Lifecycle, gates, idempotency, audit, tenant scope; authorization at the point of change | `backend/app/service.py` |
| Release manager | Active pointer, revision-checked rollback, selection audit and common per-agent transaction lock | `backend/app/releases.py` |
| State machine | Five states, five legal transitions, role per transition | `backend/app/lifecycle/` |
| Validation | JSON Schema v1 plus ten rules, one module each | `backend/app/validation/`, `backend/app/schemas/` |
| Manifest tools | Canonical SHA-256, semantic versions, field-level diff | `backend/app/manifest/` |
| Catalog | Fixture runtime catalog that receives published versions | `backend/app/catalog.py` |
| Resilience | Deadlines, bounded read retries, single write attempt, unknown outcome | `backend/app/resilience.py` |
| Persistence | Versions, transition events, idempotency records, catalog rows, active releases and release events (all tenant-scoped) | `backend/app/db.py` |
| UI | Registry, Release Pipeline, Manifest Diff, Knowledge Base, Check My Understanding | `frontend/src/` |

## Request path for a transition

1. **Ingress.** `X-API-Key` resolves to a principal (tenant, caller, role) with a constant-time comparison.
   `X-Request-ID` and an optional `X-Request-Purpose` are bound to the request.
2. **Replay check.** An `Idempotency-Key` with the same request digest returns the stored result. The same key with
   another body is `409 idempotency_key_reused`.
3. **Legality.** The `(from, to)` pair must exist in the state machine. Otherwise `409 illegal_transition`, audited.
4. **Role.** The principal's role must equal the transition's role. Otherwise `403 forbidden_role`, audited.
5. **Gates.** The transition's gate runs and returns one result per check. Any failure is `422 gate_failed`, audited.
6. **Side effect (publish only).** One catalog registration with a deadline. A timeout is `502 unknown_remote_outcome`;
   the state stays `approved`, the attempt is audited, and nothing is retried silently.
7. **Commit.** The row is locked (`SELECT ... FOR UPDATE`), the state is re-checked, the state change, the audit event
   and the idempotency record are written in one transaction. Publication and deprecation also acquire the
   release manager's per-tenant/agent advisory lock before locking the version row.

Gate evaluation and the catalog call happen outside the write transaction, so no database transaction is held open
during a network call. The commit re-checks the state under the row lock, so a concurrent change yields
`409 state_changed` rather than a lost update.

## Lifecycle

| Transition | Role | Gate checks | Side effect |
|---|---|---|---|
| draft -> review (submit) | author | all ten rules | none |
| review -> draft (return) | reviewer | reason present | none |
| review -> approved (approve) | reviewer | all ten rules, four-eyes | records approved hash |
| approved -> published (publish) | operator | schema, version order, hash unchanged | catalog registration, once; atomic active-pointer selection |
| published -> deprecated | operator | reason present | clears selection if active; preserves/increments pointer revision |

## Active-release rollback

The active release is a separate `(tenant, agent)` pointer, not a reversed lifecycle
transition. `GET /api/v1/registry/agents/{name}/active-release` returns its version,
manifest hash and revision; an existing agent without a pointer returns null
version/hash and revision 0. `release-events` exposes the separate selection history.

Operator-only `POST /api/v1/registry/agents/{name}/rollback` requires an
`Idempotency-Key`, inspected active version/revision, earlier target version and
explicit reason. Under the same transaction lock used by publication/deprecation,
the manager locks the target and validates its published state, publication and
approval metadata, and canonical/stored/approved/catalog hash equality.

Pointer selection, the audit row with both previous/target hashes and the
caller-bound replay result commit atomically. Stale revisions prevent ABA changes;
identical concurrent requests return the original replay result. Refused domain
attempts are recorded separately without changing selection. Replayed responses
describe the original operation; GET active-release is authoritative for current
selection.

Rollback does not alter manifest content, approval, publication state or catalog
registration. Unpublished/deprecated targets are refused. The fixture pointer does
not redirect external traffic or roll back Azure infrastructure. Fresh Compose
databases include the additive tables; legacy published rows are not backfilled
and existing-volume upgrades remain unverified.

## Validation rules

| Id | Rule |
|---|---|
| r01 | Manifest matches the v1 JSON Schema (types, patterns, no unknown fields, no wildcard scopes) |
| r02 | Manifest name equals the agent in the path |
| r03 | Version is strictly newer than every existing version of the agent |
| r04 | Capabilities and tool-scope pairs are unique |
| r05 | Every scope is in the platform catalog (unknown is denied) |
| r06 | Write-class scopes need risk tier medium or higher |
| r07 | High and critical risk require `human_approval_required: true` |
| r08 | A write scope new against the approved baseline requires human approval |
| r09 | Budget within the ceiling for the risk tier (high: 50 calls / 300 s; critical: 25 / 120) |
| r10 | Descriptive text has no instruction-like phrases (heuristic) |

When r01 fails, r02 to r10 are reported as "not evaluated" rather than judged on a malformed document.

## Threat model (STRIDE)

Assets: the approved manifest content, the release state, the audit trail, tenant data, API keys.

| Threat | Example | Control | Residual risk |
|---|---|---|---|
| Spoofing | A caller claims another tenant with a header | Tenant comes only from the key mapping; `X-Tenant-ID` is ignored (tested) | Key theft. Mitigation: key rotation, deployment secrets management (deferred) |
| Tampering | Editing a manifest after approval | Canonical hash at approval; publish recomputes and compares (`hash_unchanged`, tested) | A DB-level edit that also rewrites the approval hash; no immutability trigger |
| Repudiation | An approver denies approving | Audit row per attempt: actor, role, outcome, checks, request ID | Audit is append-only by convention only |
| Information disclosure | Reading another tenant's agents | Every query filters by `tenant_id`; cross-tenant reads return 404 (tested) | Shared database; no row-level security policy yet |
| Denial of service | Flooding transitions | Bounded body sizes via schema and `max_length`; no rate limiting yet | No rate limiter; deferred to the ingress |
| Elevation of privilege | Author approving own work; a body naming a role | Four-eyes gate; role from key only; unknown fields refused (tested) | Shared keys or keys for one person with two roles would defeat four-eyes |
| Injection via text | "Ignore previous instructions" in a description | r10 heuristic; scopes and roles enforced in code, not by the text | Heuristic only; paraphrases pass |
| Privilege widening | Adding `email.send` without approval | r06 floor and r08 escalation gate (tested) | Escalation only compared with the last approved baseline |

## Observability

- **Traces:** spans `registry.transition`, `registry.gates`, `catalog.register`, exported over OTLP/HTTP to Jaeger when
  `OTEL_EXPORTER_OTLP_ENDPOINT` is set (Compose sets it). Span attributes carry the target state and whether a gate failed.
- **Metrics:** `GET /metrics` (reader key): `p42_transitions{to_state,outcome}`, `p42_gate_failures{check}`,
  `p42_catalog_read_retries`, `p42_unknown_outcomes{operation}`, `p42_idempotent_replays`, `p42_http_requests{route,status}`.
  Labels never carry manifest content or caller identities.
- **Audit:** `GET /api/v1/audit/events` (newest first, optional agent filter), each row with its request ID and purpose.
  Release selections have their own tenant-scoped `GET /api/v1/registry/agents/{name}/release-events`
  history, including previous/target versions, both hashes, revision, actor and reason.
- **Logs:** no request or manifest bodies are logged. Keys never appear in responses or audit rows.

## Error taxonomy

| Code | HTTP | Meaning |
|---|---|---|
| authentication_required | 401 | Missing or unknown key |
| forbidden_role | 403 | Role cannot make this transition or create this resource |
| not_found | 404 | Nothing in this tenant (also used for other tenants' data) |
| illegal_transition, version_conflict, idempotency_key_reused, state_changed, catalog_hash_mismatch, active_release_changed | 409 | Conflict with current state or an earlier request |
| validation_error | 422 | Contract or draft validation failed; checks listed |
| gate_failed | 422 | A gate check refused the transition; checks listed |
| invalid_rollback_target | 422 | Target is not an earlier approved, published, unchanged and registered release |
| unknown_remote_outcome | 502 | A write may have landed; reconcile by reading the version |

## Deferred

Rate limiting, JWT/OIDC identity, row-level security, a real runtime catalog, immutable audit storage, and measured
latency and load are deferred. See the README's limitations.
