"""r02: the agent name in the manifest is the name in the URL. A manifest cannot be filed under another agent."""

from ..types import CheckResult, RuleContext

RULE_ID = "r02_name_matches_path"
TITLE = "Manifest name matches the agent in the request path"


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    if manifest.get("name") == ctx.name_in_path:
        return CheckResult(RULE_ID, TITLE, True, f"both name the agent {ctx.name_in_path}")
    return CheckResult(RULE_ID, TITLE, False, f"manifest names {manifest.get('name')!r} but the path names {ctx.name_in_path!r}")
