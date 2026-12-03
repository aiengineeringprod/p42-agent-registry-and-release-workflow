"""Input to a transition gate. Gates are pure functions of this context, so they are unit-testable."""

from dataclasses import dataclass

from ..validation.types import RuleContext


@dataclass(frozen=True)
class TransitionContext:
    manifest: dict
    rule_ctx: RuleContext
    actor: str
    submitted_by: str
    reason: str | None
    current_hash: str
    approved_hash: str | None
