"""Runs validation rules in a fixed order. A schema failure stops the rest: they assume a well-formed manifest."""

from collections.abc import Iterable

from .rules import (
    r01_schema,
    r02_name_matches_path,
    r03_version_increments,
    r04_unique_entries,
    r05_scopes_in_catalog,
    r06_write_scope_risk_floor,
    r07_high_risk_human_approval,
    r08_no_silent_write_escalation,
    r09_budget_within_risk_ceiling,
    r10_no_instruction_markers,
)
from .types import CheckResult, RuleContext

ALL_RULES = (
    r01_schema,
    r02_name_matches_path,
    r03_version_increments,
    r04_unique_entries,
    r05_scopes_in_catalog,
    r06_write_scope_risk_floor,
    r07_high_risk_human_approval,
    r08_no_silent_write_escalation,
    r09_budget_within_risk_ceiling,
    r10_no_instruction_markers,
)
RULE_IDS = tuple(module.RULE_ID for module in ALL_RULES)
SCHEMA_RULE = r01_schema.RULE_ID


def run_rules(manifest: dict, ctx: RuleContext, only: Iterable[str] | None = None) -> list[CheckResult]:
    """Run the selected rules. The schema rule always runs when a subset is requested."""
    selected = None if only is None else set(only) | {SCHEMA_RULE}
    results: list[CheckResult] = []
    schema_ok = True
    for module in ALL_RULES:
        if selected is not None and module.RULE_ID not in selected:
            continue
        if not schema_ok:
            results.append(CheckResult(module.RULE_ID, module.TITLE, False, "not evaluated: the manifest failed the schema"))
            continue
        result = module.check(manifest, ctx)
        if module.RULE_ID == SCHEMA_RULE and not result.passed:
            schema_ok = False
        results.append(result)
    return results
