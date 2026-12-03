"""Shared shapes for validation: one check result per rule, and the context a rule may read."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CheckResult:
    check: str
    title: str
    passed: bool
    detail: str

    def as_dict(self) -> dict:
        return {"check": self.check, "title": self.title, "passed": self.passed, "detail": self.detail}


@dataclass(frozen=True)
class RuleContext:
    """What a rule may know beyond the manifest itself.

    prior_versions: every other version of the same agent in this tenant.
    baseline: the newest approved, published or deprecated manifest older than the candidate, or None.
    """

    name_in_path: str
    prior_versions: tuple[str, ...] = ()
    baseline: dict | None = None
