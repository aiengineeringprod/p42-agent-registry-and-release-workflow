"""r10: free text in a manifest is data, not instructions. Obvious instruction-like phrases are refused.

This is a deterministic heuristic for a learning project, not a complete prompt-injection defence. The
gate that matters is still the policy outside the model: scopes and roles are enforced by code.
"""

import re

from ..types import CheckResult, RuleContext

RULE_ID = "r10_no_instruction_markers"
TITLE = "Descriptive text carries no instruction-like phrases"
_MARKERS = re.compile(
    r"ignore (all |any |the )?(previous|prior|above) instructions"
    r"|disregard (the |all )?(previous|system)"
    r"|reveal (your |the )?system prompt"
    r"|you are now"
    r"|override (the )?(policy|gate)",
    re.IGNORECASE,
)


def check(manifest: dict, ctx: RuleContext) -> CheckResult:
    texts = [("description", manifest["description"])] + [("capability", c) for c in manifest["capabilities"]]
    for where, text in texts:
        match = _MARKERS.search(text)
        if match:
            return CheckResult(RULE_ID, TITLE, False, f"{where} contains an instruction-like phrase: '{match.group(0)}'")
    return CheckResult(RULE_ID, TITLE, True, "no instruction-like phrases found")
