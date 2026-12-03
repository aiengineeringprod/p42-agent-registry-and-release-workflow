"""Gate check: the approver is not the person who submitted the version (separation of duties)."""

from ...validation.types import CheckResult
from ..types import TransitionContext

CHECK_ID = "four_eyes"
TITLE = "Approver is not the submitter"


def check(ctx: TransitionContext) -> CheckResult:
    if ctx.actor == ctx.submitted_by:
        return CheckResult(CHECK_ID, TITLE, False, "the submitter cannot approve their own version")
    return CheckResult(CHECK_ID, TITLE, True, "approver and submitter are different callers")
