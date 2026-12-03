"""Fixture runtime catalog: the system that receives published versions.

Its rows live in the registry database so they survive restarts. Fixture modes simulate the failures
the release workflow must handle:
- ok: normal behaviour.
- timeout: the write lands, but the acknowledgement never arrives (an unknown remote outcome).
- flaky_read: every other read fails once, so bounded retries are exercised.
"""

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker

from .contracts import DomainError
from .db import CatalogEntryRow


class CatalogUnavailable(Exception):
    """A transient read failure from the catalog."""


class FixtureCatalog:
    def __init__(self, sessionmaker: async_sessionmaker, mode: str = "ok") -> None:
        self._sessionmaker = sessionmaker
        self.mode = mode
        self._reads = 0

    async def register(self, tenant_id: str, agent_name: str, version: str, manifest_hash: str) -> None:
        """Idempotent for the same hash. A different hash for the same version is a conflict."""
        async with self._sessionmaker() as session, session.begin():
            row = await session.get(CatalogEntryRow, (tenant_id, agent_name, version))
            if row is None:
                session.add(
                    CatalogEntryRow(
                        tenant_id=tenant_id,
                        agent_name=agent_name,
                        version=version,
                        manifest_hash=manifest_hash,
                    )
                )
            elif row.manifest_hash != manifest_hash:
                raise DomainError(409, "catalog_hash_mismatch", "The catalog holds a different manifest for this version")
        if self.mode == "timeout":
            # The write has landed. The caller's deadline fires before this acknowledgement would arrive.
            await asyncio.sleep(3600)

    async def lookup(self, tenant_id: str, agent_name: str, version: str) -> str | None:
        self._reads += 1
        if self.mode == "flaky_read" and self._reads % 2 == 1:
            raise CatalogUnavailable("transient catalog read failure")
        async with self._sessionmaker() as session:
            row = await session.get(CatalogEntryRow, (tenant_id, agent_name, version))
            return row.manifest_hash if row is not None else None
