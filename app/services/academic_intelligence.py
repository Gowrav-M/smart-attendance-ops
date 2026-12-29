"""
Deterministic Academic Operations Intelligence & Attendance Recovery Engine.
All percentage, shortage, and recovery calculations are strictly deterministic Python/SQL math.
Zero LLM approximation or prompt-based mathematics.
"""

import math
from typing import Any

from app.services.attendance_reconciliation import AttendanceReconciliationEngine
from app.services.session_lifecycle import SessionLifecycleEngine, SessionState


class AcademicIntelligenceEngine:
    """
    Deterministic Analytics & Academic Compliance Service.
    Calculates subject-wise attendance percentages, detects VTU 75% shortages,
    and calculates exact recovery classes needed.
    """

    MIN_ATTENDANCE_PERCENTAGE = 75.0

    def __init__(
        self,
        lifecycle_engine: SessionLifecycleEngine,
        reconciliation_engine: AttendanceReconciliationEngine,
    ):
        self.lifecycle_engine = lifecycle_engine
        self.reconciliation_engine = reconciliation_engine

    def calculate_student_subject_attendance(
        self, student_id: str, offering_id: str
    ) -> dict[str, Any]:
        """
        Calculates authoritative subject-wise attendance for a student.
        CRITICAL SAFETY INVARIANT: Cancelled sessions are strictly excluded from the denominator.
        """
        # Find all sessions for this course offering
        offering_sessions = [
            s for s in self.lifecycle_engine.sessions.values() if s["offering_id"] == offering_id
        ]

        total_scheduled = len(offering_sessions)
        cancelled_sessions = [s for s in offering_sessions if s["state"] == SessionState.CANCELLED]
        total_cancelled = len(cancelled_sessions)

        # Completed sessions held (Eligible denominator)
        completed_sessions = [s for s in offering_sessions if s["state"] == SessionState.COMPLETED]
        total_completed_held = len(completed_sessions)

        if total_completed_held == 0:
            return {
                "student_id": student_id,
                "offering_id": offering_id,
                "total_scheduled": total_scheduled,
                "total_cancelled": total_cancelled,
                "total_held": 0,
                "classes_attended": 0,
                "attendance_percentage": 100.0,  # Default full standing before commencement
                "has_shortage": False,
                "consecutive_recovery_needed": 0,
            }

        # Count attended sessions (PRESENT or EXCUSED)
        attended_count = 0
        for s in completed_sessions:
            rec = self.reconciliation_engine.get_final_record(s["session_id"], student_id)
            if rec and rec["status"] in ("PRESENT", "EXCUSED"):
                attended_count += 1

        percentage = round((attended_count / total_completed_held) * 100.0, 2)
        has_shortage = percentage < self.MIN_ATTENDANCE_PERCENTAGE

        # Deterministic Recovery Formula:
        # Solve for R (recovery classes): (Attended + R) / (Total + R) >= 0.75
        # => 0.25 * R >= 0.75 * Total - Attended
        # => R >= 3 * Total - 4 * Attended
        recovery_needed = 0
        if has_shortage:
            required_r = (3 * total_completed_held) - (4 * attended_count)
            recovery_needed = max(0, math.ceil(required_r))

        return {
            "student_id": student_id,
            "offering_id": offering_id,
            "total_scheduled": total_scheduled,
            "total_cancelled": total_cancelled,
            "total_held": total_completed_held,  # Cancelled excluded!
            "classes_attended": attended_count,
            "attendance_percentage": percentage,
            "has_shortage": has_shortage,
            "consecutive_recovery_needed": recovery_needed,
        }

    def generate_faculty_lecture_report(self, faculty_id: str) -> dict[str, Any]:
        """Generates faculty lecture delivery metrics and arrival punctuality."""
        faculty_sessions = [
            s
            for s in self.lifecycle_engine.sessions.values()
            if s.get("actual_faculty_id") == faculty_id
            or (s.get("actual_faculty_id") is None and s["primary_faculty_id"] == faculty_id)
        ]

        completed = [s for s in faculty_sessions if s["state"] == SessionState.COMPLETED]
        late_arrivals = [s for s in completed if s.get("faculty_is_late")]
        substitute_lectures = [s for s in completed if s.get("is_substitute")]

        return {
            "faculty_id": faculty_id,
            "total_assigned": len(faculty_sessions),
            "completed_lectures": len(completed),
            "punctual_lectures": len(completed) - len(late_arrivals),
            "late_arrivals": len(late_arrivals),
            "substitute_lectures_conducted": len(substitute_lectures),
        }
