"""
Hermes Academic Operations Orchestrator: MCP Tool Schemas.
Defines typed request/response contracts for the 8 planned MCP tools.
Enforces strict human-in-the-loop approval: proposals cannot self-authorize.
"""

from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ProposalStatus(StrEnum):
    PROPOSED = "PROPOSED"
    FACULTY_APPROVED = "FACULTY_APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


# ============================================================================
# 1. student-attendance-ops
# ============================================================================
class StudentAttendanceQuery(BaseModel):
    student_id: str = Field(..., description="Student USN (e.g. 4MN24CI014)")
    course_code: str | None = Field(None, description="Course filter (e.g. BCS502)")
    date_from: date | None = None
    date_to: date | None = None


class StudentAttendanceSummary(BaseModel):
    student_id: str
    total_classes: int
    attended_classes: int
    percentage: float
    shortage_alert: bool
    records: list[dict[str, Any]]


# ============================================================================
# 2. faculty-attendance-ops
# ============================================================================
class FacultySessionCheckIn(BaseModel):
    session_id: str
    faculty_id: str
    is_substitute: bool = False
    notes: str | None = None


# ============================================================================
# 3. timetable-intelligence
# ============================================================================
class TimetableQuery(BaseModel):
    classroom_id: str | None = None
    faculty_id: str | None = None
    target_date: date


# ============================================================================
# 4. attendance-shortage-intelligence
# ============================================================================
class ShortageReportRequest(BaseModel):
    course_code: str
    threshold_percentage: float = 75.0
    semester: int = 5


class ShortageStudentItem(BaseModel):
    student_id: str
    student_name: str
    attended: int
    total: int
    percentage: float
    classes_needed_to_reach_75: int


# ============================================================================
# 5. attendance-investigator
# ============================================================================
class DisputedRecordInvestigation(BaseModel):
    student_id: str
    session_id: str


class InvestigationReport(BaseModel):
    student_id: str
    session_id: str
    biometric_events: list[dict[str, Any]]
    barcode_events: list[dict[str, Any]]
    outbox_status: str
    suggested_verdict: str
    investigation_notes: str


# ============================================================================
# 6. academic-report-automation
# ============================================================================
class GenerateAcademicReportRequest(BaseModel):
    report_type: str = Field(
        "MONTHLY_ATTENDANCE", description="MONTHLY_ATTENDANCE or EXAM_ELIGIBILITY"
    )
    department_code: str = "CSE_AIML"
    semester: int = 5


# ============================================================================
# 7. faculty-communication
# ============================================================================
class FacultyNotificationRequest(BaseModel):
    recipient_faculty_id: str
    subject: str
    message: str
    priority: str = "NORMAL"


# ============================================================================
# 8. policy-and-audit
# ============================================================================
class AttendanceCorrectionProposal(BaseModel):
    proposal_id: str
    session_id: str
    student_id: str
    current_status: str
    proposed_status: str
    reason: str
    evidence_summary: str
    proposer_agent_id: str = "hermes-agent"
    status: ProposalStatus = ProposalStatus.PROPOSED
    created_at_utc: str
    reviewed_by: str | None = None
    reviewed_at_utc: str | None = None
    evidence_reference: str | None = None
    cloud_proposal_id: str | None = None
    synced_to_cloud: bool = False
