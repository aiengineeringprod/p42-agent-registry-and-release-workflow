"""r09: the runtime budget stays under the ceiling for the risk tier. Higher risk gets a tighter leash."""

from ..types import CheckResult, RuleContext

RULE_ID = "r09_budget_within_risk_ceiling"
TITLE = "Budget is within the ceiling for the risk tier"
# tier -> (max tool calls, max timeout in seconds)
CEILINGS = {"high": (50, 300), "critical": (25, 120)}


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    limits = CEILINGS.get(manifest["risk_tier"])
    budget = manifest["budget"]
    if limits is None:
        return CheckResult(RULE_ID, TITLE, True, "no tighter ceiling applies to this tier")
    max_calls, max_seconds = limits
    if budget["max_tool_calls"] > max_calls or budget["timeout_seconds"] > max_seconds:
        return CheckResult(
            RULE_ID, TITLE, False,
            f"{manifest['risk_tier']} allows at most {max_calls} tool calls and {max_seconds}s; "
            f"the manifest asks for {budget['max_tool_calls']} and {budget['timeout_seconds']}s",
        )
    return CheckResult(RULE_ID, TITLE, True, f"within {max_calls} calls and {max_seconds}s")
