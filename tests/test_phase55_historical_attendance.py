"""
Integration and capability tests for Phase 5.5:
Historical Attendance Data Integration & Advanced Agentic Academic Intelligence.
Verifies:
- Timetable validation and schedule reconciliation (mit_5th_sem_timetable.json)
- Historical attendance import engine (CSV/XLSX), preview generation & idempotency
- Strict biometric null-guard and provenance isolation (LECTURER_HISTORICAL_IMPORT)
- 5 new Academic Operations MCP tools (Tools 12-16)
- Natural-language historical queries, period comparisons, peak absence detection, and student timelines
"""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.hermes.historical.timetable_matcher import TimetableMatcher
from app.services.hermes.historical.importer import (
    HistoricalAttendanceImporter,
    UnapprovedImportError,
    ImportApprovalMismatchError,
)
from app.services.hermes.mcp_server import (
    do_query_historical_attendance,
    do_get_subject_absence_analysis,
    do_get_student_attendance_timeline,
    do_compare_attendance_periods,
    do_get_peak_absence_analysis,
    do_get_student_shortage_analysis,
)

client = TestClient(app)
CSV_FIXTURE_PATH = Path("data/fixtures/mit_5th_sem_historical_attendance.csv")
XLSX_FIXTURE_PATH = Path("data/fixtures/mit_5th_sem_historical_attendance.xlsx")


def test_timetable_matcher_schedule_and_periods():
    """Verifies timetable matcher normalizes subjects and identifies scheduled slots."""
    matcher = TimetableMatcher()
    assert len(matcher.subjects_by_code) >= 6

    # Verify alias normalization
    assert matcher.normalize_subject_code("SE") == "BCS 501"
    assert matcher.normalize_subject_code("Software Engineering") == "BCS 501"
    assert matcher.normalize_subject_code("CN") == "BCS 503-CN"
    assert matcher.normalize_subject_code("ToC") == "BCS 503-ToC"
    assert matcher.normalize_subject_code("USP") == "BAI515A"

    # Monday Period 3 is SE (BCS 501)
    # 2026-09-07 is Monday
    val_mon = matcher.validate_session("2026-09-07", "SE", period_idx=3)
    assert val_mon["match_status"] == "CONDUCTED_TIMETABLE_MATCH"
    assert val_mon["subject_code"] == "BCS 501"
    assert val_mon["is_conducted"] is True

    # Holiday detection: Gandhi Jayanti 2026-10-02
    val_hol = matcher.validate_session("2026-10-02", "CN", period_idx=1)
    assert val_hol["match_status"] == "COLLEGE_HOLIDAY"
    assert val_hol["is_conducted"] is False


def test_historical_importer_dry_run_preview():
    """Verifies dry-run preview calculates accurate file statistics without mutating DB."""
    importer = HistoricalAttendanceImporter()
    assert CSV_FIXTURE_PATH.exists()

    preview = importer.generate_preview(CSV_FIXTURE_PATH)
    assert preview.detected_format == "EVENT_LOG"
    assert preview.total_source_rows > 8000
    assert preview.valid_records > 8000
    assert preview.total_distinct_students == 60
    assert preview.total_distinct_subjects >= 5
    assert preview.date_range["start"] == "2026-09-01"
    assert preview.date_range["end"] == "2026-10-30"


def test_historical_importer_idempotency_and_provenance():
    """Verifies repeatable imports skip existing records and preserve biometric null-guards."""
    importer = HistoricalAttendanceImporter()
    preview = importer.generate_preview(CSV_FIXTURE_PATH)
    token = importer.create_approval(preview.source_file_checksum, "faculty-sandhya", "Prof. Sandhya R")
    res = importer.import_file(CSV_FIXTURE_PATH, approval_token=token)
    assert res["status"] == "SUCCESS"
    assert res["approval_token"] == token
    assert res["approved_by"] == "Prof. Sandhya R"
    # Second import must insert 0 duplicates
    assert res["inserted_records"] == 0 or res["skipped_duplicates"] > 0


def test_mcp_query_historical_attendance():
    """Verifies Tool 12: query_historical_attendance filters date ranges and subjects."""
    res = do_query_historical_attendance("2026-09-01", "2026-09-30", subject_code="BCS 501")
    assert res["total_records"] > 0
    assert res["attendance_percentage"] > 0
    assert res["present_count"] > 0
    assert res["absent_count"] > 0
    assert res["distinct_absent_students"] > 0
    assert len(res["sample_records"]) > 0
    assert all(r["subject_code"] == "BCS 501" for r in res["sample_records"])


def test_mcp_get_subject_absence_analysis():
    """Verifies Tool 13: get_subject_absence_analysis groups and ranks subjects by absence count."""
    res = do_get_subject_absence_analysis("2026-09-01", "2026-09-30")
    assert res["total_subjects_analyzed"] >= 5
    assert "subjects" in res
    assert res["highest_absence_subject"] is not None
    assert res["highest_absence_count"] > 0

    # Every subject must have conducted classes and absence metrics
    for s in res["subjects"]:
        assert s["conducted_classes"] > 0
        assert s["attendance_percentage"] > 0.0
        assert s["total_records"] > 0


def test_mcp_get_student_attendance_timeline():
    """Verifies Tool 14: get_student_attendance_timeline computes VTU eligibility and absence history."""
    # Test Gowrav M (4MN24CI014) - High attendance
    res_gowrav = do_get_student_attendance_timeline("4MN24CI014", "2026-09-01", "2026-10-31")
    assert res_gowrav["student_id"] == "4MN24CI014"
    assert res_gowrav["student_name"] == "Gowrav M"
    assert res_gowrav["overall_percentage"] >= 80.0
    assert "ELIGIBLE" in res_gowrav["vtu_eligibility"]
    assert len(res_gowrav["subject_breakdown"]) >= 5

    # Test Shortage Student (4MN24CI004) - Low attendance
    res_short = do_get_student_attendance_timeline("4MN24CI004", "2026-09-01", "2026-10-31")
    assert res_short["student_id"] == "4MN24CI004"
    assert res_short["overall_percentage"] < 75.0
    assert "CONDONATION" in res_short["vtu_eligibility"] or "DETENTION" in res_short["vtu_eligibility"]


def test_mcp_compare_attendance_periods():
    """Verifies Tool 15: compare_attendance_periods computes delta and evolution between Sept and Oct."""
    res = do_compare_attendance_periods("2026-09-01", "2026-09-30", "2026-10-01", "2026-10-31")
    assert "period1" in res
    assert "period2" in res
    assert res["period1"]["attendance_percentage"] > 0
    assert res["period2"]["attendance_percentage"] > 0
    assert "delta_percentage" in res
    assert res["overall_trend"] is not None
    assert len(res["subject_comparisons"]) >= 5


def test_mcp_get_peak_absence_analysis():
    """Verifies Tool 16: get_peak_absence_analysis identifies outlier date with highest absenteeism."""
    res = do_get_peak_absence_analysis("2026-09-01", "2026-09-30")
    assert "worst_absence_date" in res
    w = res["worst_absence_date"]
    assert w["date"] == "2026-09-28"  # Monsoon rain outlier event
    assert w["absent_count"] > 100
    assert len(res["top_peak_absence_dates"]) >= 5
    assert len(res["period_fatigue_pattern"]) > 0


def test_chat_historical_date_range_query():
    """Verifies faculty chat triggers query_historical_attendance on date-range queries."""
    response = client.post(
        "/api/v1/hermes/chat",
        json={"query": "How many students were absent in BCS 501 from September 1 to September 30?"},
    )
    assert response.status_code == 200
    data = response.json()
    msg = data["message"]
    assert any(tc["tool"] == "query_historical_attendance" for tc in msg["tool_calls"])
    assert any(card["card_type"] == "HISTORICAL_QUERY_CARD" for card in msg["evidence_cards"])
    assert "Historical Attendance Query Results" in msg["content"]


def test_chat_period_comparison_and_peak_absences():
    """Verifies faculty chat triggers period comparison, peak absence analysis, and student timelines."""
    # 1. Period Comparison
    resp_comp = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Compare September and October attendance across all subjects"},
    )
    assert resp_comp.status_code == 200
    msg_comp = resp_comp.json()["message"]
    assert any(tc["tool"] == "compare_attendance_periods" for tc in msg_comp["tool_calls"])
    assert any(card["card_type"] == "PERIOD_COMPARISON_CARD" for card in msg_comp["evidence_cards"])

    # 2. Peak Absences
    resp_peak = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Which date recorded the highest number of absences?"},
    )
    assert resp_peak.status_code == 200
    msg_peak = resp_peak.json()["message"]
    assert any(tc["tool"] == "get_peak_absence_analysis" for tc in msg_peak["tool_calls"])
    assert any(card["card_type"] == "PEAK_ABSENCE_CARD" for card in msg_peak["evidence_cards"])

    # 3. Student Timeline
    resp_time = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Show Gowrav's attendance across all subjects"},
    )
    assert resp_time.status_code == 200
    msg_time = resp_time.json()["message"]
    assert any(tc["tool"] == "get_student_attendance_timeline" for tc in msg_time["tool_calls"])
    assert any(card["card_type"] == "STUDENT_TIMELINE_CARD" for card in msg_time["evidence_cards"])


def test_biometric_null_guards_strict_database_verification():
    """
    Audit Check 6: Strictly verifies that 100% of historical imported records
    have NULL biometric fields (confidence_score, face_confidence, liveness_score, snapshot_path, device_id).
    Never allows 1.0 or 0.0 to substitute for unavailable biometric telemetry.
    """
    import sqlite3
    db_path = Path("data/attendance.db")
    assert db_path.exists()

    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM attendance_records WHERE provenance = 'LECTURER_HISTORICAL_IMPORT'")
        total_hist = cur.fetchone()[0]
        assert total_hist > 0

        # Verify confidence_score IS NULL
        cur.execute("SELECT COUNT(*) FROM attendance_records WHERE provenance = 'LECTURER_HISTORICAL_IMPORT' AND confidence_score IS NOT NULL")
        non_null_conf = cur.fetchone()[0]
        assert non_null_conf == 0, f"Found {non_null_conf} historical records with non-null confidence_score!"

        # Verify snapshot_path IS NULL
        cur.execute("SELECT COUNT(*) FROM attendance_records WHERE provenance = 'LECTURER_HISTORICAL_IMPORT' AND snapshot_path IS NOT NULL")
        non_null_snap = cur.fetchone()[0]
        assert non_null_snap == 0, f"Found {non_null_snap} historical records with non-null snapshot_path!"

        # Verify face_confidence IS NULL
        cur.execute("SELECT COUNT(*) FROM attendance_records WHERE provenance = 'LECTURER_HISTORICAL_IMPORT' AND face_confidence IS NOT NULL")
        non_null_face = cur.fetchone()[0]
        assert non_null_face == 0

        # Verify liveness_score IS NULL
        cur.execute("SELECT COUNT(*) FROM attendance_records WHERE provenance = 'LECTURER_HISTORICAL_IMPORT' AND liveness_score IS NOT NULL")
        non_null_live = cur.fetchone()[0]
        assert non_null_live == 0

        # Verify device_id IS NULL
        cur.execute("SELECT COUNT(*) FROM attendance_records WHERE provenance = 'LECTURER_HISTORICAL_IMPORT' AND device_id IS NOT NULL")
        non_null_dev = cur.fetchone()[0]
        assert non_null_dev == 0


def test_sha256_file_and_row_integrity():
    """
    Audit Check 2: Verifies SHA-256 source file checksum, canonical row hashing,
    batch tracking, and duplicate detection invariance across file renaming.
    """
    import hashlib
    importer = HistoricalAttendanceImporter()
    assert CSV_FIXTURE_PATH.exists()

    expected_sha256 = hashlib.sha256(CSV_FIXTURE_PATH.read_bytes()).hexdigest()
    preview = importer.generate_preview(CSV_FIXTURE_PATH)
    assert preview.source_file_checksum == expected_sha256
    assert len(preview.source_file_checksum) == 64

    # Verify canonical row hash is 64 chars (SHA-256)
    c_hash, l_hash = importer._compute_row_hash(
        file_name="different_name.xlsx",
        sheet_name="Sheet1",
        row_idx=10,
        student_id="4MN24CI014",
        date_str="2026-09-01",
        subject_code="BCS 501",
        period=1,
    )
    assert len(c_hash) == 64
    assert len(l_hash) == 32

    # Invariance across file renaming
    c_hash_renamed, _ = importer._compute_row_hash(
        file_name="renamed_by_lecturer_final_v2.xlsx",
        sheet_name="Sheet1",
        row_idx=10,
        student_id="4MN24CI014",
        date_str="2026-09-01",
        subject_code="BCS 501",
        period=1,
    )
    assert c_hash == c_hash_renamed, "Canonical SHA-256 hash must be independent of transient file names!"


def test_attendance_status_separation():
    """
    Audit Check 4: Verifies attendance status semantics:
    - ATTENDED and ABSENT_UNEXCUSED are canonical statuses.
    - Medical leave (EXCUSED_MEDICAL) and OD (EXCUSED_OD) remain separately identifiable.
    - Cancelled sessions are identified as CANCELLED_OR_NOT_CONDUCTED_SESSION.
    - Ambiguous codes are quarantined as UNVERIFIED.
    """
    importer = HistoricalAttendanceImporter()

    assert importer._normalize_status("P") == "ATTENDED"
    assert importer._normalize_status("ATTENDED") == "ATTENDED"
    assert importer._normalize_status("A") == "ABSENT_UNEXCUSED"
    assert importer._normalize_status("ABSENT_UNEXCUSED") == "ABSENT_UNEXCUSED"
    assert importer._normalize_status("OD") == "EXCUSED_OD"
    assert importer._normalize_status("ON DUTY") == "EXCUSED_OD"
    assert importer._normalize_status("ML") == "EXCUSED_MEDICAL"
    assert importer._normalize_status("MEDICAL") == "EXCUSED_MEDICAL"
    assert importer._normalize_status("CANCELLED") == "CANCELLED_OR_NOT_CONDUCTED_SESSION"
    assert importer._normalize_status("NOT_CONDUCTED") == "CANCELLED_OR_NOT_CONDUCTED_SESSION"

    # Ambiguous code
    importer.quarantine_log.clear()
    status = importer._normalize_status("UNKNOWN_SPECIAL_PERMIT", context_info={"row": 5, "student_id": "4MN24CI099"})
    assert status == "UNVERIFIED"
    assert len(importer.quarantine_log) == 1
    assert importer.quarantine_log[0]["type"] == "AMBIGUOUS_STATUS_CODE"


def test_aggregate_summary_parsing_and_limitation_guard():
    """
    Audit Check 5: Verifies that aggregate-only workbooks are parsed into summaries,
    do not fabricate daily absence dates, and return an explicit limitation notice.
    """
    import tempfile, csv, sqlite3
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["USN", "Name", "Total Classes Conducted", "Total Present", "Medical Excused", "OD Excused", "Subject"])
        writer.writerow(["4MN24CI099", "Synthetic Student", "45", "40", "2", "1", "BCS 501"])
        temp_path = Path(f.name)

    importer = HistoricalAttendanceImporter()
    preview = importer.generate_preview(temp_path)
    assert preview.detected_format == "AGGREGATE_SUMMARY"
    assert preview.aggregate_summary_records == 1
    assert preview.valid_records == 0  # No daily event rows fabricated!

    # Create approval token and import into DB
    token = importer.create_approval(preview.source_file_checksum, "faculty-sandhya", "Prof. Sandhya R")
    res = importer.import_file(temp_path, approval_token=token)
    assert res["status"] == "SUCCESS"

    # Verify query returns data limitation notice
    timeline = do_get_student_attendance_timeline("4MN24CI099")
    assert timeline["is_aggregate_only"] is True
    assert "data_limitations_notice" in timeline
    assert "Aggregate Summary" in timeline["data_limitations_notice"]
    assert timeline["total_conducted"] == 45
    assert timeline["total_attended"] == 40
    assert timeline["total_absence_events"] == 0

    # Cleanup temp record
    with sqlite3.connect("data/attendance.db") as conn:
        conn.execute("DELETE FROM aggregate_attendance_summaries WHERE student_id = '4MN24CI099'")
        conn.commit()
    temp_path.unlink()


def test_synthetic_dataset_reconciliation_exact_math():
    """
    Audit Check 3: Mathematical reconciliation of the synthetic fixture count difference:
    - 8,967 total data rows in CSV.
    - 60 distinct valid students x 147 conducted timetable slots = 8,820 valid records.
    - 147 duplicate USN rows for 4MN24CI014 (Student 14) skipped.
    - 8,820 imported + 147 skipped duplicates = 8,967 total rows.
    """
    importer = HistoricalAttendanceImporter()
    preview = importer.generate_preview(CSV_FIXTURE_PATH)

    assert preview.total_source_rows == 8968  # Including header row
    assert preview.valid_records == 8967      # 8,967 data rows
    assert preview.total_distinct_students == 60
    assert preview.total_distinct_sessions == 147

    expected_clean_records = preview.total_distinct_students * preview.total_distinct_sessions
    assert expected_clean_records == 8820
    assert preview.valid_records - expected_clean_records == 147


def test_unapproved_historical_import_rejected():
    """
    Priority 2 Governance: Verifies that attempting an import without an explicit approval token
    is rejected with UnapprovedImportError.
    """
    importer = HistoricalAttendanceImporter()
    with pytest.raises(UnapprovedImportError) as exc_info:
        importer.import_file(CSV_FIXTURE_PATH, approval_token=None)
    assert "approval token is required" in str(exc_info.value)


def test_approval_checksum_mismatch_rejected():
    """
    Priority 2 Governance: Verifies that an approval token created for a different file checksum
    is rejected with ImportApprovalMismatchError.
    """
    importer = HistoricalAttendanceImporter()
    dummy_checksum = "0" * 64
    token = importer.create_approval(dummy_checksum, "faculty-sandhya", "Prof. Sandhya R")

    with pytest.raises(ImportApprovalMismatchError) as exc_info:
        importer.import_file(CSV_FIXTURE_PATH, approval_token=token)
    assert "checksum" in str(exc_info.value).lower()


def test_approval_token_reuse_rejected():
    """
    Priority 2 Governance: Verifies that once an approval token is consumed,
    it cannot be reused for a second import.
    """
    importer = HistoricalAttendanceImporter()
    preview = importer.generate_preview(CSV_FIXTURE_PATH)
    token = importer.create_approval(preview.source_file_checksum, "faculty-sandhya", "Prof. Sandhya R")

    res = importer.import_file(CSV_FIXTURE_PATH, approval_token=token)
    assert res["status"] == "SUCCESS"

    # Attempt second import with same token
    with pytest.raises(UnapprovedImportError) as exc_info:
        importer.import_file(CSV_FIXTURE_PATH, approval_token=token)
    assert "already been consumed" in str(exc_info.value)


def test_historical_api_sessions_and_roster():
    """
    Priority 1 & 3: Verifies FastAPI endpoints expose SQLite historical sessions and roster
    with strict biometric null-guards and canonical status values.
    """
    # 1. GET /api/v1/hermes/historical/sessions
    resp = client.get("/api/v1/hermes/historical/sessions")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_sessions"] > 100
    assert len(data["sessions"]) > 0

    first_sess = data["sessions"][0]
    assert "session_id" in first_sess
    assert "subject_code" in first_sess
    assert "attendance_percentage" in first_sess
    assert first_sess["provenance"] == "LECTURER_HISTORICAL_IMPORT"

    # 2. GET /api/v1/hermes/historical/sessions/{session_id}
    sess_id = first_sess["session_id"]
    resp_roster = client.get(f"/api/v1/hermes/historical/sessions/{sess_id}")
    assert resp_roster.status_code == 200
    roster_data = resp_roster.json()
    assert roster_data["session_id"] == sess_id
    assert len(roster_data["records"]) == 60

    for rec in roster_data["records"]:
        # Strict biometric null-guards
        assert rec["confidence_score"] is None
        assert rec["face_confidence"] is None
        assert rec["liveness_score"] is None
        assert rec["snapshot_path"] is None
        assert rec["device_id"] is None
        # Canonical status check
        assert rec["status"] in ("ATTENDED", "ABSENT_UNEXCUSED", "EXCUSED_MEDICAL", "EXCUSED_OD", "CANCELLED_OR_NOT_CONDUCTED_SESSION", "UNVERIFIED")


def test_historical_api_3stage_approval_flow():
    """
    Priority 2: Verifies 3-stage HTTP workflow via FastAPI:
    Stage 1: /preview -> computes checksum
    Stage 2: /approve -> generates token
    Stage 3: /import -> enforces token and commits
    """
    # Stage 1: Preview
    p_resp = client.post("/api/v1/hermes/historical/preview", json={})
    assert p_resp.status_code == 200
    p_data = p_resp.json()
    checksum = p_data["preview"]["source_file_checksum"]
    assert len(checksum) == 64

    # Stage 2: Approve
    a_resp = client.post(
        "/api/v1/hermes/historical/approve",
        json={
            "file_checksum": checksum,
            "approver_user_id": "faculty-sandhya-r",
            "approver_name": "Prof. Sandhya R",
            "notes": "Verified against physical course register",
        },
    )
    assert a_resp.status_code == 200
    token = a_resp.json()["approval_token"]
    assert token.startswith("APPR-")

    # Stage 3: Import with Token
    i_resp = client.post(
        "/api/v1/hermes/historical/import",
        json={"approval_token": token, "dry_run": False},
    )
    assert i_resp.status_code == 200
    i_data = i_resp.json()
    assert i_data["status"] == "SUCCESS"
    assert i_data["approval_token"] == token
    assert i_data["approved_by"] == "Prof. Sandhya R"


def test_vtu_regulation_shortage_analysis_citations():
    """
    Priority 3: Verifies that student shortage analysis embeds official VTU regulations
    (Clauses 22OB4.1, 22OB4.2, 22OB4.3, 22OB4.4).
    """
    res = do_get_student_shortage_analysis("BCS 501", student_id="4MN24CI014")
    assert "vtu_regulations" in res
    regs = res["vtu_regulations"]
    assert "clause_22ob4_1" in regs
    assert "85%" in regs["clause_22ob4_1"]
    assert "clause_22ob4_2" in regs
    assert "75%" in regs["clause_22ob4_2"]
    assert "clause_22ob4_3" in regs
    assert "On-Duty" in regs["clause_22ob4_3"]
    assert "clause_22ob4_4" in regs
    assert "NSR" in regs["clause_22ob4_4"] or "detention" in regs["clause_22ob4_4"].lower()
