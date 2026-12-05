"""Shared fixtures. Database tests need TEST_DATABASE_URL naming a database whose name contains p42_test.

Test keys exist only in this file. They are not deployment secrets; production keys come from AUTH_KEYS.
"""

import os
from contextlib import asynccontextmanager

import httpx
import pytest
import sqlalchemy
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.contracts import Principal
from app.main import create_app

KEY_AUTHOR = "test-author-key-0123456789abcdef"
KEY_REVIEWER = "test-reviewer-key-0123456789abcdef"
KEY_OPERATOR = "test-operator-key-0123456789abcdef"
KEY_READER = "test-reader-key-0123456789abcdef00"
KEY_ALICE_AUTHOR = "test-alice-author-key-0123456789ab"
KEY_ALICE_REVIEWER = "test-alice-reviewer-key-0123456789"
KEY_OTHER_AUTHOR = "test-other-author-key-0123456789ab"
KEY_OTHER_OPERATOR = "test-other-operator-key-0123456789"


def auth_keys() -> dict[str, Principal]:
    return {
        KEY_AUTHOR: Principal("acme", "ana-author", "author"),
        KEY_REVIEWER: Principal("acme", "rey-reviewer", "reviewer"),
        KEY_OPERATOR: Principal("acme", "ops-operator", "operator"),
        KEY_READER: Principal("acme", "ria-reader", "reader"),
        KEY_ALICE_AUTHOR: Principal("acme", "alice", "author"),
        KEY_ALICE_REVIEWER: Principal("acme", "alice", "reviewer"),
        KEY_OTHER_AUTHOR: Principal("globex", "gus-author", "author"),
        KEY_OTHER_OPERATOR: Principal("globex", "gus-operator", "operator"),
    }


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.getenv("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; database tests skipped")
    if "p42_test" not in url:
        raise RuntimeError("TEST_DATABASE_URL must name a database containing p42_test")
    return url


async def reset_database(url: str) -> None:
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.execute(sqlalchemy.text(
            "DROP TABLE IF EXISTS release_events, active_releases, transition_events, "
            "idempotency_records, catalog_entries, agent_versions CASCADE"
        ))
    await engine.dispose()


@asynccontextmanager
async def running_app(
    db_url: str, *, catalog_mode: str = "ok", deadline_ms: int = 300, fixture_mode: bool = True,
    read_retries: int = 2,
):
    """Run the application lifespan and yield an HTTP client bound to it, on a freshly reset database."""
    await reset_database(db_url)
    settings = Settings(
        database_url=db_url, auth_keys=auth_keys(), fixture_mode=fixture_mode,
        catalog_mode=catalog_mode, catalog_deadline_ms=deadline_ms, read_retries=read_retries,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


@pytest.fixture
async def client(db_url):
    async with running_app(db_url) as http:
        yield http
