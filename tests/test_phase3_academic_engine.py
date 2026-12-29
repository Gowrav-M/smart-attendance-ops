"""
Phase 3 Academic Attendance & Operations Intelligence Acceptance Test Suite.
Tests all 20 required acceptance criteria covering session lifecycle,
multi-modal student identification, faculty check-in, exceptions,
reconciliation invariants, and deterministic analytics.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.services.academic_intelligence import AcademicIntelligenceEngine
from app.services.attendance_reconciliation import AttendanceReconciliationEngine
from app.services.session_lifecycle import SessionLifecycleEngine, SessionState
from app.services.student_attendance_service import StudentAttendanceService


@pytest.fixture
def lifecycle_engine() -> SessionLifecycleEngine:
    return SessionLifecycleEngine(late_grace_minutes=15)


@pytest.fixture
def student_service(lifecycle_engine: SessionLifecycleEngine) -> StudentAttendanceService:
    service = StudentAttendanceService(lifecycle_engine)
    # Register real student scanned from MIT Thandavapura card: 4MN24CI014
    service.register_student(
        student_id="stud-4mn24ci014",
        roll_number="4MN24CI014",
        rfid_hash="a" * 64,
        barcode_payload="4MN24CI014",
        enrolled_offering_ids=["offering-cs503-cn"],
    )
    # Register second student
    service.register_student(
        student_id="stud-bob-002",
        roll_number="4MN24CI002",
        rfid_hash="b" * 64,
        barcode_payload="4MN24CI002",
        enrolled_offering_ids=["offering-cs503-cn"],
    )
    return service


@pytest.fixture
def reconciliation_engine(
    lifecycle_engine: SessionLifecycleEngine, student_service: StudentAttendanceService
) -> AttendanceReconciliationEngine:
    return AttendanceReconciliationEngine(lifecycle_engine, student_service)


@pytest.fixture
def intelligence_engine(
    lifecycle_engine: SessionLifecycleEngine,
    reconciliation_engine: AttendanceReconciliationEngine,
) -> AcademicIntelligenceEngine:
    return AcademicIntelligenceEngine(lifecycle_engine, reconciliation_engine)


# ============================================================================
# TESTS 1-5: MULTI-MODAL IDENTIFICATION & CREDENTIAL VALIDATION
# ============================================================================


def test_01_successful_face_verification(
    lifecycle_engine: SessionLifecycleEngine, student_service: StudentAttendanceService
):
    """Test 1: Successful face verification during active lecture."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-01", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-01", "fac-sandhya")
    lifecycle_engine.commence_lecture("sess-01")

    att = student_service.record_identification_attempt(
        client_event_id="evt-face-01",
        session_id="sess-01",
        channel="FACE",
        credential_token="stud-4mn24ci014",
        confidence_score=0.94,
        liveness_score=0.92,
        liveness_outcome="BONA_FIDE",
    )
    assert att["status"] == "RECORDED"
    assert att["is_matched"] is True
    assert att["is_enrolled"] is True
    assert att["matched_student_id"] == "stud-4mn24ci014"


def test_02_successful_rfid_verification(
    lifecycle_engine: SessionLifecycleEngine, student_service: StudentAttendanceService
):
    """Test 2: Successful RFID badge tap verification."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-02", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-02", "fac-sandhya")
    lifecycle_engine.commence_lecture("sess-02")

    att = student_service.record_identification_attempt(
        client_event_id="evt-rfid-01",
        session_id="sess-02",
        channel="RFID",
        credential_token="a" * 64,
    )
    assert att["status"] == "RECORDED"
    assert att["matched_student_id"] == "stud-4mn24ci014"


def test_03_successful_barcode_verification_mit_card(
    lifecycle_engine: SessionLifecycleEngine, student_service: StudentAttendanceService
):
    """Test 3: Successful physical college ID barcode scan for 4MN24CI014."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-03", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-03", "fac-sandhya")
    lifecycle_engine.commence_lecture("sess-03")

    att = student_service.record_identification_attempt(
        client_event_id="evt-barcode-01",
        session_id="sess-03",
        channel="BARCODE",
        credential_token="4MN24CI014",
    )
    assert att["status"] == "RECORDED"
    assert att["matched_student_id"] == "stud-4mn24ci014"


def test_04_unknown_student_rejection(
    lifecycle_engine: SessionLifecycleEngine, student_service: StudentAttendanceService
):
    """Test 4: Unknown unregistered credential flagged as EXCEPTION."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-04", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-04", "fac-sandhya")
    lifecycle_engine.commence_lecture("sess-04")

    att = student_service.record_identification_attempt(
        client_event_id="evt-unknown-01",
        session_id="sess-04",
        channel="BARCODE",
        credential_token="UNKNOWN-BARCODE-999",
    )
    assert att["status"] == "EXCEPTION"
    assert att["is_matched"] is False
    assert att["matched_student_id"] is None


def test_05_duplicate_identification_debounced(
    lifecycle_engine: SessionLifecycleEngine, student_service: StudentAttendanceService
):
    """Test 5: Rapid repeated identification attempts for the same student are debounced."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-05", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-05", "fac-sandhya")
    lifecycle_engine.commence_lecture("sess-05")

    att1 = student_service.record_identification_attempt(
        client_event_id="evt-01",
        session_id="sess-05",
        channel="BARCODE",
        credential_token="4MN24CI014",
    )
    assert att1["status"] == "RECORDED"

    # Immediate second scan
    att2 = student_service.record_identification_attempt(
        client_event_id="evt-02",
        session_id="sess-05",
        channel="BARCODE",
        credential_token="4MN24CI014",
    )
    assert att2["status"] == "DUPLICATE_DEBOUNCED"


# ============================================================================
# TESTS 6-11: FACULTY LIFECYCLE & SESSION STATE INVARIANTS
# ============================================================================


def test_06_teacher_checkin_transition(lifecycle_engine: SessionLifecycleEngine):
    """Test 6: Valid faculty check-in transitions session SCHEDULED -> FACULTY_ARRIVED."""
    now = datetime.now(UTC)
    sess = lifecycle_engine.create_session(
        "sess-06", "off-01", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    assert sess["state"] == SessionState.SCHEDULED

    checked_in = lifecycle_engine.faculty_checkin("sess-06", "fac-sandhya", now)
    assert checked_in["state"] == SessionState.FACULTY_ARRIVED
    assert checked_in["faculty_is_late"] is False


def test_07_delayed_teacher_arrival(lifecycle_engine: SessionLifecycleEngine):
    """Test 7: Faculty arrival past grace period (15m) flags late arrival."""
    start = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-07", "off-01", "room-502", "fac-sandhya", start, start + timedelta(hours=1)
    )

    # Arrives 20 minutes late
    late_time = start + timedelta(minutes=20)
    sess = lifecycle_engine.faculty_checkin("sess-07", "fac-sandhya", checkin_time=late_time)
    assert sess["faculty_is_late"] is True


def test_08_actual_class_commencement(lifecycle_engine: SessionLifecycleEngine):
    """Test 8: Class commencement transitions FACULTY_ARRIVED -> IN_PROGRESS."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-08", "off-01", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-08", "fac-sandhya")
    sess = lifecycle_engine.commence_lecture("sess-08", now + timedelta(minutes=2))
    assert sess["state"] == SessionState.IN_PROGRESS
    assert sess["actual_start"] is not None


def test_09_substitute_teacher_handling(lifecycle_engine: SessionLifecycleEngine):
    """Test 9: Authorized substitute faculty takes session when primary faculty is absent."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-09", "off-01", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )

    sess = lifecycle_engine.faculty_checkin(
        "sess-09",
        faculty_id="fac-abhilash",
        is_substitute=True,
        justification="Prof. Sandhya on medical leave",
    )
    assert sess["state"] == SessionState.FACULTY_ARRIVED
    assert sess["is_substitute"] is True
    assert sess["actual_faculty_id"] == "fac-abhilash"


def test_10_session_cancellation(lifecycle_engine: SessionLifecycleEngine):
    """Test 10: Session cancellation is recorded and excludes class."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-10", "off-01", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    sess = lifecycle_engine.cancel_session(
        "sess-10", reason="College Sports Day", authorized_by="Dean Academic"
    )
    assert sess["state"] == SessionState.CANCELLED
    assert "Sports Day" in sess["cancellation_reason"]


def test_11_unresolved_teacher_attendance(lifecycle_engine: SessionLifecycleEngine):
    """Test 11: Class without teacher check-in cannot commence."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-11", "off-01", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )

    with pytest.raises(ValueError, match="FACULTY_ARRIVED"):
        lifecycle_engine.commence_lecture("sess-11")


# ============================================================================
# TESTS 12-16: CORRECTIONS, RECONCILIATION & FINALIZATION INVARIANTS
# ============================================================================


def test_12_student_pending_exception(
    lifecycle_engine: SessionLifecycleEngine,
    reconciliation_engine: AttendanceReconciliationEngine,
):
    """Test 12: Student submits correction request, enters PENDING state."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-12", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    req = reconciliation_engine.submit_correction_request(
        "req-01", "sess-12", "stud-4mn24ci014", reason="Scanner glitch"
    )
    assert req["status"] == "PENDING"


def test_13_approved_exception(
    lifecycle_engine: SessionLifecycleEngine,
    reconciliation_engine: AttendanceReconciliationEngine,
):
    """Test 13: Authorized teacher approves correction request."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-13", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    reconciliation_engine.submit_correction_request(
        "req-02", "sess-13", "stud-4mn24ci014", claimed_status="PRESENT"
    )

    adj = reconciliation_engine.adjudicate_correction_request(
        "req-02",
        faculty_id="fac-sandhya",
        decision="APPROVED",
        justification="Verified presence on front bench",
    )
    assert adj["status"] == "APPROVED"
    assert adj["adjudicated_by"] == "fac-sandhya"


def test_14_rejected_exception(
    lifecycle_engine: SessionLifecycleEngine,
    reconciliation_engine: AttendanceReconciliationEngine,
):
    """Test 14: Teacher rejects illegitimate correction request."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-14", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    reconciliation_engine.submit_correction_request(
        "req-03", "sess-14", "stud-bob-002", claimed_status="PRESENT"
    )

    adj = reconciliation_engine.adjudicate_correction_request(
        "req-03",
        faculty_id="fac-sandhya",
        decision="REJECTED",
        justification="Student not seen in lecture hall",
    )
    assert adj["status"] == "REJECTED"


def test_15_unresolved_exception_at_finalization(
    lifecycle_engine: SessionLifecycleEngine,
    student_service: StudentAttendanceService,
    reconciliation_engine: AttendanceReconciliationEngine,
):
    """Test 15: Unresolved pending exception is NOT prematurely marked ABSENT."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-15", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-15", "fac-sandhya")
    lifecycle_engine.commence_lecture("sess-15")
    lifecycle_engine.conclude_lecture("sess-15")

    # Bob has pending correction request
    reconciliation_engine.submit_correction_request("req-04", "sess-15", "stud-bob-002")

    records = reconciliation_engine.reconcile_session_attendance(
        "sess-15", finalized_by_faculty_id="fac-sandhya"
    )
    bob_rec = next(r for r in records if r["student_id"] == "stud-bob-002")
    assert bob_rec["status"] == "PENDING_REVIEW"
    assert bob_rec["status"] != "ABSENT"


def test_16_absence_only_after_finalization(
    lifecycle_engine: SessionLifecycleEngine,
    student_service: StudentAttendanceService,
    reconciliation_engine: AttendanceReconciliationEngine,
):
    """Test 16: CRITICAL INVARIANT: Student cannot be marked ABSENT while class is active."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-16", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-16", "fac-sandhya")
    lifecycle_engine.commence_lecture("sess-16")

    # While IN_PROGRESS, final reconciliation must be blocked
    with pytest.raises(ValueError, match="ATTENDANCE_FINALIZING"):
        reconciliation_engine.reconcile_session_attendance(
            "sess-16", finalized_by_faculty_id="fac-sandhya"
        )

    # Only after conclude_lecture can finalization happen
    lifecycle_engine.conclude_lecture("sess-16")
    records = reconciliation_engine.reconcile_session_attendance(
        "sess-16", finalized_by_faculty_id="fac-sandhya"
    )
    assert len(records) == 2
    # Bob (who did not attend) is now authoritatively ABSENT
    bob_rec = next(r for r in records if r["student_id"] == "stud-bob-002")
    assert bob_rec["status"] == "ABSENT"


# ============================================================================
# TESTS 17-20: RECOVERY MATH, CANCELLATION & SECURITY CONSTRAINTS
# ============================================================================


def test_17_cancelled_class_excluded_from_attendance_denominator(
    lifecycle_engine: SessionLifecycleEngine,
    student_service: StudentAttendanceService,
    reconciliation_engine: AttendanceReconciliationEngine,
    intelligence_engine: AcademicIntelligenceEngine,
):
    """Test 17: Cancelled lectures are never counted in total lectures held."""
    now = datetime.now(UTC)
    # Session 1: Completed, student attended
    lifecycle_engine.create_session(
        "sess-17a", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-17a", "fac-sandhya")
    lifecycle_engine.commence_lecture("sess-17a")
    student_service.record_identification_attempt("evt-17a", "sess-17a", "BARCODE", "4MN24CI014")
    lifecycle_engine.conclude_lecture("sess-17a")
    reconciliation_engine.reconcile_session_attendance("sess-17a", "fac-sandhya")
    lifecycle_engine.complete_session("sess-17a")

    # Session 2: CANCELLED
    lifecycle_engine.create_session(
        "sess-17b", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.cancel_session(
        "sess-17b", reason="Heavy Rain Holiday", authorized_by="Principal"
    )

    stats = intelligence_engine.calculate_student_subject_attendance(
        "stud-4mn24ci014", "offering-cs503-cn"
    )
    assert stats["total_scheduled"] == 2
    assert stats["total_cancelled"] == 1
    assert stats["total_held"] == 1  # Denominator is 1, not 2!
    assert stats["classes_attended"] == 1
    assert stats["attendance_percentage"] == 100.0


def test_18_delayed_offline_event_synchronization(
    lifecycle_engine: SessionLifecycleEngine,
    student_service: StudentAttendanceService,
):
    """Test 18: Delayed offline event with historical timestamp processed safely."""
    start = datetime.now(UTC) - timedelta(minutes=45)
    lifecycle_engine.create_session(
        "sess-18", "offering-cs503-cn", "room-502", "fac-sandhya", start, start + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-18", "fac-sandhya", checkin_time=start)
    lifecycle_engine.commence_lecture("sess-18", actual_start=start + timedelta(minutes=2))

    # Event generated 40 mins ago and synced later
    event_time = start + timedelta(minutes=10)
    att = student_service.record_identification_attempt(
        client_event_id="evt-offline-01",
        session_id="sess-18",
        channel="BARCODE",
        credential_token="4MN24CI014",
        timestamp=event_time,
    )
    assert att["status"] == "RECORDED"
    assert att["matched_student_id"] == "stud-4mn24ci014"


def test_19_correct_subject_wise_shortage_calculations(
    lifecycle_engine: SessionLifecycleEngine,
    student_service: StudentAttendanceService,
    reconciliation_engine: AttendanceReconciliationEngine,
    intelligence_engine: AcademicIntelligenceEngine,
):
    """
    Test 19: Deterministic shortage & recovery math.
    Total held: 10 completed classes. Student attended 6 (60.0%).
    Required: 75.0%.
    Deterministic recovery formula: ceil(3*10 - 4*6) = 6 classes needed!
    """
    now = datetime.now(UTC)
    for i in range(10):
        s_id = f"sess-19-{i}"
        lifecycle_engine.create_session(
            s_id, "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
        )
        lifecycle_engine.faculty_checkin(s_id, "fac-sandhya")
        lifecycle_engine.commence_lecture(s_id)
        if i < 6:  # Attended first 6 classes
            student_service.record_identification_attempt(
                f"evt-19-{i}", s_id, "BARCODE", "4MN24CI014"
            )
        lifecycle_engine.conclude_lecture(s_id)
        reconciliation_engine.reconcile_session_attendance(s_id, "fac-sandhya")
        lifecycle_engine.complete_session(s_id)

    stats = intelligence_engine.calculate_student_subject_attendance(
        "stud-4mn24ci014", "offering-cs503-cn"
    )
    assert stats["total_held"] == 10
    assert stats["classes_attended"] == 6
    assert stats["attendance_percentage"] == 60.0
    assert stats["has_shortage"] is True
    # Formula: 3*10 - 4*6 = 6
    assert stats["consecutive_recovery_needed"] == 6

    # Verify mathematical accuracy: (6 + 6) / (10 + 6) = 12 / 16 = 75.0%
    recovered_percentage = (6 + stats["consecutive_recovery_needed"]) / (
        10 + stats["consecutive_recovery_needed"]
    )
    assert recovered_percentage >= 0.75


def test_20_unauthorized_attendance_modification(
    lifecycle_engine: SessionLifecycleEngine,
    student_service: StudentAttendanceService,
    reconciliation_engine: AttendanceReconciliationEngine,
):
    """Test 20: Unauthorized faculty cannot reconcile another teacher's lecture."""
    now = datetime.now(UTC)
    lifecycle_engine.create_session(
        "sess-20", "offering-cs503-cn", "room-502", "fac-sandhya", now, now + timedelta(hours=1)
    )
    lifecycle_engine.faculty_checkin("sess-20", "fac-sandhya")
    lifecycle_engine.commence_lecture("sess-20")
    lifecycle_engine.conclude_lecture("sess-20")

    # Unauthorized faculty 'fac-intruder' tries to finalize attendance
    with pytest.raises(PermissionError, match="Unauthorized"):
        reconciliation_engine.reconcile_session_attendance(
            "sess-20", finalized_by_faculty_id="fac-intruder"
        )
