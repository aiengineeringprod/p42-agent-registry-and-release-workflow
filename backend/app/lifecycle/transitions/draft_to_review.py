"""draft -> review. The author submits a complete manifest; every validation rule must pass."""

from ...validation.engine import run_rules
from ...validation.types import CheckResult
from ..types import TransitionContext

NAME = "submit_for_review"
FROM = "draft"
TO = "review"
ROLE = "author"
REQUIRES_CATALOG = False


def gate(ctx: TransitionContext) -> list[CheckResult]:
    return run_rules(ctx.manifest, ctx.rule_ctx)
