"""r06: a write-class scope needs a risk tier of medium or higher."""

from ...contracts import RISK_TIERS
from ...policy.catalog import is_write
from ..types import CheckResult, RuleContext

RULE_ID = "r06_write_scope_risk_floor"
TITLE = "Write scopes require at least medium risk"


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    writes = sorted({item["scope"] for item in manifest["tool_scopes"] if is_write(item["scope"])})
    tier = RISK_TIERS.index(manifest["risk_tier"])
    if writes and tier < RISK_TIERS.index("medium"):
        return CheckResult(RULE_ID, TITLE, False, f"{', '.join(writes)} is a write scope but the risk tier is {manifest['risk_tier']}")
    return CheckResult(RULE_ID, TITLE, True, "write scopes sit at or above the medium floor" if writes else "no write scopes")
