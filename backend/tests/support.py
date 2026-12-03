"""Helpers shared by the test modules. Fixture data is read from backend/fixtures, the same files the app serves."""

import copy
import json
import uuid
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def fixture_entries() -> list[dict]:
    return json.loads((FIXTURES / "manifests.json").read_text(encoding="utf-8"))["entries"]


def fixture_manifest(entry_id: str) -> dict:
    for entry in fixture_entries():
        if entry["id"] == entry_id:
            return copy.deepcopy(entry["manifest"])
    raise KeyError(entry_id)


def seed_manifests(agent_name: str) -> list[dict]:
    seed = json.loads((FIXTURES / "seed.json").read_text(encoding="utf-8"))
    for agent in seed["agents"]:
        if agent["name"] == agent_name:
            return [copy.deepcopy(entry["manifest"]) for entry in agent["versions"]]
    raise KeyError(agent_name)


def headers(key: str, **extra: str) -> dict[str, str]:
    return {"X-API-Key": key, **extra}


def idem() -> str:
    return f"idem-{uuid.uuid4()}"


def base_manifest(name: str = "docs-helper", version: str = "1.0.0") -> dict:
    return {
        "schema_version": "1", "name": name, "version": version, "owner": "team-knowledge",
        "description": "Summarises an approved internal document for the requesting employee.",
        "capabilities": ["summarise_document"],
        "tool_scopes": [{"tool": "fetch_document", "scope": "docs.read"}],
        "risk_tier": "low", "human_approval_required": False,
        "budget": {"max_tool_calls": 3, "timeout_seconds": 20},
    }
