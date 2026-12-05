"""FastAPI application: registry API, release workflow, audit, operations and fixture helpers.

Every request carries X-API-Key. The tenant and role come from the key, never from the body. Writes that
can have side effects accept an Idempotency-Key. Lifecycle rules live in the service layer, not here.
"""

import hmac
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Body, Depends, FastAPI, Header, Query, Request, Response
from fastapi import Path as ApiPath
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import telemetry
from .catalog import FixtureCatalog
from .config import CONTRACT_VERSION, POLICY_VERSION, SERVICE_NAME, SERVICE_VERSION, Settings
from .context import current_request_id, set_purpose, set_request_id
from .contracts import (
    ActiveReleaseView,
    AgentSummary,
    AuditEvent,
    DiffResponse,
    DomainError,
    ErrorResponse,
    GateDryRun,
    HealthStatus,
    MeView,
    Principal,
    ReleaseEventView,
    RollbackRequest,
    SeedResult,
    TransitionRequest,
    TransitionResult,
    ValidateResponse,
    VersionDetail,
    VersionSummary,
)
from .db import create_schema, make_engine, make_sessionmaker
from .lifecycle import machine
from .manifest.schema import load_schema
from .service import RegistryService, load_fixture
from .validation.engine import ALL_RULES

DESCRIPTION = """
Versioned agent manifests, a release workflow with enforced gates, and an audit trail.

**Correlation:** `X-Request-ID` is echoed back on every response. An optional `X-Request-Purpose` (letters,
digits, spaces and `._:/-`) is stored with each audit event.

**Authenticate** with `X-API-Key`. The key maps to a tenant, a caller and one role:
`reader` (read), `author` (draft and submit), `reviewer` (return, approve), `operator` (publish, deprecate).

**Lifecycle:** draft -> review -> approved -> published -> deprecated, with review -> draft for returned changes.
Every other move is refused with `409 illegal_transition`. A gate that fails returns `422 gate_failed` with
the check results. A refused attempt is still recorded in the audit trail.
"""

TAGS = [
    {"name": "Operations", "description": "Liveness, readiness and metrics."},
    {"name": "Identity", "description": "Who the key belongs to and which transitions the role may request."},
    {"name": "Registry", "description": "Agents, versions, manifests, diffs and the gate rule set."},
    {"name": "Release workflow", "description": "Gate dry-runs and lifecycle transitions."},
    {"name": "Audit", "description": "Append-only transition history."},
    {"name": "Fixtures", "description": "Fixture-mode helpers: demo seed and sample manifests."},
    {"name": "Knowledge", "description": "Allowlisted source excerpts for the Knowledge Base."},
]

CODE_MODULES = {
    "lifecycle": "lifecycle/machine.py",
    "lifecycle_types": "lifecycle/types.py",
    "gate_approve": "lifecycle/transitions/review_to_approved.py",
    "gate_publish": "lifecycle/transitions/approved_to_published.py",
    "gate_four_eyes": "lifecycle/checks/four_eyes.py",
    "gate_hash": "lifecycle/checks/hash_unchanged.py",
    "rules_engine": "validation/engine.py",
    "rule_version": "validation/rules/r03_version_increments.py",
    "rule_escalation": "validation/rules/r08_no_silent_write_escalation.py",
    "manifest_schema": "manifest/schema.py",
    "canonical_hash": "manifest/canonical.py",
    "manifest_diff": "manifest/diff.py",
    "service": "service.py",
    "releases": "releases.py",
    "resilience": "resilience.py",
    "catalog": "catalog.py",
    "db": "db.py",
    "main": "main.py",
}

PURPOSE_PATTERN = re.compile(r"[^A-Za-z0-9 ._:/-]")

NameParam = Annotated[str, ApiPath(description="Agent slug", pattern=r"^[a-z][a-z0-9-]{2,62}$", examples=["ticket-triage-agent"])]
VersionParam = Annotated[str, ApiPath(description="Semantic version", pattern=r"^(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})$", examples=["1.2.0"])]
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", min_length=8, max_length=128,
                                       description="Repeat with the same key and body to replay the stored result.")]

MANIFEST_EXAMPLE = {
    "schema_version": "1",
    "name": "docs-summarizer",
    "version": "1.0.0",
    "owner": "team-knowledge",
    "description": "Summarises an approved internal document for the requesting employee.",
    "capabilities": ["summarise_document"],
    "tool_scopes": [{"tool": "fetch_document", "scope": "docs.read"}],
    "risk_tier": "low",
    "human_approval_required": False,
    "budget": {"max_tool_calls": 3, "timeout_seconds": 20},
}

ERROR_DOCS = {
    401: {"model": ErrorResponse, "description": "Missing or unknown X-API-Key"},
    403: {"model": ErrorResponse, "description": "The role may not perform this action"},
    404: {"model": ErrorResponse, "description": "No such agent or version in this tenant"},
    409: {"model": ErrorResponse, "description": "Illegal transition, version conflict or idempotency key reuse"},
    422: {"model": ErrorResponse, "description": "Validation failed or a gate check refused the transition"},
    502: {"model": ErrorResponse, "description": "Unknown remote outcome from the catalog; reconcile, then retry"},
}


def _error(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "details": details}, "request_id": current_request_id()},
    )


def create_app(settings: Settings | None = None, catalog: FixtureCatalog | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    telemetry.configure_tracing()
    engine = make_engine(settings.database_url)
    sessionmaker = make_sessionmaker(engine)
    catalog = catalog or FixtureCatalog(sessionmaker, mode=settings.catalog_mode)
    service = RegistryService(sessionmaker, catalog, settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await create_schema(engine)
        yield
        await engine.dispose()

    app = FastAPI(
        title="P42 Agent Registry and Release Workflow",
        version=SERVICE_VERSION,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.service = service
    app.state.sessionmaker = sessionmaker

    async def caller(
        request: Request,
        x_api_key: Annotated[str | None, Header(alias="X-API-Key", description="Your API key. Never sent in the body.")] = None,
    ) -> Principal:
        if x_api_key:
            for known, principal in request.app.state.settings.auth_keys.items():
                if hmac.compare_digest(known.encode(), x_api_key.encode()):
                    return principal
        raise DomainError(401, "authentication_required", "Provide a valid X-API-Key")

    Caller = Annotated[Principal, Depends(caller)]

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming[:64] if incoming else str(uuid.uuid4())
        set_request_id(request_id)
        raw_purpose = request.headers.get("X-Request-Purpose", "")
        set_purpose(PURPOSE_PATTERN.sub("", raw_purpose)[:120])
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        route = request.scope.get("route")
        telemetry.http_requests.labels(route=getattr(route, "path", "other"), status=str(response.status_code)).inc()
        return response

    @app.exception_handler(DomainError)
    async def domain_error(_request: Request, exc: DomainError):
        return _error(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        return _error(422, "validation_error", "The request did not match the contract",
                      {"errors": jsonable_encoder(exc.errors())})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        code = "not_found" if exc.status_code == 404 else "http_error"
        return _error(exc.status_code, code, str(exc.detail))

    # ---------------------------------------------------------------- operations

    @app.get("/health/live", response_model=HealthStatus, tags=["Operations"], summary="Liveness",
             description="The process answers. Does not touch the database.")
    async def live() -> HealthStatus:
        return HealthStatus(status="ok", service=SERVICE_NAME, version=SERVICE_VERSION)

    @app.get("/health/ready", response_model=HealthStatus, tags=["Operations"], summary="Readiness",
             description="Answers 200 when the database accepts a query, otherwise 503.",
             responses={503: {"model": HealthStatus}})
    async def ready():
        try:
            async with sessionmaker() as session:
                await session.execute(text("SELECT 1"))
        except Exception:
            body = HealthStatus(status="unavailable", service=SERVICE_NAME, version=SERVICE_VERSION, database="unreachable")
            return JSONResponse(status_code=503, content=body.model_dump())
        return HealthStatus(status="ok", service=SERVICE_NAME, version=SERVICE_VERSION, database="ok")

    @app.get("/metrics", tags=["Operations"], summary="Prometheus metrics",
             description="Transition outcomes, gate failures, catalog retries, unknown outcomes and idempotent replays. Requires a key.")
    async def metrics(_: Caller) -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    # ---------------------------------------------------------------- identity and rules

    @app.get("/api/v1/me", response_model=MeView, tags=["Identity"], summary="The caller behind the key")
    async def me(principal: Caller) -> MeView:
        return MeView(
            tenant_id=principal.tenant_id, caller_id=principal.caller_id, role=principal.role,
            may=[module.NAME for module in machine.MODULES if module.ROLE == principal.role],
        )

    @app.get("/api/v1/registry/rules", tags=["Registry"], summary="The validation rules and lifecycle transitions",
             description="Every rule id and title, and every legal transition with its role and whether it calls the catalog.")
    async def rules(_: Caller) -> dict[str, Any]:
        return {
            "policy_version": POLICY_VERSION,
            "contract_version": CONTRACT_VERSION,
            "rules": [{"id": module.RULE_ID, "title": module.TITLE} for module in ALL_RULES],
            "transitions": [
                {"name": module.NAME, "from": module.FROM, "to": module.TO, "role": module.ROLE,
                 "requires_catalog": module.REQUIRES_CATALOG}
                for module in machine.MODULES
            ],
        }

    @app.get("/api/v1/registry/manifest-schema", tags=["Registry"], summary="The v1 manifest JSON Schema")
    async def manifest_schema(_: Caller) -> dict[str, Any]:
        return load_schema()

    @app.post("/api/v1/registry/validate", response_model=ValidateResponse, tags=["Registry"],
              summary="Validate a manifest without storing it",
              description="Runs every validation rule against the agent's existing versions and returns each result.")
    async def validate(
        manifest: Annotated[dict[str, Any], Body(openapi_examples={"docs-summarizer": {"summary": "A valid first version", "value": MANIFEST_EXAMPLE}})],
        principal: Caller,
    ) -> ValidateResponse:
        return await service.validate(principal, manifest)

    # ---------------------------------------------------------------- registry

    @app.get("/api/v1/registry/agents", response_model=list[AgentSummary], tags=["Registry"],
             summary="List agents in this tenant", description="The latest version and its state for each agent.")
    async def list_agents(principal: Caller) -> list[AgentSummary]:
        return await service.list_agents(principal)

    @app.get("/api/v1/registry/agents/{name}/versions", response_model=list[VersionSummary], tags=["Registry"],
             summary="List the versions of one agent", responses={404: ERROR_DOCS[404]})
    async def list_versions(name: NameParam, principal: Caller) -> list[VersionSummary]:
        return await service.list_versions(principal, name)

    @app.post("/api/v1/registry/agents/{name}/versions", response_model=VersionSummary, status_code=201,
              tags=["Registry"], summary="Create a draft version",
              description="Stores a manifest as a draft after the schema, name and version-order checks pass. Author role.",
              responses=ERROR_DOCS)
    async def create_draft(
        name: NameParam,
        manifest: Annotated[dict[str, Any], Body(openapi_examples={"docs-summarizer": {"summary": "First version of a new agent", "value": MANIFEST_EXAMPLE}})],
        principal: Caller,
        idempotency_key: IdemKey = None,
    ) -> JSONResponse:
        result = await service.create_draft(principal, name, manifest, idempotency_key)
        return JSONResponse(status_code=result.status, content=result.body)

    @app.get("/api/v1/registry/agents/{name}/versions/{version}", response_model=VersionDetail, tags=["Registry"],
             summary="One version with its manifest, history, catalog status and next transitions",
             description="Catalog status is read with bounded retries. A published version that the catalog does not hold is an unknown outcome to reconcile.",
             responses={404: ERROR_DOCS[404]})
    async def get_version(name: NameParam, version: VersionParam, principal: Caller) -> VersionDetail:
        return await service.get_version(principal, name, version)

    @app.get("/api/v1/registry/agents/{name}/diff", response_model=DiffResponse, tags=["Registry"],
             summary="Manifest diff between two versions",
             responses={404: ERROR_DOCS[404]})
    async def diff(
        name: NameParam,
        principal: Caller,
        base: Annotated[str, Query(pattern=r"^(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})$", examples=["1.1.0"])],
        target: Annotated[str, Query(pattern=r"^(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})$", examples=["1.2.0"])],
    ) -> DiffResponse:
        return await service.diff(principal, name, base, target)

    # ---------------------------------------------------------------- release workflow

    @app.get("/api/v1/registry/agents/{name}/active-release", response_model=ActiveReleaseView,
             tags=["Release workflow"], summary="Read the durable active release and revision",
             description="Publication selects a version; deprecating the active version clears it. No legacy backfill.",
             responses=ERROR_DOCS)
    async def active_release(name: NameParam, principal: Caller) -> ActiveReleaseView:
        return await service.releases.get(principal, name)

    @app.get("/api/v1/registry/agents/{name}/release-events", response_model=list[ReleaseEventView],
             tags=["Audit"], summary="Newest 100 active-release changes and refused rollback attempts",
             responses=ERROR_DOCS)
    async def release_events(name: NameParam, principal: Caller) -> list[ReleaseEventView]:
        return await service.releases.events(principal, name)

    @app.post("/api/v1/registry/agents/{name}/rollback", response_model=ActiveReleaseView,
              tags=["Release workflow"], summary="Rollback the active pointer to an earlier approved published version",
              description="Operator only. Requires Idempotency-Key, reason, expected active version and revision. "
              "Target must still be published, unchanged and registered with its approved hash. Pointer, audit and "
              "replay result commit atomically. Version lifecycle and manifests are not rewritten. Fixture catalog "
              "selection only: this does not roll back an Azure deployment.",
              responses=ERROR_DOCS)
    async def rollback(name: NameParam, body: RollbackRequest, principal: Caller,
                       idempotency_key: IdemKey) -> ActiveReleaseView:
        if idempotency_key is None:
            raise DomainError(422, "validation_error", "Idempotency-Key is required.")
        return await service.releases.rollback(principal, name, body, idempotency_key)

    @app.get("/api/v1/registry/agents/{name}/versions/{version}/gates", response_model=GateDryRun,
             tags=["Release workflow"], summary="Dry-run the gates for every legal next transition",
             description="Evaluates the gate checks now, without changing state. Shows which would pass.",
             responses={404: ERROR_DOCS[404]})
    async def gates(name: NameParam, version: VersionParam, principal: Caller) -> GateDryRun:
        return await service.gates(principal, name, version)

    @app.post("/api/v1/registry/agents/{name}/versions/{version}/transitions", response_model=TransitionResult,
              tags=["Release workflow"], summary="Request a lifecycle transition",
              description="Checks legality, role and gates in that order. Publishing registers the version in the catalog once; a timeout is an unknown outcome and is not retried.",
              responses=ERROR_DOCS)
    async def transition(
        name: NameParam,
        version: VersionParam,
        body: TransitionRequest,
        principal: Caller,
        idempotency_key: IdemKey = None,
    ) -> JSONResponse:
        result = await service.transition(principal, name, version, body.to_state, body.reason, idempotency_key)
        return JSONResponse(status_code=result.status, content=result.body)

    # ---------------------------------------------------------------- audit

    @app.get("/api/v1/audit/events", response_model=list[AuditEvent], tags=["Audit"],
             summary="Recent transition attempts, newest first",
             description="Applied, refused and failed attempts. Each row names the actor, role, outcome and check results.")
    async def audit_events(
        principal: Caller,
        agent: Annotated[str | None, Query(pattern=r"^[a-z][a-z0-9-]{2,62}$")] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> list[AuditEvent]:
        return await service.audit(principal, agent, limit)

    # ---------------------------------------------------------------- fixtures and knowledge

    def _fixture_mode_only() -> None:
        if not settings.fixture_mode:
            raise DomainError(404, "not_found", "Fixture helpers are disabled in this environment")

    @app.get("/api/v1/fixtures/manifests", tags=["Fixtures"],
             summary="Sample manifests, including one that breaks each named rule",
             description="Each entry names the rule it is expected to fail, or none for the valid candidate.")
    async def fixture_manifests(_: Caller) -> dict[str, Any]:
        _fixture_mode_only()
        return load_fixture("manifests.json")

    @app.post("/api/v1/fixtures/seed", response_model=SeedResult, tags=["Fixtures"],
              summary="Load the demo registry", description="Operator role. Runs the normal workflow with fixture identities. Idempotent: does nothing when data exists.",
              responses={403: ERROR_DOCS[403]})
    async def seed(principal: Caller) -> SeedResult:
        _fixture_mode_only()
        return await service.seed(principal)

    @app.get("/api/v1/code/{module}", tags=["Knowledge"], summary="Allowlisted source excerpt",
             responses={404: ERROR_DOCS[404]})
    def code(module: Annotated[str, ApiPath(description="A key from the allowlist")], principal: Caller) -> dict[str, str]:
        if module not in CODE_MODULES:
            raise DomainError(404, "not_found", "That module is not on the Knowledge Base allowlist")
        path = Path(__file__).resolve().parent / CODE_MODULES[module]
        return {"module": f"app/{CODE_MODULES[module]}", "source": path.read_text(encoding="utf-8")}

    return app


app = create_app()
