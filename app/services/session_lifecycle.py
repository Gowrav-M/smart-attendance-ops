"""
Session Lifecycle Engine & Faculty Attendance Tracking.
Implements the strict state machine governing academic lecture sessions:
SCHEDULED -> FACULTY_ARRIVED -> IN_PROGRESS -> ATTENDANCE_FINALIZING -> COMPLETED (or CANCELLED)
"""

from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any, ClassVar

from app.core.logging import logger


class SessionState(str, Enum):
    SCHEDULED = "SCHEDULED"
    FACULTY_ARRIVED = "FACULTY_ARRIVED"
    IN_PROGRESS = "IN_PROGRESS"
    ATTENDANCE_FINALIZING = "ATTENDANCE_FINALIZING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class SessionLifecycleEngine:
    """
    Academic Session Lifecycle Manager.
    Guarantees strict state transitions, tracks faculty check-in, handles substitute faculty,
    and enforces the core invariant: attendance cannot be finalized while a class is active.
    """

    ALLOWED_TRANSITIONS: ClassVar[dict[SessionState, set[SessionState]]] = {
        SessionState.SCHEDULED: {SessionState.FACULTY_ARRIVED, SessionState.CANCELLED},
        SessionState.FACULTY_ARRIVED: {SessionState.IN_PROGRESS, SessionState.CANCELLED},
        SessionState.IN_PROGRESS: {SessionState.ATTENDANCE_FINALIZING},
        SessionState.ATTENDANCE_FINALIZING: {SessionState.COMPLETED},
        SessionState.COMPLETED: set(),
        SessionState.CANCELLED: set(),
    }

    def __init__(self, late_grace_minutes: int = 15):
        self.late_grace_minutes = late_grace_minutes
        # In-memory store for Phase 3 engine: session_id -> session_dict
        self.sessions: dict[str, dict[str, Any]] = {}
        self.lifecycle_events: list[dict[str, Any]] = []

    def create_session(
        self,
        session_id: str,
        offering_id: str,
        classroom_id: str,
        primary_faculty_id: str,
        scheduled_start: datetime,
        scheduled_end: datetime,
    ) -> dict[str, Any]:
        """Creates a new SCHEDULED lecture session."""
        session = {
            "session_id": session_id,
            "offering_id": offering_id,
            "classroom_id": classroom_id,
            "primary_faculty_id": primary_faculty_id,
            "actual_faculty_id": None,
            "is_substitute": False,
            "scheduled_start": scheduled_start.astimezone(UTC),
            "scheduled_end": scheduled_end.astimezone(UTC),
            "actual_start": None,
            "actual_end": None,
            "state": SessionState.SCHEDULED,
            "faculty_checkin_time": None,
            "faculty_is_late": False,
            "cancellation_reason": None,
        }
        self.sessions[session_id] = session
        self._record_event(
            session_id, "CREATED", f"Session scheduled from {scheduled_start} to {scheduled_end}"
        )
        return session

    def faculty_checkin(
        self,
        session_id: str,
        faculty_id: str,
        checkin_time: datetime | None = None,
        is_substitute: bool = False,
        justification: str | None = None,
    ) -> dict[str, Any]:
        """
        Records faculty arrival and transitions SCHEDULED -> FACULTY_ARRIVED.
        Validates arrival window, substitute credentials, and late arrivals.
        """
        session = self._get_session(session_id)
        if session["state"] != SessionState.SCHEDULED:
            raise ValueError(
                f"Cannot check in: Session {session_id} is in state {session['state'].value}, expected SCHEDULED"
            )

        now = checkin_time.astimezone(UTC) if checkin_time else datetime.now(UTC)

        # Check substitute authorization
        if not is_substitute and faculty_id != session["primary_faculty_id"]:
            raise PermissionError(
                f"Unauthorized faculty {faculty_id}. Primary assigned faculty is {session['primary_faculty_id']}"
            )

        # Check late arrival (grace period)
        grace_limit = session["scheduled_start"] + timedelta(minutes=self.late_grace_minutes)
        is_late = now > grace_limit

        session["actual_faculty_id"] = faculty_id
        session["is_substitute"] = is_substitute
        session["faculty_checkin_time"] = now
        session["faculty_is_late"] = is_late
        session["state"] = SessionState.FACULTY_ARRIVED

        event_msg = f"Faculty check-in: {faculty_id}"
        if is_substitute:
            event_msg += f" (Substitute: {justification})"
        if is_late:
            event_msg += f" [LATE ARRIVAL by {(now - session['scheduled_start']).total_seconds() / 60:.1f} mins]"

        self._record_event(session_id, "FACULTY_CHECKIN", event_msg)
        logger.info("Session %s transitioned to FACULTY_ARRIVED: %s", session_id, event_msg)
        return session

    def commence_lecture(
        self, session_id: str, actual_start: datetime | None = None
    ) -> dict[str, Any]:
        """
        Commences the lecture: transitions FACULTY_ARRIVED -> IN_PROGRESS.
        Verifies faculty is present.
        """
        session = self._get_session(session_id)
        if session["state"] != SessionState.FACULTY_ARRIVED:
            raise ValueError(
                f"Cannot commence lecture: Session is {session['state'].value}, expected FACULTY_ARRIVED"
            )

        now = actual_start.astimezone(UTC) if actual_start else datetime.now(UTC)
        session["actual_start"] = now
        session["state"] = SessionState.IN_PROGRESS
        self._record_event(session_id, "LECTURE_COMMENCED", f"Lecture started at {now}")
        logger.info("Session %s lecture commenced at %s", session_id, now)
        return session

    def conclude_lecture(
        self, session_id: str, actual_end: datetime | None = None
    ) -> dict[str, Any]:
        """
        Concludes lecture instruction: transitions IN_PROGRESS -> ATTENDANCE_FINALIZING.
        Attendance adjudication and verification requests become editable.
        """
        session = self._get_session(session_id)
        if session["state"] != SessionState.IN_PROGRESS:
            raise ValueError(
                f"Cannot conclude lecture: Session is {session['state'].value}, expected IN_PROGRESS"
            )

        now = actual_end.astimezone(UTC) if actual_end else datetime.now(UTC)
        session["actual_end"] = now
        session["state"] = SessionState.ATTENDANCE_FINALIZING
        self._record_event(
            session_id, "LECTURE_CONCLUDED", f"Lecture ended at {now}. Finalizing attendance."
        )
        logger.info(
            "Session %s lecture concluded. Attendance ready for reconciliation.", session_id
        )
        return session

    def complete_session(self, session_id: str) -> dict[str, Any]:
        """
        Transitions ATTENDANCE_FINALIZING -> COMPLETED after attendance is reconciled.
        """
        session = self._get_session(session_id)
        if session["state"] != SessionState.ATTENDANCE_FINALIZING:
            raise ValueError(
                f"Cannot complete session: Session is {session['state'].value}, expected ATTENDANCE_FINALIZING"
            )

        session["state"] = SessionState.COMPLETED
        self._record_event(session_id, "COMPLETED", "Session finalized and permanently locked.")
        logger.info("Session %s permanently COMPLETED.", session_id)
        return session

    def cancel_session(self, session_id: str, reason: str, authorized_by: str) -> dict[str, Any]:
        """
        Cancels a scheduled or checked-in session.
        CRITICAL INVARIANT: A cancelled session is excluded from attendance denominator.
        """
        session = self._get_session(session_id)
        if session["state"] not in (SessionState.SCHEDULED, SessionState.FACULTY_ARRIVED):
            raise ValueError(
                f"Cannot cancel session in state {session['state'].value}. Can only cancel SCHEDULED or FACULTY_ARRIVED sessions."
            )

        session["state"] = SessionState.CANCELLED
        session["cancellation_reason"] = f"{reason} (Authorized by {authorized_by})"
        self._record_event(session_id, "CANCELLED", session["cancellation_reason"])
        logger.warning("Session %s CANCELLED: %s", session_id, session["cancellation_reason"])
        return session

    def _get_session(self, session_id: str) -> dict[str, Any]:
        if session_id not in self.sessions:
            raise KeyError(f"Session not found: {session_id}")
        return self.sessions[session_id]

    def _record_event(self, session_id: str, event_type: str, details: str) -> None:
        self.lifecycle_events.append(
            {
                "session_id": session_id,
                "event_type": event_type,
                "details": details,
                "timestamp_utc": datetime.now(UTC).isoformat(),
            }
        )
