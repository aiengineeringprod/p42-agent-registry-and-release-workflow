"""The lifecycle state machine. Only the transitions listed here exist; every other pair is illegal.

draft -> review -> approved -> published -> deprecated, with review -> draft for returned changes.
"""

from .transitions import (
    approved_to_published,
    draft_to_review,
    published_to_deprecated,
    review_to_approved,
    review_to_draft,
)

MODULES = (draft_to_review, review_to_draft, review_to_approved, approved_to_published, published_to_deprecated)
TRANSITIONS = {(module.FROM, module.TO): module for module in MODULES}


def find(from_state: str, to_state: str):
    """The transition module for this pair, or None when the move is illegal."""
    return TRANSITIONS.get((from_state, to_state))


def allowed_from(state: str) -> list[str]:
    return [module.TO for module in MODULES if module.FROM == state]
