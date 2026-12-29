"""
Student Attendance Ingestion & Identification Attempt Service.
Ingests RFID, Face Biometric, and 1D/2D Barcode identification events during active lectures.
"""

from datetime import UTC, datetime
from typing import Any

from app.core.logging import logger
from app.services.session_lifecycle import SessionLifecycleEngine, SessionState


class StudentAttendanceService:
    """
    Manages student identification attempts during active lecture sessions.
    Validates active session state, handles multi-modal credentials (RFID, Barcode, Face),
    and prevents duplicate scan spamming.
    """

    def __init__(self, lifecycle_engine: SessionLifecycleEngine):
        self.lifecycle_engine = lifecycle_engine

        # In-memory stores for Phase 3:
        # student_id -> { "roll_number": "4MN24CI014", "enrolled_sections": [...] }
        self.enrolled_students: dict[str, dict[str, Any]] = {}
        # credential_key (hash/barcode/rfid) -> student_id
        self.credential_registry: dict[str, str] = {}
        # session_id -> list of identification attempts
        self.identification_attempts: dict[str, list[dict[str, Any]]] = {}
        # (session_id, student_id) -> last attempt timestamp
        self.recent_attempts: dict[tuple[str, str], datetime] = {}

    def register_student(
        self,
        student_id: str,
        roll_number: str,
        rfid_hash: str | None = None,
        barcode_payload: str | None = None,
        enrolled_offering_ids: list[str] | None = None,
    ) -> None:
        """Registers student enrollment and credential mappings."""
        self.enrolled_students[student_id] = {
            "student_id": student_id,
            "roll_number": roll_number,
            "offerings": enrolled_offering_ids or [],
        }
        if rfid_hash:
            self.credential_registry[f"rfid:{rfid_hash}"] = student_id
        if barcode_payload:
            self.credential_registry[f"barcode:{barcode_payload}"] = student_id

    def record_identification_attempt(
        self,
        client_event_id: str,
        session_id: str,
        channel: str,  # 'RFID', 'BARCODE', 'FACE'
        credential_token: str,  # rfid hash, barcode string, or matched student UUID from face
        confidence_score: float = 1.0,
        liveness_score: float = 1.0,
        liveness_outcome: str = "NOT_APPLICABLE",
        timestamp: datetime | None = None,
    ) -> dict[str, Any]:
        """
        Processes a raw identification event during an ongoing class.
        Verifies active lecture status and student enrollment.
        """
        session = self.lifecycle_engine._get_session(session_id)

        # INVARIANT: Only accept identification when faculty has arrived or class is in progress
        if session["state"] not in (SessionState.FACULTY_ARRIVED, SessionState.IN_PROGRESS):
            raise ValueError(
                f"Cannot record attendance: Session {session_id} is in state {session['state'].value}. Must be FACULTY_ARRIVED or IN_PROGRESS."
            )

        now = timestamp.astimezone(UTC) if timestamp else datetime.now(UTC)

        # Resolve student identity based on channel
        matched_student_id: str | None = None
        if channel == "FACE":
            matched_student_id = (
                credential_token if credential_token in self.enrolled_students else None
            )
        elif channel == "RFID":
            matched_student_id = self.credential_registry.get(f"rfid:{credential_token}")
        elif channel == "BARCODE":
            matched_student_id = self.credential_registry.get(f"barcode:{credential_token}")

        is_unknown = matched_student_id is None
        is_enrolled = False
        if matched_student_id:
            student_info = self.enrolled_students.get(matched_student_id, {})
            is_enrolled = session["offering_id"] in student_info.get("offerings", [])

        # Rapid scan debounce (same student within 5 seconds in same session)
        if matched_student_id:
            debounce_key = (session_id, matched_student_id)
            if debounce_key in self.recent_attempts:
                last_time = self.recent_attempts[debounce_key]
                if (now - last_time).total_seconds() < 5.0:
                    logger.debug(
                        "Debounced duplicate scan for student %s in session %s",
                        matched_student_id,
                        session_id,
                    )
                    return {
                        "attempt_id": client_event_id,
                        "session_id": session_id,
                        "status": "DUPLICATE_DEBOUNCED",
                        "matched_student_id": matched_student_id,
                    }
            self.recent_attempts[debounce_key] = now

        attempt_record = {
            "attempt_id": client_event_id,
            "session_id": session_id,
            "channel": channel,
            "credential_token": credential_token,
            "matched_student_id": matched_student_id,
            "is_matched": not is_unknown,
            "is_enrolled": is_enrolled,
            "confidence_score": confidence_score,
            "liveness_score": liveness_score,
            "liveness_outcome": liveness_outcome,
            "recorded_at_utc": now.isoformat(),
            "status": "RECORDED" if (not is_unknown and is_enrolled) else "EXCEPTION",
        }

        if session_id not in self.identification_attempts:
            self.identification_attempts[session_id] = []
        self.identification_attempts[session_id].append(attempt_record)

        logger.info(
            "Recorded %s attempt for session %s: matched_student=%s, status=%s",
            channel,
            session_id,
            matched_student_id,
            attempt_record["status"],
        )
        return attempt_record

    def get_session_attempts(self, session_id: str) -> list[dict[str, Any]]:
        return self.identification_attempts.get(session_id, [])
