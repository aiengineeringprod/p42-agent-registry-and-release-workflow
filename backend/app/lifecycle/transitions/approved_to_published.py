"""approved -> published. An operator releases the approved manifest to the runtime catalog.

The side effect is a registration in the catalog. It is a single attempt: a timeout yields an unknown
remote outcome, which the registry reports and reconciles rather than assuming failure.
"""

from ...validation.engine import run_rules
from ...validation.types import CheckResult
from ..checks import hash_unchanged
from ..types import TransitionContext

NAME = "publish"
FROM = "approved"
TO = "published"
ROLE = "operator"
REQUIRES_CATALOG = True


def gate(ctx: TransitionContext) -> list[CheckResult]:
    # The manifest is unchanged since approval, so the full rule set already passed. Re-check only
    # what depends on the registry's current state: the schema and version ordering.
    return run_rules(ctx.manifest, ctx.rule_ctx, only=["r01_schema", "r03_version_increments"]) + [
        hash_unchanged.check(ctx)
    ]
