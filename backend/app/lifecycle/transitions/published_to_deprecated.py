"""published -> deprecated. An operator retires a published version. The reason is mandatory."""

from ...validation.types import CheckResult
from ..checks import reason_present
from ..types import TransitionContext

NAME = "deprecate"
FROM = "published"
TO = "deprecated"
ROLE = "operator"
REQUIRES_CATALOG = False


def gate(ctx: TransitionContext) -> list[CheckResult]:
    return [reason_present.check(ctx)]
