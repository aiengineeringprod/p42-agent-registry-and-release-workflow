"""r07: high and critical agents must keep a human in the loop for their side effects."""

from ..types import CheckResult, RuleContext

RULE_ID = "r07_high_risk_human_approval"
TITLE = "High and critical risk require human approval"


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    risky = manifest["risk_tier"] in ("high", "critical")
    if risky and not manifest["human_approval_required"]:
        return CheckResult(RULE_ID, TITLE, False, f"risk tier {manifest['risk_tier']} sets human_approval_required to false")
    return CheckResult(RULE_ID, TITLE, True, "human approval is set where the risk tier needs it" if risky else "not a high-risk tier")
