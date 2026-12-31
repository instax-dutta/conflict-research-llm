"""Fail-closed rights checks for training and public release."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RightsDecision:
    status: str
    training_allowed: bool
    redistribution_allowed: bool
    attribution_text: str | None = None


def require_release_eligible(decision: RightsDecision) -> None:
    if decision.status != "approved":
        raise PermissionError(f"Rights status {decision.status!r} is not approved")
    if not decision.training_allowed or not decision.redistribution_allowed:
        raise PermissionError("Training and redistribution must both be explicitly approved")
    if not decision.attribution_text:
        raise PermissionError("Attribution is required before release")
