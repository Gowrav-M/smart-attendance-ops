"""
Attendance Reconciliation Engine.
Reconciles raw multi-factor identification attempts into authoritative final attendance records.
Enforces the mandatory invariant: Absence is NEVER finalized until the lecture completes.
"""

from datetime import UTC, datetime
from typing import Any

from app.core.logging import logger
from app.services.session_lifecycle import SessionLifecycleEngine, SessionState
from app.services.student_attendance_service import StudentAttendanceService


class AttendanceReconciliationEngine:
    """
    Authoritative reconciliation of student attendance.
    Merges RFID, Barcode, and Facial Biometrics with Teacher Decisions and Exceptions.
    Produces exactly ONE immutable finalized attendance record per student per session.
    """

    def __init__(
        self,
        lifecycle_engine: SessionLifecycleEngine,
        student_service: StudentAttendanceService,
    ):
        self.lifecycle_engine = lifecycle_engine
        self.student_service = student_service

        # Final attendance records: (session_id, student_id) -> record_dict
        self.final_records: dict[tuple[str, str], dict[str, Any]] = {}
        # Pending/Adjudicated exceptions: request_id -> exception_dict
        self.correction_requests: dict[str, dict[str, Any]] = {}

    def submit_correction_request(
        self,
        request_id: str,
        session_id: str,
        student_id: str,
        claimed_status: str = "PRESENT",
        reason: str = "Card reader failure",
    ) -> dict[str, Any]:
        """Student or teacher submits an attendance correction request."""
        request = {
            "request_id": request_id,
            "session_id": session_id,
            "student_id": student_id,
            "claimed_status": claimed_status,
            "reason": reason,
            "status": "PENDING",  # PENDING, APPROVED, REJECTED
            "adjudicated_by": None,
            "adjudication_justification": None,
            "created_at_utc": datetime.now(UTC).isoformat(),
        }
        self.correction_requests[request_id] = request
        logger.info(
            "Correction request %s submitted for student %s in session %s",
            request_id,
            student_id,
            session_id,
        )
        return request

    def adjudicate_correction_request(
        self,
        request_id: str,
        faculty_id: str,
        decision: str,  # 'APPROVED' or 'REJECTED'
        justification: str,
    ) -> dict[str, Any]:
        """Faculty adjudicates a pending correction request."""
        if request_id not in self.correction_requests:
            raise KeyError(f"Correction request not found: {request_id}")

        req = self.correction_requests[request_id]
        session = self.lifecycle_engine._get_session(req["session_id"])

        # Check faculty authorization for this session
        if faculty_id not in (session["primary_faculty_id"], session.get("actual_faculty_id")):
            raise PermissionError(
                f"Faculty {faculty_id} not authorized to adjudicate session {req['session_id']}"
            )

        req["status"] = decision
        req["adjudicated_by"] = faculty_id
        req["adjudication_justification"] = justification
        req["adjudicated_at_utc"] = datetime.now(UTC).isoformat()

        logger.info(
            "Correction request %s adjudicated as %s by faculty %s",
            request_id,
            decision,
            faculty_id,
        )
        return req

    def reconcile_session_attendance(
        self, session_id: str, finalized_by_faculty_id: str
    ) -> list[dict[str, Any]]:
        """
        Executes final attendance reconciliation for a completed lecture session.
        CRITICAL SAFETY INVARIANT: Can ONLY be run when session state is ATTENDANCE_FINALIZING or COMPLETED.
        """
        session = self.lifecycle_engine._get_session(session_id)
        if session["state"] not in (SessionState.ATTENDANCE_FINALIZING, SessionState.COMPLETED):
            raise ValueError(
                f"Cannot reconcile attendance: Session {session_id} is in state {session['state'].value}. Must be ATTENDANCE_FINALIZING or COMPLETED."
            )

        # Faculty authorization check
        if finalized_by_faculty_id not in (
            session["primary_faculty_id"],
            session.get("actual_faculty_id"),
        ):
            raise PermissionError(
                f"Unauthorized: Faculty {finalized_by_faculty_id} is not assigned to session {session_id}"
            )

        # Find all students enrolled in this offering
        offering_id = session["offering_id"]
        enrolled_students = [
            s_id
            for s_id, s_data in self.student_service.enrolled_students.items()
            if offering_id in s_data.get("offerings", [])
        ]

        # Gather successful identification attempts
        attempts = self.student_service.get_session_attempts(session_id)
        successful_students: dict[str, str] = {}  # student_id -> verification_channel
        for att in attempts:
            if att["is_matched"] and att["is_enrolled"] and att["status"] == "RECORDED":
                channel = att["channel"]
                if channel == "RFID":
                    ver_channel = "RFID_BADGE_TAP"
                elif channel == "BARCODE":
                    ver_channel = "BARCODE_FAILOVER"
                elif channel == "FACE":
                    ver_channel = "FACE_MATCH_WITH_LIVENESS"
                else:
                    ver_channel = "TEACHER_MANUAL_OVERRIDE"
                successful_students[att["matched_student_id"]] = ver_channel

        # Gather approved and pending correction requests
        approved_corrections: dict[str, dict] = {}
        pending_corrections: set[str] = set()
        for req in self.correction_requests.values():
            if req["session_id"] == session_id:
                if req["status"] == "APPROVED":
                    approved_corrections[req["student_id"]] = req
                elif req["status"] == "PENDING":
                    pending_corrections.add(req["student_id"])

        now_utc = datetime.now(UTC).isoformat()
        reconciled_records = []

        # For every enrolled student, generate exactly ONE final attendance status
        for s_id in enrolled_students:
            status = "ABSENT"
            method = "SYSTEM_ABSENCE_FINALIZATION"

            if s_id in successful_students:
                status = "PRESENT"
                method = successful_students[s_id]
            elif s_id in approved_corrections:
                status = approved_corrections[s_id].get("claimed_status", "PRESENT")
                method = "TEACHER_MANUAL_OVERRIDE"
            elif s_id in pending_corrections:
                # Retain pending exception: flagged as PENDING_ADJUDICATION, not immediately finalized as ABSENT
                logger.info(
                    "Student %s has an active pending exception. Awaiting teacher review.", s_id
                )
                status = "PENDING_REVIEW"
                method = "EXCEPTION_REVIEW"
            else:
                # Student did not attend and has no exception: ABSENT finalized strictly upon class completion
                status = "ABSENT"
                method = "SYSTEM_ABSENCE_FINALIZATION"

            record = {
                "session_id": session_id,
                "student_id": s_id,
                "status": status,
                "verification_method": method,
                "finalized_by": finalized_by_faculty_id,
                "finalized_at_utc": now_utc,
            }
            self.final_records[(session_id, s_id)] = record
            reconciled_records.append(record)

        logger.info(
            "Reconciled %d attendance records for session %s (Finalized by %s)",
            len(reconciled_records),
            session_id,
            finalized_by_faculty_id,
        )
        return reconciled_records

    def get_final_record(self, session_id: str, student_id: str) -> dict[str, Any] | None:
        return self.final_records.get((session_id, student_id))
