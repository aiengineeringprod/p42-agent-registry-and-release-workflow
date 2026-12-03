"""Gate check: the manifest published is byte-for-byte the manifest that was approved (same canonical hash)."""

from ...validation.types import CheckResult
from ..types import TransitionContext

CHECK_ID = "hash_unchanged"
TITLE = "Published manifest equals the approved manifest"


def check(ctx: TransitionContext) -> CheckResult:
    if ctx.approved_hash is None:
        return CheckResult(CHECK_ID, TITLE, False, "no approval is recorded for this version")
    if ctx.current_hash != ctx.approved_hash:
        return CheckResult(CHECK_ID, TITLE, False, "the manifest changed after approval; approve it again")
    return CheckResult(CHECK_ID, TITLE, True, "canonical hash matches the approved hash")
