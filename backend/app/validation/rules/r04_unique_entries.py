"""r04: capabilities and tool scopes are unique. Duplicates usually hide an accidental edit."""

from ..types import CheckResult, RuleContext

RULE_ID = "r04_unique_entries"
TITLE = "Capabilities and tool scopes are unique"


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    capabilities = manifest["capabilities"]
    if len(set(capabilities)) != len(capabilities):
        return CheckResult(RULE_ID, TITLE, False, "a capability is listed more than once")
    pairs = [(item["tool"], item["scope"]) for item in manifest["tool_scopes"]]
    if len(set(pairs)) != len(pairs):
        return CheckResult(RULE_ID, TITLE, False, "a tool and scope pair is listed more than once")
    return CheckResult(RULE_ID, TITLE, True, f"{len(capabilities)} capabilities and {len(pairs)} scopes, all distinct")
