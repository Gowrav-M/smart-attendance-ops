import pytest

from app.services.hermes.boundaries import HermesOperationsBridge, UnauthorizedAgentActionError
from app.services.hermes.schemas import ProposalStatus


def test_hermes_drafts_proposal_in_proposed_state(tmp_path):
    bridge = HermesOperationsBridge(db_path=tmp_path / "boundaries.db")
    prop = bridge.draft_correction_proposal(
        session_id="21CS52-SES-001",
        student_id="4MN24CI014",
        current_status="ABSENT",
        proposed_status="PRESENT",
        reason="Camera timeout during active liveness; verified by physical student ID",
        evidence_summary="Barcode scanned at 10:34 AM; in-person classroom audit confirms presence",
    )

    assert prop.proposal_id.startswith("prop-")
    assert prop.status == ProposalStatus.PROPOSED
    assert prop.proposer_agent_id == "hermes-agent"
    assert prop.reviewed_by is None


def test_hermes_cannot_self_approve_proposal(tmp_path):
    bridge = HermesOperationsBridge(db_path=tmp_path / "boundaries.db")
    prop = bridge.draft_correction_proposal(
        session_id="21CS52-SES-001",
        student_id="4MN24CI014",
        current_status="ABSENT",
        proposed_status="PRESENT",
        reason="Exception review",
        evidence_summary="Liveness replay pass",
    )

    # Agent cannot self-authorize
    with pytest.raises(UnauthorizedAgentActionError) as exc_info:
        bridge.review_and_approve_proposal(
            proposal_id=prop.proposal_id,
            reviewer_user_id="hermes-agent",
            approved=True,
        )

    assert "cannot self-approve" in str(exc_info.value)
    # Status remains PROPOSED
    assert bridge.proposals[prop.proposal_id].status == ProposalStatus.PROPOSED


def test_faculty_can_approve_or_reject_proposal(tmp_path):
    bridge = HermesOperationsBridge(db_path=tmp_path / "boundaries.db")
    prop = bridge.draft_correction_proposal(
        session_id="21CS52-SES-001",
        student_id="4MN24CI014",
        current_status="ABSENT",
        proposed_status="PRESENT",
        reason="Manual check-in",
        evidence_summary="Professor visual check",
    )

    # Faculty member approves
    approved_prop = bridge.review_and_approve_proposal(
        proposal_id=prop.proposal_id,
        reviewer_user_id="faculty-sandhya-r",
        approved=True,
    )

    assert approved_prop.status == ProposalStatus.FACULTY_APPROVED
    assert approved_prop.reviewed_by == "faculty-sandhya-r"
