"""Typed contracts: identity, roles, lifecycle states, error envelope and response models."""

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ROLES = ("reader", "author", "reviewer", "operator")
STATES = ("draft", "review", "approved", "published", "deprecated")
RISK_TIERS = ("low", "medium", "high", "critical")


@dataclass(frozen=True)
class Principal:
    """Identity resolved from X-API-Key. Tenant and role never come from the request body."""

    tenant_id: str
    caller_id: str
    role: str


class DomainError(Exception):
    """An error with a stable code. Rendered as {"error": {...}, "request_id": ...}."""

    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


class ErrorBody(BaseModel):
    code: str = Field(examples=["illegal_transition"])
    message: str = Field(examples=["review cannot move to published"])
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str = Field(examples=["6f1c2d1e-0c4a-4f7e-9d8a-3b2f1a9c0e11"])


class CheckView(BaseModel):
    check: str = Field(examples=["r03_version_increments"])
    title: str
    passed: bool
    detail: str


class VersionSummary(BaseModel):
    agent: str = Field(examples=["ticket-triage-agent"])
    version: str = Field(examples=["1.2.0"])
    state: Literal["draft", "review", "approved", "published", "deprecated"]
    owner: str = Field(examples=["team-support-ops"])
    risk_tier: str
    manifest_hash: str = Field(description="SHA-256 of the canonical manifest JSON")
    submitted_by: str
    approved_by: str | None = None
    updated_at: str


class TransitionView(BaseModel):
    from_state: str
    to_state: str
    actor: str
    role: str
    outcome: str = Field(description="applied | gate_failed | illegal_transition | forbidden_role | unknown_remote_outcome")
    reason: str | None = None
    checks: list[CheckView]
    at: str


class CatalogView(BaseModel):
    status: Literal["registered", "not_registered", "unavailable"]
    attempts: int = Field(description="Read attempts used, including bounded retries")
    registered_hash: str | None = None


class NextTransition(BaseModel):
    to_state: str
    required_role: str
    caller_may_apply: bool
    would_pass: bool
    checks: list[CheckView]


class VersionDetail(VersionSummary):
    manifest: dict[str, Any]
    transitions: list[TransitionView]
    catalog: CatalogView | None = None
    next_transitions: list[NextTransition]


class AgentSummary(BaseModel):
    name: str
    owner: str
    latest_version: str
    latest_state: str
    version_count: int


class DiffEntry(BaseModel):
    path: str = Field(examples=["capabilities[+]"])
    change: Literal["added", "removed", "changed", "reordered"]
    before: Any = None
    after: Any = None


class DiffResponse(BaseModel):
    agent: str
    base: str
    target: str
    base_hash: str
    target_hash: str
    identical: bool
    changes: list[DiffEntry]


class ValidateResponse(BaseModel):
    valid: bool
    manifest_hash: str
    checks: list[CheckView]


class TransitionRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"to_state": "review"}, {"to_state": "deprecated", "reason": "Superseded by 1.2.0"}]})

    to_state: Literal["review", "draft", "approved", "published", "deprecated"] = Field(
        examples=["review"]
    )
    reason: str | None = Field(default=None, max_length=500)


class TransitionResult(BaseModel):
    agent: str
    version: str
    from_state: str
    to_state: str
    outcome: str
    checks: list[CheckView]
    manifest_hash: str


class GateDryRun(BaseModel):
    agent: str
    version: str
    state: str
    transitions: list[NextTransition]


class AuditEvent(BaseModel):
    agent: str
    version: str
    from_state: str
    to_state: str
    actor: str
    role: str
    outcome: str
    reason: str | None = None
    checks: list[CheckView]
    at: str
    request_id: str
    purpose: str = ""


class SeedResult(BaseModel):
    seeded: bool
    agents: int
    versions: int


class HealthStatus(BaseModel):
    status: Literal["ok", "unavailable"]
    service: str
    version: str
    database: str | None = None


class MeView(BaseModel):
    tenant_id: str
    caller_id: str
    role: str
    may: list[str] = Field(description="Lifecycle transitions this role may request")


class RollbackRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True,
        json_schema_extra={"examples": [{
            "target_version": "1.0.0", "expected_active_version": "1.1.0",
            "expected_revision": 2, "reason": "Contain release regression",
        }]},
    )
    target_version: str = Field(pattern=r"^(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})$")
    expected_active_version: str = Field(pattern=r"^(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})$")
    expected_revision: int = Field(ge=1, strict=True)
    reason: str = Field(min_length=5, max_length=500)


class ActiveReleaseView(BaseModel):
    agent: str
    version: str | None
    manifest_hash: str | None
    revision: int
    updated_at: str | None


class ReleaseEventView(BaseModel):
    id: int
    agent: str
    operation: str
    outcome: str
    from_version: str | None
    to_version: str | None
    revision: int
    manifest_hash: str | None
    from_manifest_hash: str | None
    actor: str
    role: str
    reason: str | None
    request_id: str
    purpose: str
    at: str
