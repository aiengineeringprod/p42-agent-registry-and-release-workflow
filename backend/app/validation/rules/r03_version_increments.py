"""r03: a new version is strictly greater than every existing version of the same agent. Versions are never reused."""

from ...manifest.semver import safe_parse
from ..types import CheckResult, RuleContext

RULE_ID = "r03_version_increments"
TITLE = "Version is newer than every existing version"


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    candidate = safe_parse(manifest.get("version"))
    if candidate is None:
        return CheckResult(RULE_ID, TITLE, False, "version is not MAJOR.MINOR.PATCH")
    prior = [parsed for parsed in (safe_parse(v) for v in ctx.prior_versions) if parsed is not None]
    if not prior:
        return CheckResult(RULE_ID, TITLE, True, "first version of this agent")
    newest = max(prior)
    if candidate in prior:
        return CheckResult(RULE_ID, TITLE, False, f"version {manifest['version']} already exists")
    if candidate < newest:
        latest = ".".join(str(part) for part in newest)
        return CheckResult(RULE_ID, TITLE, False, f"{manifest['version']} is older than the existing {latest}")
    return CheckResult(RULE_ID, TITLE, True, f"{manifest['version']} is newer than {'.'.join(str(p) for p in newest)}")
