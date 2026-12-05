# P42: Agent registry and release workflow

## Run with Docker Compose (primary path)

```bash
cp .env.example .env
# Replace each placeholder: generate keys with `openssl rand -hex 32` and write AUTH_KEYS as one JSON line.
docker compose up --build -d
curl -s http://127.0.0.1:8242/health/ready
```

- UI: <http://127.0.0.1:5242> (paste one of your API keys from `.env` into the Connect card)
- API: <http://127.0.0.1:8242>, Swagger UI at <http://127.0.0.1:8242/docs>, raw spec at `/openapi.json`
- Traces: Jaeger at <http://127.0.0.1:16742>
- Load the demo registry: sign in with the operator key and press **Load demo registry** on the Registry page,
  or `curl -X POST -H "X-API-Key: $OPERATOR_KEY" http://127.0.0.1:8242/api/v1/fixtures/seed`
- Tests in containers: `docker compose --profile test run --rm api-tests` and `docker compose --profile test run --rm ui-tests`

> The original native build could not use Docker. New fixture container evidence is tracked separately in
> [verification](docs/verification.md); reproduce it with the portable Compose verifier below.

## What it does

Each agent release is a **versioned manifest** (name, version, owner, capabilities, tool scopes, risk tier,
human-approval flag, budget). A version moves through a release workflow:

```
draft -> review -> approved -> published -> deprecated
           \-> draft (returned for changes, reason required)
```

Every move is checked by **gates** in code. Failed gates return `422 gate_failed` with each check's result.
Illegal moves return `409`, wrong roles return `403`, and every attempt, applied or refused, lands in the audit trail.
Approval records the manifest's canonical SHA-256 hash, so publishing refuses any manifest edited after approval.

### Audited active-release rollback

Publication now selects a durable, tenant-scoped active pointer; deprecating its selected version clears
the pointer without automatically choosing a fallback. The Release Pipeline shows the active version,
revision, rollback controls and separate release-selection history.

| Operation | Contract |
| --- | --- |
| `GET /api/v1/registry/agents/{name}/active-release` | Version/hash, monotonic revision and update time |
| `GET /api/v1/registry/agents/{name}/release-events` | Newest 100 tenant-scoped selection changes/refusals |
| `POST /api/v1/registry/agents/{name}/rollback` | Operator-only; required Idempotency-Key, target_version, expected_active_version, expected_revision and a 5-500 character reason |

Rollback requires an earlier version that remains **published**, has a recorded approval and publication,
and matches its canonical, approved and fixture-catalog hashes. Deprecated and never-published versions
are not eligible. It changes only the active pointer: neither version's manifest or lifecycle history is
rewritten. An agent-scoped PostgreSQL transaction lock serializes publish, deprecation and rollback;
the pointer, applied audit record and replay result commit atomically. Stale revisions conflict, including
ABA cases. Identical concurrent retries replay one result; changed-body key reuse conflicts.

This selects the durable **local fixture catalog**, not an Azure deployment or an external traffic router.
Existing published rows are not guessed/backfilled into active selections; legacy databases need a deliberate
migration plan. A future publication initializes their pointer.

```bash
python3 .github/scripts/compose_ci.py --project-id p42 --browser
```

## Screenshots

| | |
|---|---|
| ![Connect gate](docs/screenshots/00-connect-gate.png) | ![Registry](docs/screenshots/01-registry.png) |
| Connect with a key. The key decides tenant and role. | Agents and versions for the tenant. |
| ![Release pipeline in review](docs/screenshots/02-pipeline-in-review.png) | ![Published version](docs/screenshots/03-pipeline-published.png) |
| Animated pipeline, gate checks that passed or failed, and the apply controls. | A published version with its catalog status. |
| ![Refused transition](docs/screenshots/04-pipeline-refused.png) | ![Manifest diff](docs/screenshots/05-manifest-diff.png) |
| A gate refusal recorded in history (red mark on the track). | Field-level diff between two versions. |
| ![About](docs/screenshots/06-about.png) | ![Code explained](docs/screenshots/07-code-explained.png) |
| Knowledge Base: About this Project with infographics. | Code Explained, read through the allowlisted endpoint. |
| ![Tools](docs/screenshots/08-tools.png) | ![Glossary](docs/screenshots/09-glossary.png) |
| Tools & Frameworks. | Term Glossary. |
| ![API explorer](docs/screenshots/10-api-explorer.png) | ![Check my understanding](docs/screenshots/11-check-my-understanding.png) |
| API Explorer from the live OpenAPI document. | Check My Understanding: four tracks, seven questions each. |
| ![Mobile pipeline](docs/screenshots/12-mobile-pipeline.png) | |
| Phone width (390 px): no horizontal scroll. | |

The screenshots were taken from a native run (Vite preview on 5242, API on 8242, PostgreSQL 17 on 55466), not from
Compose. They are captured by `frontend/scripts/screenshots.mjs`.

![Working fixture Compose active-release rollback](docs/screenshots/active-release-rollback.png)

## Architecture

```
 Browser -> UI (React, nginx or Vite)  --/api-->  API (FastAPI)  -> PostgreSQL 16
                                                    |  auth: X-API-Key -> tenant, caller, role
                                                    |  service: lifecycle, gates, idempotency, audit
                                                    |  validation: 10 rules, JSON Schema v1
                                                    |  catalog: fixture runtime catalog (publish side effect)
                                                    '-> OpenTelemetry spans, Prometheus /metrics
```

More detail, including the threat model, is in [docs/architecture.md](docs/architecture.md). Decisions are in
[docs/ADR](docs/ADR). Each acceptance criterion and its test is in [docs/verification.md](docs/verification.md).

Layout:

```text
backend/app/
  main.py            routes, API-key dependency, error envelope, operations endpoints
  service.py         lifecycle, gates, idempotency, audit, tenant scope
  lifecycle/         state machine; transitions/ (one file per transition); checks/ (four-eyes, hash, reason)
  validation/        engine; rules/ (one file per rule r01..r10)
  manifest/          JSON Schema loader, canonical hash, semantic versions, diff
  schemas/           agent_manifest.schema.json (v1)
  policy/            scope_catalog.json (platform scopes, write flags)
  catalog.py         fixture runtime catalog; resilience.py deadlines, bounded reads, unknown outcomes
backend/fixtures/    manifests.json (valid candidate + 9 breaking cases), seed.json (demo registry)
backend/tests/       unit/, integration/ (API + PostgreSQL), adversarial/
frontend/src/        Registry, ReleasePipeline, ManifestDiff, Knowledge, Quiz, ApiExplorer, App
api/openapi.json     exported from the running API
deploy/              init.sql (reference DDL), azure/ (Bicep, not verified live)
```

## Local run without Docker

Requires Python 3.11+, Node 22, and PostgreSQL 16 (this build used PostgreSQL 17 on port 55466).

```bash
createdb -h 127.0.0.1 -p 55466 p42   # and p42_test for the test suite
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -e '.[test]'
export DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:55466/p42
export AUTH_KEYS='{"<24+ char key>":{"tenant_id":"acme","caller_id":"ana","role":"author"}}'
uvicorn app.main:app --host 127.0.0.1 --port 8242

cd ../frontend && npm ci && P42_API_URL=http://127.0.0.1:8242 npm run dev -- --port 5242
```

## Tests

```bash
cd backend && TEST_DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:55466/p42_test python -m pytest -q
cd frontend && npm run typecheck && npm test && npm run build
P42_OPERATOR_KEY=<operator key> npm run test:e2e   # against a running stack
```

Database tests skip when `TEST_DATABASE_URL` is unset and name a database containing `p42_test`.
Unit tests (134) run without a database.

## Security

- **Identity:** `X-API-Key` maps to tenant, caller and role. The key is compared in constant time. Tenant and
  role never come from the body or from headers such as `X-Tenant-ID`.
- **Least privilege:** four roles. Reader reads; author drafts and submits; reviewer returns and approves; operator
  publishes and deprecates. Each transition names one role, checked in the service.
- **Separation of duties:** the approver cannot be the submitter (`four_eyes`).
- **Deny by default:** unknown scopes, unknown manifest fields, wildcard scopes and unknown transitions are refused.
- **Privilege escalation gate:** a new write scope against the approved baseline needs human approval (`r08`).
- **Untrusted text:** descriptions are data. A deterministic heuristic refuses instruction-like phrases (`r10`).
  It is one layer; the decisive controls are scopes and roles in code.
- **Integrity:** approval stores the canonical hash; publishing refuses a changed manifest.
- **Secrets:** `.env` is gitignored. Only `.env.example` is committed. Test keys live only in `tests/conftest.py`.
- **Logs:** audit rows hold actors, roles, states, check details and request IDs. They hold no API keys.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `401 authentication_required` | The key is not in `AUTH_KEYS`, or is shorter than 24 characters. Check `.env`. |
| API refuses to start with `AUTH_KEYS must be...` | `AUTH_KEYS` is not valid JSON on one line. Quote and escape it as in `.env.example`. |
| `422 gate_failed` on submit or approve | Read `error.details.checks`; each failing check names the rule and why. |
| `409 illegal_transition` | The move is not in the lifecycle. `details.allowed` lists the legal next states. |
| `502 unknown_remote_outcome` | The catalog did not acknowledge a publish. Read the version: if `catalog.status` is `registered` while the state is `approved`, publish again (registration is idempotent for the same hash). |
| `/health/ready` returns 503 | PostgreSQL is not reachable at `DATABASE_URL`. |
| Vitest fails with jsdom errors from a path containing `:` | Known Vitest and jsdom limitation with colons in the path. Run the frontend tests from a copy in a path without colons. |
| Compose says `POSTGRES_PASSWORD` is unset | Create `.env` from `.env.example` first. |

## Known limitations and deferred controls

- The runtime catalog is a **fixture** (rows in the registry database). No live catalog or deployment target is wired in.
- **Azure is not verified.** The Bicep template is a reference; no Azure OpenAI, Container Apps or managed-identity
  behaviour has been exercised. Live Azure was not reachable.
- The original native build did not run Compose; see [verification](docs/verification.md) for newer container evidence.
- Rate limiting, TLS termination, and an external identity provider (OIDC/JWT) are **not** implemented. Keys are
  static, configured per deployment.
- The manifest `budget` is validated against risk ceilings but is not enforced at runtime (there is no agent runtime here).
- r10 is a heuristic over free text, not a prompt-injection defence.
- No latency, throughput or cost benchmarks were run. The PRD's load and p50/p95/p99 targets are not evidenced here.
- Pre-release semantic versions are refused by design.
- Audit rows are append-only by convention in the service; no database-level immutability trigger exists.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
Browser scenarios are not part of this project's baseline CI gate.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p42
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
