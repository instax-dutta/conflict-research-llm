import pytest

from conflict_research.rights import RightsDecision, require_release_eligible


def test_pending_is_denied():
    with pytest.raises(PermissionError):
        require_release_eligible(RightsDecision("pending", True, True, "Attribution"))


def test_missing_redistribution_permission_is_denied():
    with pytest.raises(PermissionError):
        require_release_eligible(RightsDecision("approved", True, False, "Attribution"))


def test_approved_with_attribution_passes():
    require_release_eligible(RightsDecision("approved", True, True, "Attribution text"))
