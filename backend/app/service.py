"""Registry service: lifecycle, gates, idempotency, audit and tenant scope.

Authorization is enforced here, at the point where state changes, not only in the HTTP layer. Every query
filters by tenant_id. A refused attempt is still written to the audit trail.
"""

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from . import telemetry
from .catalog import CatalogUnavailable, FixtureCatalog
from .config import Settings
from .context import current_purpose, current_request_id
from .contracts import (
    AgentSummary,
    AuditEvent,
    CatalogView,
    CheckView,
    DiffEntry,
    DiffResponse,
    DomainError,
    GateDryRun,
    NextTransition,
    Principal,
    SeedResult,
    TransitionResult,
    TransitionView,
    ValidateResponse,
    VersionDetail,
    VersionSummary,
)
from .db import AgentVersionRow, IdempotencyRow, TransitionEventRow, utcnow
from .lifecycle import machine
from .lifecycle.types import TransitionContext
from .manifest.canonical import manifest_hash
from .manifest.diff import diff_manifests
from .manifest.semver import safe_parse
from .releases import ReleaseManager
from .resilience import DependencyTimeout, UnknownRemoteOutcome, read_with_retries, write_once
from .validation.engine import run_rules
from .validation.types import CheckResult, RuleContext

BASELINE_STATES = ("approved", "published", "deprecated")
DRAFT_CHECKS = {"r01_schema", "r02_name_matches_path", "r03_version_increments"}
FIXTURE_DIR = Path(__file__).resolve().parent.parent / "fixtures"


@dataclass(frozen=True)
class Result:
    status: int
    body: dict[str, Any]


def require_role(principal: Principal, *roles: str) -> None:
    if principal.role not in roles:
        raise DomainError(
            403, "forbidden_role", f"role {principal.role!r} cannot perform this action",
            {"required": list(roles), "caller_role": principal.role},
        )


def _failed(results: list[CheckResult]) -> bool:
    return any(not result.passed for result in results)


def _check_dicts(results: list[CheckResult]) -> list[dict]:
    return [result.as_dict() for result in results]


def _checks(results: list[CheckResult]) -> list[CheckView]:
    return [CheckView(**result.as_dict()) for result in results]


def _iso(value) -> str:
    return value.isoformat() if value is not None else ""


def _version_key(row: AgentVersionRow) -> tuple[int, int, int]:
    return safe_parse(row.version) or (0, 0, 0)


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))


class RegistryService:
    def __init__(self, sessionmaker: async_sessionmaker, catalog: FixtureCatalog, settings: Settings) -> None:
        self._sm = sessionmaker
        self._catalog = catalog
        self._settings = settings
        self.releases = ReleaseManager(sessionmaker)

    # ------------------------------------------------------------------ queries

    async def list_agents(self, principal: Principal) -> list[AgentSummary]:
        async with self._sm() as session:
            rows = list((await session.execute(
                select(AgentVersionRow).where(AgentVersionRow.tenant_id == principal.tenant_id)
            )).scalars())
        groups: dict[str, list[AgentVersionRow]] = {}
        for row in rows:
            groups.setdefault(row.agent_name, []).append(row)
        summaries = []
        for name in sorted(groups):
            latest = max(groups[name], key=_version_key)
            summaries.append(AgentSummary(
                name=name, owner=latest.manifest["owner"], latest_version=latest.version,
                latest_state=latest.state, version_count=len(groups[name]),
            ))
        return summaries

    async def list_versions(self, principal: Principal, name: str) -> list[VersionSummary]:
        async with self._sm() as session:
            rows = await self._name_rows(session, principal.tenant_id, name)
        if not rows:
            raise DomainError(404, "not_found", f"No agent named {name}")
        return [self._summary(row) for row in sorted(rows, key=_version_key)]

    async def get_version(self, principal: Principal, name: str, version: str) -> VersionDetail:
        async with self._sm() as session:
            row = await self._row(session, principal.tenant_id, name, version)
            siblings = await self._name_rows(session, principal.tenant_id, name)
            events = list((await session.execute(
                select(TransitionEventRow)
                .where(TransitionEventRow.tenant_id == principal.tenant_id,
                       TransitionEventRow.agent_name == name,
                       TransitionEventRow.version == version)
                .order_by(TransitionEventRow.id)
            )).scalars())
        rule_ctx = self._rule_context(name, siblings, version)
        catalog = await self._catalog_view(principal.tenant_id, name, version, row.state)
        next_transitions = self._next_transitions(row, rule_ctx, principal, reason=None)
        return VersionDetail(
            **self._summary(row).model_dump(),
            manifest=row.manifest,
            transitions=[self._event_view(event) for event in events],
            catalog=catalog,
            next_transitions=next_transitions,
        )

    async def gates(self, principal: Principal, name: str, version: str) -> GateDryRun:
        async with self._sm() as session:
            row = await self._row(session, principal.tenant_id, name, version)
            siblings = await self._name_rows(session, principal.tenant_id, name)
        rule_ctx = self._rule_context(name, siblings, version)
        return GateDryRun(
            agent=name, version=version, state=row.state,
            transitions=self._next_transitions(row, rule_ctx, principal, reason=None),
        )

    async def diff(self, principal: Principal, name: str, base: str, target: str) -> DiffResponse:
        async with self._sm() as session:
            left = await self._row(session, principal.tenant_id, name, base)
            right = await self._row(session, principal.tenant_id, name, target)
        changes = diff_manifests(left.manifest, right.manifest)
        return DiffResponse(
            agent=name, base=base, target=target,
            base_hash=left.manifest_hash, target_hash=right.manifest_hash,
            identical=left.manifest_hash == right.manifest_hash,
            changes=[DiffEntry(**change) for change in changes],
        )

    async def validate(self, principal: Principal, manifest: dict) -> ValidateResponse:
        name = manifest.get("name") if isinstance(manifest.get("name"), str) else ""
        async with self._sm() as session:
            rows = await self._name_rows(session, principal.tenant_id, name) if name else []
        rule_ctx = self._rule_context(name, rows, manifest.get("version"))
        checks = run_rules(manifest, rule_ctx)
        return ValidateResponse(valid=not _failed(checks), manifest_hash=manifest_hash(manifest), checks=_checks(checks))

    async def audit(self, principal: Principal, agent: str | None, limit: int) -> list[AuditEvent]:
        statement = select(TransitionEventRow).where(TransitionEventRow.tenant_id == principal.tenant_id)
        if agent:
            statement = statement.where(TransitionEventRow.agent_name == agent)
        statement = statement.order_by(TransitionEventRow.id.desc()).limit(limit)
        async with self._sm() as session:
            events = list((await session.execute(statement)).scalars())
        return [
            AuditEvent(
                agent=event.agent_name, version=event.version, from_state=event.from_state,
                to_state=event.to_state, actor=event.actor, role=event.role, outcome=event.outcome,
                reason=event.reason, checks=[CheckView(**c) for c in event.checks],
                at=_iso(event.created_at), request_id=event.request_id, purpose=event.purpose,
            )
            for event in events
        ]

    # ------------------------------------------------------------------ commands

    async def create_draft(self, principal: Principal, name: str, manifest: dict, idem_key: str | None) -> Result:
        require_role(principal, "author")
        request_digest = manifest_hash({"name": name, "manifest": manifest})
        if idem_key:
            async with self._sm() as session:
                replay = await self._replay(session, principal.tenant_id, idem_key, "create_draft", request_digest)
            if replay is not None:
                return replay
        async with self._sm() as session:
            rows = await self._name_rows(session, principal.tenant_id, name)
        version = manifest.get("version")
        if isinstance(version, str) and any(row.version == version for row in rows):
            raise DomainError(409, "version_conflict", f"Version {version} of {name} already exists")
        rule_ctx = self._rule_context(name, rows, version)
        checks = run_rules(manifest, rule_ctx, only=DRAFT_CHECKS)
        self._count_failures(checks)
        if _failed(checks):
            raise DomainError(422, "validation_error", "The manifest failed draft validation", {"checks": _check_dicts(checks)})

        now = utcnow()
        digest = manifest_hash(manifest)
        row = AgentVersionRow(
            id=str(uuid.uuid4()), tenant_id=principal.tenant_id, agent_name=name, version=version,
            state="draft", manifest=manifest, manifest_hash=digest, submitted_by=principal.caller_id,
            created_at=now, updated_at=now,
        )
        summary = self._summary(row).model_dump(mode="json")
        try:
            async with self._sm() as session, session.begin():
                session.add(row)
                session.add(self._event(principal, name, version, "none", "draft", "applied", [], None))
                if idem_key:
                    session.add(IdempotencyRow(
                        tenant_id=principal.tenant_id, key=idem_key, operation="create_draft",
                        request_hash=request_digest, status_code=201, response=summary,
                    ))
        except IntegrityError as exc:
            raise DomainError(409, "version_conflict", f"Version {version} of {name} already exists") from exc
        return Result(201, summary)

    async def transition(
        self, principal: Principal, name: str, version: str, to_state: str, reason: str | None,
        idem_key: str | None,
    ) -> Result:
        request_digest = manifest_hash({"name": name, "version": version, "to": to_state, "reason": reason})
        tenant = principal.tenant_id
        if idem_key:
            async with self._sm() as session:
                replay = await self._replay(session, tenant, idem_key, "transition", request_digest)
            if replay is not None:
                return replay

        with telemetry.tracer.start_as_current_span("registry.transition") as span:
            span.set_attribute("registry.to_state", to_state)
            async with self._sm() as session:
                row = await self._row(session, tenant, name, version)
                siblings = await self._name_rows(session, tenant, name)
            from_state = row.state
            module = machine.find(from_state, to_state)
            if module is None:
                await self._record(principal, name, version, from_state, to_state, "illegal_transition", [], reason)
                raise DomainError(409, "illegal_transition", f"{from_state} cannot move to {to_state}",
                                  {"from": from_state, "allowed": machine.allowed_from(from_state)})
            if principal.role != module.ROLE:
                await self._record(principal, name, version, from_state, to_state, "forbidden_role", [], reason)
                raise DomainError(403, "forbidden_role", f"{module.NAME} needs the {module.ROLE} role",
                                  {"required": module.ROLE, "caller_role": principal.role})

            tctx = self._transition_context(row, siblings, principal.caller_id, reason)
            with telemetry.tracer.start_as_current_span("registry.gates") as gate_span:
                checks = module.gate(tctx)
                gate_span.set_attribute("registry.gate_failed", _failed(checks))
            if _failed(checks):
                self._count_failures(checks)
                await self._record(principal, name, version, from_state, to_state, "gate_failed", checks, reason)
                raise DomainError(422, "gate_failed", f"{module.NAME} was refused by a gate check",
                                  {"checks": _check_dicts(checks)})

            if module.REQUIRES_CATALOG:
                try:
                    with telemetry.tracer.start_as_current_span("catalog.register"):
                        await write_once(
                            lambda: self._catalog.register(tenant, name, version, tctx.current_hash),
                            deadline_s=self._deadline(),
                        )
                except (UnknownRemoteOutcome, DependencyTimeout) as exc:
                    telemetry.unknown_outcomes.labels(operation=module.NAME).inc()
                    await self._record(principal, name, version, from_state, to_state,
                                       "unknown_remote_outcome", checks, reason)
                    raise DomainError(
                        502, "unknown_remote_outcome",
                        "The catalog did not acknowledge the publish, so the outcome is unknown. "
                        "Read the version to see the catalog status, then publish again if it is not registered.",
                        {"catalog": "GET the version and compare catalog.status"},
                    ) from exc

            result = TransitionResult(
                agent=name, version=version, from_state=from_state, to_state=to_state,
                outcome="applied", checks=_checks(checks), manifest_hash=tctx.current_hash,
            ).model_dump(mode="json")
            now = utcnow()
            async with self._sm() as session, session.begin():
                if to_state in {"published", "deprecated"}:
                    await self.releases.lock(session, tenant, name)
                locked = await self._row(session, tenant, name, version, for_update=True)
                if locked.state != from_state:
                    raise DomainError(409, "state_changed", "The version changed while this request ran; read it again")
                locked.state = to_state
                locked.updated_at = now
                if to_state == "approved":
                    locked.approved_by = principal.caller_id
                    locked.approved_hash = tctx.current_hash
                if to_state == "published":
                    if not (
                        manifest_hash(locked.manifest) == locked.manifest_hash == locked.approved_hash == tctx.current_hash
                    ):
                        raise DomainError(409, "state_changed", "The approved manifest changed before activation.")
                    locked.published_at = now
                    await self.releases.select(session, principal, locked, "activate", reason)
                if to_state == "deprecated":
                    locked.deprecated_reason = reason
                    await self.releases.select(session, principal, locked, "deactivate", reason)
                session.add(self._event(principal, name, version, from_state, to_state, "applied",
                                        checks, reason))
                if idem_key:
                    session.add(IdempotencyRow(
                        tenant_id=tenant, key=idem_key, operation="transition",
                        request_hash=request_digest, status_code=200, response=result,
                    ))
            telemetry.transitions.labels(to_state=to_state, outcome="applied").inc()
            return Result(200, result)

    async def seed(self, principal: Principal) -> SeedResult:
        require_role(principal, "operator")
        async with self._sm() as session:
            existing = list((await session.execute(
                select(AgentVersionRow).where(AgentVersionRow.tenant_id == principal.tenant_id)
            )).scalars())
        if existing:
            return SeedResult(seeded=False, agents=len({row.agent_name for row in existing}), versions=len(existing))
        actors = {
            "author": Principal(principal.tenant_id, "fixture-author-1", "author"),
            "reviewer": Principal(principal.tenant_id, "fixture-reviewer-1", "reviewer"),
            "operator": Principal(principal.tenant_id, "fixture-operator-1", "operator"),
        }
        role_for_target = {"review": "author", "approved": "reviewer", "published": "operator", "deprecated": "operator"}
        agents = load_fixture("seed.json")["agents"]
        versions = 0
        for agent in agents:
            for entry in agent["versions"]:
                manifest = entry["manifest"]
                await self.create_draft(actors["author"], agent["name"], manifest, None)
                for step in entry["steps"]:
                    actor = actors[role_for_target[step["to"]]]
                    await self.transition(actor, agent["name"], manifest["version"], step["to"],
                                          step.get("reason"), None)
                versions += 1
        return SeedResult(seeded=True, agents=len(agents), versions=versions)

    # ------------------------------------------------------------------ helpers

    def _deadline(self) -> float:
        return self._settings.catalog_deadline_ms / 1000

    @staticmethod
    async def _name_rows(session, tenant: str, name: str) -> list[AgentVersionRow]:
        result = await session.execute(select(AgentVersionRow).where(
            AgentVersionRow.tenant_id == tenant, AgentVersionRow.agent_name == name,
        ))
        return list(result.scalars())

    @staticmethod
    async def _row(session, tenant: str, name: str, version: str, for_update: bool = False) -> AgentVersionRow:
        statement = select(AgentVersionRow).where(
            AgentVersionRow.tenant_id == tenant, AgentVersionRow.agent_name == name,
            AgentVersionRow.version == version,
        )
        if for_update:
            statement = statement.with_for_update()
        row = (await session.execute(statement)).scalar_one_or_none()
        if row is None:
            raise DomainError(404, "not_found", f"No version {version} of agent {name}")
        return row

    @staticmethod
    def _rule_context(name: str, rows: list[AgentVersionRow], candidate: Any) -> RuleContext:
        others = [row for row in rows if row.version != candidate]
        parsed_candidate = safe_parse(candidate)
        older = []
        for row in others:
            parsed = safe_parse(row.version)
            if row.state in BASELINE_STATES and parsed is not None and parsed_candidate is not None and parsed < parsed_candidate:
                older.append((parsed, row))
        baseline = max(older, key=lambda item: item[0])[1].manifest if older else None
        return RuleContext(
            name_in_path=name,
            prior_versions=tuple(row.version for row in others),
            baseline=baseline,
        )

    def _transition_context(self, row: AgentVersionRow, rows: list[AgentVersionRow], actor: str,
                            reason: str | None) -> TransitionContext:
        return TransitionContext(
            manifest=row.manifest,
            rule_ctx=self._rule_context(row.agent_name, rows, row.version),
            actor=actor,
            submitted_by=row.submitted_by,
            reason=reason,
            current_hash=manifest_hash(row.manifest),
            approved_hash=row.approved_hash,
        )

    def _next_transitions(self, row: AgentVersionRow, rule_ctx: RuleContext, principal: Principal,
                          reason: str | None) -> list[NextTransition]:
        tctx = TransitionContext(
            manifest=row.manifest, rule_ctx=rule_ctx, actor=principal.caller_id,
            submitted_by=row.submitted_by, reason=reason, current_hash=manifest_hash(row.manifest),
            approved_hash=row.approved_hash,
        )
        out = []
        for to_state in machine.allowed_from(row.state):
            module = machine.find(row.state, to_state)
            checks = module.gate(tctx)
            out.append(NextTransition(
                to_state=to_state, required_role=module.ROLE,
                caller_may_apply=principal.role == module.ROLE,
                would_pass=not _failed(checks), checks=_checks(checks),
            ))
        return out

    async def _catalog_view(self, tenant: str, name: str, version: str, state: str) -> CatalogView | None:
        if state not in BASELINE_STATES:
            return None
        attempts_allowed = self._settings.read_retries + 1
        try:
            found, attempts = await read_with_retries(
                lambda: self._catalog.lookup(tenant, name, version),
                deadline_s=self._deadline(),
                retries=self._settings.read_retries,
                transient=(CatalogUnavailable,),
                on_retry=telemetry.catalog_retries.inc,
            )
        except (DependencyTimeout, CatalogUnavailable):
            return CatalogView(status="unavailable", attempts=attempts_allowed)
        if found is None:
            return CatalogView(status="not_registered", attempts=attempts)
        return CatalogView(status="registered", attempts=attempts, registered_hash=found)

    async def _replay(self, session, tenant: str, key: str, operation: str, request_digest: str) -> Result | None:
        row = await session.get(IdempotencyRow, (tenant, key))
        if row is None:
            return None
        if row.operation != operation or row.request_hash != request_digest:
            raise DomainError(409, "idempotency_key_reused", "This Idempotency-Key was already used for a different request")
        telemetry.idempotent_replays.inc()
        return Result(row.status_code, row.response)

    def _event(self, principal: Principal, name: str, version: str, from_state: str, to_state: str,
               outcome: str, checks: list[CheckResult], reason: str | None) -> TransitionEventRow:
        return TransitionEventRow(
            tenant_id=principal.tenant_id, agent_name=name, version=version, from_state=from_state,
            to_state=to_state, actor=principal.caller_id, role=principal.role, outcome=outcome,
            checks=_check_dicts(checks), reason=reason, request_id=current_request_id(),
            purpose=current_purpose(), created_at=utcnow(),
        )

    async def _record(self, principal: Principal, name: str, version: str, from_state: str, to_state: str,
                      outcome: str, checks: list[CheckResult], reason: str | None) -> None:
        """Audit a refused or failed attempt in its own transaction, so it survives the error response."""
        async with self._sm() as session, session.begin():
            session.add(self._event(principal, name, version, from_state, to_state, outcome, checks, reason))
        telemetry.transitions.labels(to_state=to_state, outcome=outcome).inc()

    @staticmethod
    def _count_failures(checks: list[CheckResult]) -> None:
        for check in checks:
            if not check.passed:
                telemetry.gate_failures.labels(check=check.check).inc()

    @staticmethod
    def _summary(row: AgentVersionRow) -> VersionSummary:
        return VersionSummary(
            agent=row.agent_name, version=row.version, state=row.state, owner=row.manifest["owner"],
            risk_tier=row.manifest["risk_tier"], manifest_hash=row.manifest_hash,
            submitted_by=row.submitted_by, approved_by=row.approved_by, updated_at=_iso(row.updated_at),
        )

    @staticmethod
    def _event_view(event: TransitionEventRow) -> TransitionView:
        return TransitionView(
            from_state=event.from_state, to_state=event.to_state, actor=event.actor, role=event.role,
            outcome=event.outcome, reason=event.reason, checks=[CheckView(**c) for c in event.checks],
            at=_iso(event.created_at),
        )
