"""r01: the manifest is valid against the v1 JSON Schema (types, patterns, no unknown fields)."""

from ...manifest.schema import validate_against_schema
from ..types import CheckResult, RuleContext

RULE_ID = "r01_schema"
TITLE = "Manifest matches the v1 JSON Schema"


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    problems = validate_against_schema(manifest)
    if problems:
        return CheckResult(RULE_ID, TITLE, False, problems[0])
    return CheckResult(RULE_ID, TITLE, True, "every field, type and pattern holds")
