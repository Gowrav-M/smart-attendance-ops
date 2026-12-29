"""
Real College Attendance Import Execution Script for Phase 5.6.
Imports the authorized 1st IA attendance workbook (Sheet2) from the college lecturer
into aggregate_attendance_summaries with full governance, checksum binding, and verification.
"""

from __future__ import annotations
import hashlib
from pathlib import Path
import sqlite3

from app.services.hermes.historical.importer import HistoricalAttendanceImporter

EXCEL_PATH = Path(r"D:\downloads\5th sem attendence shortage.xlsx")
EXPECTED_CHECKSUM = "49cb07ce7c2d176a4ab9f1e559656257f9dc3ee81cd27462b5fd274f0115b0d6"
TOKEN = "APPR-49CB07CE-REAL-IA1"

def execute_real_import():
    assert EXCEL_PATH.exists(), f"Source workbook not found at {EXCEL_PATH}"
    actual_checksum = hashlib.sha256(EXCEL_PATH.read_bytes()).hexdigest()
    assert actual_checksum == EXPECTED_CHECKSUM, f"Checksum mismatch: {actual_checksum} != {EXPECTED_CHECKSUM}"
    print(f"Verified source workbook SHA-256: {actual_checksum}")

    importer = HistoricalAttendanceImporter()

    # 1. Create governance approval token
    approval_token = importer.create_approval(
        file_checksum=actual_checksum,
        approver_user_id="hod-cse-aiml",
        approver_name="HoD, CSE-AIML (MIT Thandavapura)",
        notes="Authorized by College Lecturer & HoD for 1st IA Attendance Shortage Register",
        token=TOKEN,
    )
    print(f"Created approval token: {approval_token}")

    # 2. Execute atomic import
    result = importer.import_file(EXCEL_PATH, approval_token=approval_token)
    print(f"Import Execution Status: {result['status']}")
    print(f"Inserted Records: {result['inserted_records']}")
    print(f"Skipped Duplicates: {result['skipped_duplicates']}")
    print(f"Quarantined Sheets/Sessions: {result['quarantined_sessions_count']}")

    # 3. Database reconciliation audit
    with sqlite3.connect("data/attendance.db") as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        agg_count = cur.execute("SELECT COUNT(*) FROM aggregate_attendance_summaries").fetchone()[0]
        distinct_students = cur.execute("SELECT COUNT(DISTINCT student_id) FROM aggregate_attendance_summaries").fetchone()[0]
        distinct_subjects = cur.execute("SELECT COUNT(DISTINCT subject_code) FROM aggregate_attendance_summaries").fetchone()[0]
        distinct_terms = [r[0] for r in cur.execute("SELECT DISTINCT month_or_term FROM aggregate_attendance_summaries").fetchall()]
        conducted_classes = cur.execute("SELECT SUM(total_conducted) FROM (SELECT DISTINCT subject_code, total_conducted FROM aggregate_attendance_summaries)").fetchone()[0]

        print(f"\n--- Post-Import Database Audit ---")
        print(f"Total Aggregate Records: {agg_count} (Expected: 384)")
        print(f"Distinct Students: {distinct_students} (Expected: 64)")
        print(f"Distinct Subjects: {distinct_subjects} (Expected: 6)")
        print(f"Assessment Terms: {distinct_terms} (Expected: ['1st IA'])")
        print(f"Total Conducted Lectures across 6 subjects: {conducted_classes} (Expected: 106)")

        assert agg_count == 384, f"Expected 384 records, got {agg_count}"
        assert distinct_students == 64, f"Expected 64 students, got {distinct_students}"
        assert distinct_subjects == 6, f"Expected 6 subjects, got {distinct_subjects}"
        assert conducted_classes == 106, f"Expected 106 conducted classes, got {conducted_classes}"

        # Verify Gowrav M (100% all subjects)
        gowrav_rows = cur.execute("SELECT * FROM aggregate_attendance_summaries WHERE student_id = '4MN24CI014'").fetchall()
        assert len(gowrav_rows) == 6
        assert all(r["attendance_percentage"] == 100.0 for r in gowrav_rows)
        print("Verified Gowrav M (4MN24CI014): 6/6 subjects at 100.0%")

        # Verify token consumed
        appr_status = cur.execute("SELECT is_consumed, approver_name FROM import_approvals WHERE approval_token = ?", (TOKEN,)).fetchone()
        assert appr_status["is_consumed"] == 1
        print(f"Verified Approval Token Consumed by: {appr_status['approver_name']}")

    print("\nImport completed and reconciled with 100% mathematical precision.")

if __name__ == "__main__":
    execute_real_import()
