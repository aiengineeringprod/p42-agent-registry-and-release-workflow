"""review -> draft. A reviewer returns the version for changes. The reason is mandatory."""

from ...validation.types import CheckResult
from ..checks import reason_present
from ..types import TransitionContext

NAME = "return_for_changes"
FROM = "review"
TO = "draft"
ROLE = "reviewer"
REQUIRES_CATALOG = False


def gate(ctx: TransitionContext) -> list[CheckResult]:
    return [reason_present.check(ctx)]
