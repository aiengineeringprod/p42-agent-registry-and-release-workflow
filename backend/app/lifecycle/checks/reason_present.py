"""Gate check: returns and deprecations are explained in writing."""

from ...validation.types import CheckResult
from ..types import TransitionContext

CHECK_ID = "reason_present"
TITLE = "A reason is recorded"


def check(ctx: TransitionContext) -> CheckResult:
    if ctx.reason and ctx.reason.strip():
        return CheckResult(CHECK_ID, TITLE, True, "reason recorded")
    return CheckResult(CHECK_ID, TITLE, False, "this transition needs a non-empty reason")
