"""
Test Suite for Phase 5.9.7: Timetable-Driven Date-Wise & Time-Wise Attendance Simulation.
Verifies complete dataset integrity, arithmetic counts, student consistency,
MCP simulation tools, and strict data isolation.
"""

import sys
sys.path.insert(0, ".")

import json
import sqlite3
from pathlib import Path
import pytest

from app.services.hermes.mcp_server import (
    do_get_present_students_today,
    do_get_attendance_by_date,
    do_get_student_daily_timeline,
    do_get_student_attendance_timeline,
    do_get_course_session_history,
    do_get_course_attendance_analysis,
    do_get_attendance_between_dates,
    do_get_weekly_attendance_summary,
    do_get_faculty_daily_attendance,
    do_get_attendance_by_time_slot,
    DEFAULT_DB_PATH,
)
from app.services.hermes.attendance_query_service import get_attendance_engine

DB_PATH = DEFAULT_DB_PATH
JSON_PATH = Path("web/src/lib/demo-simulation-data.json")

EXCLUDED_HOLIDAYS = [
    "2026-09-04",
    "2026-09-08",
    "2026-09-14",
    "2026-09-17",
    "2026-09-25",
    "2026-10-02",
    "2026-10-20",
    "2026-10-21",
]


def test_sqlite_simulation_arithmetic():
    """
    Verify exact session and attendance counts in SQLite reconstructed simulation dataset.
    Note: Validates the 202 reconstructed/simulated dataset sessions and 12,928 student records,
    never genuine conducted lectures.
    """
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM demo_simulated_sessions")
        session_count = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM demo_simulated_attendance")
        attendance_count = cur.fetchone()[0]

        cur.execute("SELECT COUNT(DISTINCT usn) FROM demo_simulated_attendance")
        student_count = cur.fetchone()[0]

    assert session_count == 202, f"Expected 202 simulated sessions, got {session_count}"
    assert attendance_count == 12928, f"Expected 12,928 simulated records, got {attendance_count}"
    assert student_count == 64, f"Expected 64 cohort students, got {student_count}"


def test_json_simulation_artifact():
    """Verify web client fast JSON artifact matches canonical reconstructed simulation counts."""
    assert JSON_PATH.exists(), "demo-simulation-data.json not found"
    with open(JSON_PATH, encoding="utf-8") as f:
        data = json.load(f)

    assert data["total_sessions"] == 202
    assert data["total_records"] == 12928
    assert len(data["sessions"]) == 202
    assert "DEMO SIMULATION" in data["disclaimer"]
    assert "NOT OFFICIAL ATTENDANCE" in data["disclaimer"]
    assert data["provenance"] in ("DEMO_SIMULATION_DATASET", "DEMO_SIMULATED")


def test_holiday_exclusions():
    """Verify that none of the 8 excluded holidays have simulated sessions."""
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        for holiday in EXCLUDED_HOLIDAYS:
            cur.execute("SELECT COUNT(*) FROM demo_simulated_sessions WHERE session_date = ?", (holiday,))
            count = cur.fetchone()[0]
            assert count == 0, f"Holiday {holiday} should have 0 sessions, found {count}"


def test_gowrav_m_100_percent_attendance():
    """Verify Gowrav M (4MN24CI014) has 100% attendance across all 202 simulated sessions."""
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*), SUM(CASE WHEN status = 'PRESENT' THEN 1 ELSE 0 END)
            FROM demo_simulated_attendance
            WHERE usn = '4MN24CI014'
            """
        )
        total, attended = cur.fetchone()

    assert total == 202, f"Gowrav M should have 202 simulated sessions, got {total}"
    assert attended == 202, f"Gowrav M should have 202 attended simulated sessions, got {attended}"


def test_official_tables_untouched():
    """Verify official IA1 tables are 100% isolated and unaltered for the 64 cohort students."""
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM aggregate_attendance_summaries WHERE student_id != '4MN24CI099'")
        ia1_count = cur.fetchone()[0]

    assert ia1_count == 384, f"Official IA1 summaries must be exactly 384 for the cohort, found {ia1_count}"


def test_hermes_today_tool():
    """Verify get_present_students_today returns non-teaching notice on non-academic days."""
    res = do_get_present_students_today("SIMULATION", "2026-11-15")
    assert res["data_provenance"] == "UNIFIED_ATTENDANCE_HISTORY"
    assert res["day_of_week"] == "Sunday"
    assert res["is_academic_day"] is False
    assert res["sessions_conducted"] == 0
    assert "No classes" in res["message"]


def test_hermes_attendance_by_date_tool():
    """Verify get_attendance_by_date returns Oct 15 timetable sessions and explicit provenance."""
    res = do_get_attendance_by_date("2026-10-15")
    assert res["data_provenance"] in ("SUPABASE_UNIFIED_AUTHORITATIVE", "SQLITE_OFFLINE_CACHE", "UNIFIED_ATTENDANCE_HISTORY")
    assert res["sessions_count"] == 4
    for s in res["sessions"]:
        assert s["total_enrolled"] == 64
        # Gowrav M is 100% present, so never in absent_students
        assert not any(a["usn"] == "4MN24CI014" for a in s.get("absent_students", []))


def test_hermes_student_daily_timeline_tool():
    """Verify get_student_daily_timeline for Gowrav M validates explicit provenance and attendance."""
    res = do_get_student_daily_timeline("4MN24CI014")
    assert res["data_provenance"] in ("SUPABASE_UNIFIED_AUTHORITATIVE", "SQLITE_OFFLINE_CACHE", "UNIFIED_ATTENDANCE_HISTORY")
    assert res["student_id"] == "4MN24CI014"
    assert res["total_conducted"] >= 173
    assert res["total_attended"] >= 173
    assert res["percentage"] == 100.0


def test_hermes_course_session_history_tool():
    """Verify get_course_session_history for USP (BAI515A)."""
    res = do_get_course_session_history("BAI515A")
    assert res["data_provenance"] in ("SUPABASE_UNIFIED_AUTHORITATIVE", "SQLITE_OFFLINE_CACHE", "UNIFIED_ATTENDANCE_HISTORY")
    assert res["course_code"] == "BAI515A"
    assert res["total_sessions"] > 0
    assert res["average_compliance_pct"] > 80.0


def test_hermes_time_slot_tool():
    """Verify get_attendance_by_time_slot for 08:30 period."""
    res = do_get_attendance_by_time_slot("08:30")
    assert res["data_provenance"] == "UNIFIED_ATTENDANCE_HISTORY"
    assert res["total_sessions"] > 30


def test_hermes_faculty_daily_attendance_tool():
    """Verify get_faculty_daily_attendance for Mamatha N B."""
    res = do_get_faculty_daily_attendance("Mamatha N B", "2026-10-14")
    assert res["data_provenance"] == "UNIFIED_ATTENDANCE_HISTORY"
    assert res["total_sessions"] == 2


def test_student_attendance_timeline_student_wide_and_subject_filtered():
    """Verify do_get_student_attendance_timeline supports both student-wide and course_code filtering."""
    # Student-wide
    res_all = do_get_student_attendance_timeline("4MN24CI014")
    assert res_all["student_id"] == "4MN24CI014"
    assert res_all["course_code"] is None
    assert len(res_all["subject_breakdown"]) == 6
    assert res_all["total_conducted"] >= 173

    # Subject-specific
    res_sub = do_get_student_attendance_timeline("4MN24CI014", course_code="BAI515A")
    assert res_sub["student_id"] == "4MN24CI014"
    assert res_sub["course_code"] == "BAI515A"
    assert len(res_sub["subject_breakdown"]) == 1
    assert res_sub["subject_breakdown"][0]["subject_code"] == "BAI515A"
    assert res_sub["total_conducted"] > 0


def test_course_attendance_analysis_path_normalization():
    """Verify do_get_course_attendance_analysis safely accepts and normalizes both Path and str db_path."""
    # With pathlib.Path
    res_path = do_get_course_attendance_analysis("BAI515A", db_path=Path("data/attendance.db"))
    assert res_path["course_code"] == "BAI515A"
    assert res_path["total_enrolled"] == 64

    # With str
    res_str = do_get_course_attendance_analysis("BAI515A", db_path="data/attendance.db")
    assert res_str["course_code"] == "BAI515A"
    assert res_str["total_enrolled"] == 64
    assert res_str["total_conducted"] == res_path["total_conducted"]


def test_timestamp_correctness_and_historical_null_arrival():
    """
    Verify timestamp correctness:
    - Historical imported/simulated records must never acquire fabricated actual arrival times (actual_arrival_time = None).
    - Synthetic demo timestamps must never be used to calculate lateness.
    - Historical records without actual arrival data must return explicit unrecorded arrival state.
    - Scheduled class time, actual arrival time, and verification time remain strictly separated.
    """
    engine = get_attendance_engine()
    res = engine.execute_query(student_usn="4MN24CI014", limit_records=10)
    records = res["individual_records"]
    assert len(records) > 0

    historical_records = [r for r in records if r.get("record_origin") in ("HISTORICAL_DATASET", "LECTURER_HISTORICAL_IMPORT")]
    assert len(historical_records) > 0

    for r in historical_records:
        assert r["actual_arrival_time"] is None, "Historical record must have actual_arrival_time = None"
        assert r["arrival_status"] == "UNRECORDED", "Historical record without arrival must have arrival_status = 'UNRECORDED'"
        assert r["scheduled_start_time"] is not None, "Scheduled class time must be preserved"
        assert r["scheduled_start_time"] != r["actual_arrival_time"], "Scheduled time and arrival time must not be conflated"

