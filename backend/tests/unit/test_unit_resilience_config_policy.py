"""Unit tests: deadlines, bounded retries, unknown outcomes, configuration parsing and the scope catalog."""

import asyncio
import json

import pytest

from app.catalog import CatalogUnavailable
from app.config import parse_auth_keys
from app.contracts import Principal
from app.policy.catalog import is_known, is_write, scope_catalog
from app.resilience import (
    DependencyTimeout,
    UnknownRemoteOutcome,
    read_with_retries,
    with_deadline,
    write_once,
)


async def _slow():
    await asyncio.sleep(1)


async def test_with_deadline_converts_a_slow_call_into_a_timeout():
    with pytest.raises(DependencyTimeout):
        await with_deadline(_slow, 0.01)


async def test_read_retries_until_success_and_reports_attempts():
    calls = {"n": 0}

    async def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise CatalogUnavailable("blip")
        return "found"

    retried = []
    value, attempts = await read_with_retries(
        flaky, deadline_s=1, retries=2, transient=(CatalogUnavailable,), on_retry=lambda: retried.append(1),
        backoff_s=0,
    )
    assert (value, attempts) == ("found", 3)
    assert len(retried) == 2


async def test_read_gives_up_after_the_bounded_number_of_retries():
    calls = {"n": 0}

    async def always_down():
        calls["n"] += 1
        raise CatalogUnavailable("down")

    with pytest.raises(CatalogUnavailable):
        await read_with_retries(always_down, deadline_s=1, retries=2, transient=(CatalogUnavailable,), backoff_s=0)
    assert calls["n"] == 3


async def test_read_retries_timeouts_too():
    calls = {"n": 0}

    async def slow_then_fast():
        calls["n"] += 1
        if calls["n"] == 1:
            await asyncio.sleep(1)
        return "ok"

    value, attempts = await read_with_retries(slow_then_fast, deadline_s=0.05, retries=1, transient=(), backoff_s=0)
    assert (value, attempts) == ("ok", 2)


async def test_read_with_zero_retries_makes_one_attempt():
    calls = {"n": 0}

    async def down():
        calls["n"] += 1
        raise CatalogUnavailable("down")

    with pytest.raises(CatalogUnavailable):
        await read_with_retries(down, deadline_s=1, retries=0, transient=(CatalogUnavailable,))
    assert calls["n"] == 1


async def test_write_timeout_is_an_unknown_outcome_and_is_never_retried():
    calls = {"n": 0}

    async def write_then_lose_ack():
        calls["n"] += 1
        await asyncio.sleep(1)

    with pytest.raises(UnknownRemoteOutcome):
        await write_once(write_then_lose_ack, deadline_s=0.01)
    assert calls["n"] == 1


async def test_write_success_returns_the_value():
    async def ok():
        return 42

    assert await write_once(ok, deadline_s=1) == 42


def test_parse_auth_keys_maps_each_key_to_one_principal():
    raw = json.dumps({"k" * 24: {"tenant_id": "acme", "caller_id": "ana", "role": "author"}})
    assert parse_auth_keys(raw) == {"k" * 24: Principal("acme", "ana", "author")}


def test_parse_auth_keys_empty_and_invalid_inputs():
    assert parse_auth_keys("") == {}
    with pytest.raises(json.JSONDecodeError):
        parse_auth_keys("{not json")
    with pytest.raises(ValueError):
        parse_auth_keys("[]")


def test_parse_auth_keys_refuses_short_keys_and_unknown_roles():
    with pytest.raises(ValueError):
        parse_auth_keys(json.dumps({"short": {"tenant_id": "a", "caller_id": "b", "role": "author"}}))
    with pytest.raises(ValueError):
        parse_auth_keys(json.dumps({"k" * 24: {"tenant_id": "a", "caller_id": "b", "role": "root"}}))


def test_scope_catalog_marks_write_scopes_and_denies_unknown_ones():
    assert is_write("tickets.write") and is_write("email.send")
    assert not is_write("tickets.read")
    assert is_known("docs.read") and not is_known("platform.admin")
    assert scope_catalog()["db.read"] is False
