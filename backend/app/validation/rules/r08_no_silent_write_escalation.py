"""r08: a write scope that is new compared with the last approved or published version needs human approval.

This is the privilege-escalation gate: widening what an agent may change must be a conscious, approved act.
"""

from ...policy.catalog import is_write
from ..types import CheckResult, RuleContext

RULE_ID = "r08_no_silent_write_escalation"
TITLE = "No new write scope without human approval"


def _write_pairs(entries: list[dict]) -> set[tuple[str, str]]:
    return {(item["tool"], item["scope"]) for item in entries if is_write(item["scope"])}


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    baseline_writes = _write_pairs(ctx.baseline["tool_scopes"]) if ctx.baseline else set()
    added = sorted(_write_pairs(manifest["tool_scopes"]) - baseline_writes)
    if added and not manifest["human_approval_required"]:
        names = ", ".join(f"{tool}:{scope}" for tool, scope in added)
        return CheckResult(RULE_ID, TITLE, False, f"new write access ({names}) without human approval")
    return CheckResult(RULE_ID, TITLE, True, "no new write access, or it is approved by a human")
