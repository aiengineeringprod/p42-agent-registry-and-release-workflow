"""Durable fixture-catalog release selection, separate from immutable version lifecycle."""

import json

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .context import current_purpose, current_request_id
from .contracts import ActiveReleaseView, DomainError, Principal, ReleaseEventView, RollbackRequest
from .db import ActiveReleaseRow, AgentVersionRow, CatalogEntryRow, IdempotencyRow, ReleaseEventRow, utcnow
from .manifest.canonical import manifest_hash
from .manifest.semver import safe_parse


def validate_target(active_version: str, target: AgentVersionRow, catalog_hash: str | None) -> None:
    current, candidate = safe_parse(active_version), safe_parse(target.version)
    if current is None or candidate is None or candidate >= current:
        raise DomainError(422, "invalid_rollback_target", "Rollback needs an earlier semantic version.")
    digest = manifest_hash(target.manifest)
    if (
        target.state != "published"
        or target.published_at is None
        or target.approved_by is None
        or target.approved_hash != digest
        or target.manifest_hash != digest
        or catalog_hash != digest
    ):
        raise DomainError(
            422,
            "invalid_rollback_target",
            "Target must remain published, approved, unchanged and registered with the same canonical hash.",
        )


class ReleaseManager:
    def __init__(self, sessionmaker: async_sessionmaker) -> None:
        self._sm = sessionmaker

    @staticmethod
    async def lock(session: AsyncSession, tenant: str, name: str) -> None:
        scope = json.dumps([tenant, name], separators=(",", ":"))
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"), {"scope": scope})

    @staticmethod
    def view(name: str, row: ActiveReleaseRow | None) -> ActiveReleaseView:
        return ActiveReleaseView(
            agent=name,
            version=row.version if row else None,
            manifest_hash=row.manifest_hash if row else None,
            revision=row.revision if row else 0,
            updated_at=row.updated_at.isoformat() if row else None,
        )

    @staticmethod
    async def require_agent(session: AsyncSession, tenant: str, name: str) -> None:
        found = (
            await session.execute(
                select(AgentVersionRow.id)
                .where(
                    AgentVersionRow.tenant_id == tenant,
                    AgentVersionRow.agent_name == name,
                )
                .limit(1)
            )
        ).first()
        if found is None:
            raise DomainError(404, "not_found", f"No agent named {name}")

    async def get(self, principal: Principal, name: str) -> ActiveReleaseView:
        async with self._sm() as session:
            await self.require_agent(session, principal.tenant_id, name)
            return self.view(name, await session.get(ActiveReleaseRow, (principal.tenant_id, name)))

    async def events(self, principal: Principal, name: str) -> list[ReleaseEventView]:
        async with self._sm() as session:
            await self.require_agent(session, principal.tenant_id, name)
            rows = (
                (
                    await session.execute(
                        select(ReleaseEventRow)
                        .where(
                            ReleaseEventRow.tenant_id == principal.tenant_id,
                            ReleaseEventRow.agent_name == name,
                        )
                        .order_by(ReleaseEventRow.id.desc())
                        .limit(100)
                    )
                )
                .scalars()
                .all()
            )
            return [
                ReleaseEventView(
                    id=row.id,
                    agent=row.agent_name,
                    operation=row.operation,
                    outcome=row.outcome,
                    from_version=row.from_version,
                    to_version=row.to_version,
                    revision=row.revision,
                    manifest_hash=row.manifest_hash,
                    from_manifest_hash=row.from_manifest_hash,
                    actor=row.actor,
                    role=row.role,
                    reason=row.reason,
                    request_id=row.request_id,
                    purpose=row.purpose,
                    at=row.created_at.isoformat(),
                )
                for row in rows
            ]

    @staticmethod
    def event(
        principal: Principal,
        name: str,
        operation: str,
        outcome: str,
        before: str | None,
        after: str | None,
        revision: int,
        digest: str | None,
        reason: str | None,
        from_hash: str | None = None,
    ) -> ReleaseEventRow:
        return ReleaseEventRow(
            tenant_id=principal.tenant_id,
            agent_name=name,
            operation=operation,
            outcome=outcome,
            from_version=before,
            to_version=after,
            revision=revision,
            manifest_hash=digest,
            from_manifest_hash=from_hash,
            actor=principal.caller_id,
            role=principal.role,
            reason=reason,
            request_id=current_request_id(),
            purpose=current_purpose(),
        )

    async def select(
        self, session: AsyncSession, principal: Principal, row: AgentVersionRow, operation: str, reason: str | None
    ) -> ActiveReleaseView:
        active = await session.get(ActiveReleaseRow, (principal.tenant_id, row.agent_name))
        if operation == "deactivate" and (active is None or active.version != row.version):
            return self.view(row.agent_name, active)
        if active is None:
            active = ActiveReleaseRow(tenant_id=principal.tenant_id, agent_name=row.agent_name, revision=0)
            session.add(active)
        before = active.version
        before_hash = active.manifest_hash
        active.version = None if operation == "deactivate" else row.version
        active.manifest_hash = None if operation == "deactivate" else row.manifest_hash
        active.revision += 1
        active.updated_at = utcnow()
        session.add(
            self.event(
                principal,
                row.agent_name,
                operation,
                "applied",
                before,
                active.version,
                active.revision,
                active.manifest_hash,
                reason,
                from_hash=before_hash,
            )
        )
        return self.view(row.agent_name, active)

    async def rollback(self, principal: Principal, name: str, body: RollbackRequest, key: str) -> ActiveReleaseView:
        tenant = principal.tenant_id
        digest = manifest_hash({"agent": name, "caller": principal.caller_id, **body.model_dump()})
        try:
            if principal.role != "operator":
                raise DomainError(403, "forbidden_role", "Rollback requires the operator role.")
            async with self._sm() as session, session.begin():
                await self.lock(session, tenant, name)
                await self.require_agent(session, tenant, name)
                previous = await session.get(IdempotencyRow, (tenant, key))
                if previous is not None:
                    if previous.operation != "rollback" or previous.request_hash != digest:
                        raise DomainError(409, "idempotency_key_reused", "Key was used for another request.")
                    return ActiveReleaseView.model_validate(previous.response)
                active = await session.get(ActiveReleaseRow, (tenant, name))
                if (
                    active is None
                    or active.version != body.expected_active_version
                    or active.revision != body.expected_revision
                ):
                    raise DomainError(409, "active_release_changed", "Reload the active release before rollback.")
                target = (
                    await session.execute(
                        select(AgentVersionRow)
                        .where(
                            AgentVersionRow.tenant_id == tenant,
                            AgentVersionRow.agent_name == name,
                            AgentVersionRow.version == body.target_version,
                        )
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                if target is None:
                    raise DomainError(404, "not_found", "Rollback target does not exist in this tenant.")
                entry = await session.get(CatalogEntryRow, (tenant, name, target.version))
                validate_target(active.version, target, entry.manifest_hash if entry else None)
                result = await self.select(session, principal, target, "rollback", body.reason)
                session.add(
                    IdempotencyRow(
                        tenant_id=tenant,
                        key=key,
                        operation="rollback",
                        request_hash=digest,
                        status_code=200,
                        response=result.model_dump(mode="json"),
                    )
                )
                return result
        except (IntegrityError, DomainError) as exc:
            code = exc.code if isinstance(exc, DomainError) else "idempotency_key_reused"
            async with self._sm() as session, session.begin():
                session.add(
                    self.event(
                        principal,
                        name,
                        "rollback",
                        code,
                        body.expected_active_version,
                        body.target_version,
                        body.expected_revision,
                        None,
                        body.reason,
                    )
                )
            if isinstance(exc, IntegrityError):
                raise DomainError(409, code, "Concurrent use of this key conflicted.") from exc
            raise
