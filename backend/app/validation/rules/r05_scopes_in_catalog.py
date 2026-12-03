"""r05: every tool scope is in the platform scope catalog. Unknown scopes are denied by default."""

from ...policy.catalog import is_known
from ..types import CheckResult, RuleContext

RULE_ID = "r05_scopes_in_catalog"
TITLE = "Every tool scope is in the platform catalog"


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    unknown = sorted({item["scope"] for item in manifest["tool_scopes"] if not is_known(item["scope"])})
    if unknown:
        return CheckResult(RULE_ID, TITLE, False, f"unknown scope(s), denied by default: {', '.join(unknown)}")
    return CheckResult(RULE_ID, TITLE, True, "all scopes are catalogued")
