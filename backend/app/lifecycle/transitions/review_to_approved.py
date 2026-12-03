"""review -> approved. A reviewer approves. All rules must pass and the approver must not be the submitter.

On success the approved hash is recorded; publishing later checks that the manifest still matches it.
"""

from ...validation.engine import run_rules
from ...validation.types import CheckResult
from ..checks import four_eyes
from ..types import TransitionContext

NAME = "approve"
FROM = "review"
TO = "approved"
ROLE = "reviewer"
REQUIRES_CATALOG = False


def gate(ctx: TransitionContext) -> list[CheckResult]:
    return run_rules(ctx.manifest, ctx.rule_ctx) + [four_eyes.check(ctx)]
