"""
Phase 5.6 Real College Attendance Onboarding & Historical Intelligence Activation Test Suite
Maharaja Institute of Technology Thandavapura — Department of CSE (AI & ML)
Official 5th Semester IA-1 Attendance Ingestion & Governance Verification
"""

import json
import sqlite3
from pathlib import Path
import pytest

from app.services.hermes.historical.importer import HistoricalAttendanceImporter
from app.services.hermes.historical.timetable_matcher import TimetableMatcher
from app.services.hermes.mcp_server import (
    DEFAULT_DB_PATH,
    do_get_ia_attendance_report,
    do_get_student_attendance_timeline,
)
from app.services.hermes.google.classroom_adapter import MITAcademicCourseAdapter

REAL_WORKBOOK_PATH = Path(r"D:\downloads\5th sem attendence shortage.xlsx")
REAL_WORKBOOK_SHA256 = "49cb07ce7c2d176a4ab9f1e559656257f9dc3ee81cd27462b5fd274f0115b0d6"


def test_faculty_name_standardization():
    """Verifies Prof. Mamatha N B (MNB) is standardized in timetable seeds and course adapter."""
    tt_path = Path("data/seeds/mit_5th_sem_timetable.json")
    assert tt_path.exists(), "Timetable seed file must exist"
    
    data = json.loads(tt_path.read_text(encoding="utf-8"))
    subjects = {s["code"]: s for s in data.get("subjects", [])}
    assert "BAI515A" in subjects, "BAI515A Unix System Programming must exist"
    assert subjects["BAI515A"]["faculty"] == "Prof. Mamatha N B (MNB)"
    assert subjects["BAI515A"]["faculty_initials"] == "MNB"

    # Verify course adapter returns Prof. Mamatha N B for BAI515A
    adapter = MITAcademicCourseAdapter()
    course = adapter.get_course_details("BAI515A")
    assert course is not None
    assert course["teacher_name"] == "Prof. Mamatha N B (MNB)"
    assert course["teacher_email"] == "mamatha.nb@mitthandavapura.edu.in"


def test_subject_alias_resolution():
    """Verifies that lecturer workbook subject codes map canonically to official 5th sem timetable."""
    matcher = TimetableMatcher()
    
    # CN / BCS502 in workbook maps to BCS 503-CN (Computer Networks)
    mapped_cn = matcher.normalize_subject_code("CN / BCS502")
    assert mapped_cn == "BCS 503-CN"
    
    # Direct alias BCS502
    mapped_bcs502 = matcher.normalize_subject_code("BCS502")
    assert mapped_bcs502 == "BCS 503-CN"
    
    # SE / BCS501
    mapped_se = matcher.normalize_subject_code("SE / BCS501")
    assert mapped_se == "BCS 501"
    
    # ToC / BCS503
    mapped_toc = matcher.normalize_subject_code("ToC / BCS503")
    assert mapped_toc == "BCS 503-ToC"
    
    # UNIX / BAI515A
    mapped_unix = matcher.normalize_subject_code("UNIX / BAI515A")
    assert mapped_unix == "BAI515A"
    
    # RM&IPR / BRMK557
    mapped_rm = matcher.normalize_subject_code("RM&IPR / BRMK557")
    assert mapped_rm == "BRMK557"
    
    # EVS / BCS508
    mapped_evs = matcher.normalize_subject_code("EVS / BCS508")
    assert mapped_evs == "BCS508"


def test_workbook_parsing_and_sheet_quarantine():
    """
    Verifies that the authorized lecturer workbook is detected as MULTI_SUBJECT_CUMULATIVE_REGISTER,
    parses 384 records from Sheet2, and strictly quarantines Sheet2 (2) as unmapped 7th sem template.
    """
    if not REAL_WORKBOOK_PATH.exists():
        pytest.skip(f"Real workbook not present at {REAL_WORKBOOK_PATH}")

    importer = HistoricalAttendanceImporter(db_path=DEFAULT_DB_PATH)
    preview = importer.generate_preview(REAL_WORKBOOK_PATH)

    assert "MULTI_SUBJECT_CUMULATIVE_REGISTER" in preview.detected_format
    assert preview.source_file_checksum == REAL_WORKBOOK_SHA256
    assert preview.aggregate_summary_records == 384
    assert preview.valid_records == 0  # No daily timestamped event rows fabricated!
    assert preview.total_distinct_students == 64
    assert preview.total_distinct_subjects == 6

    # Verify quarantine of Sheet2 (2)
    assert len(preview.quarantined_records) >= 1
    quarantine_sheets = {q["sheet"] for q in preview.quarantined_records}
    assert "Sheet2 (2)" in quarantine_sheets


def test_database_real_attendance_provenance_and_isolation():
    """
    Verifies that aggregate_attendance_summaries holds 384 real college records,
    and synthetic Phase 5.5 fixture records are properly isolated.
    """
    assert DEFAULT_DB_PATH.exists(), "attendance.db must exist"

    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        # Check real aggregate records
        cur.execute(
            """
            SELECT COUNT(*), COUNT(DISTINCT student_id), COUNT(DISTINCT subject_code)
            FROM aggregate_attendance_summaries
            WHERE month_or_term = '1st IA'
            """
        )
        total_agg, distinct_stu, distinct_sub = cur.fetchone()
        assert total_agg == 384, f"Expected 384 aggregate records, found {total_agg}"
        assert distinct_stu == 64, f"Expected 64 distinct students, found {distinct_stu}"
        assert distinct_sub == 6, f"Expected 6 distinct subjects, found {distinct_sub}"

        # Verify exact conducted classes across the 6 subjects: 18 + 22 + 19 + 21 + 17 + 9 = 106
        cur.execute(
            """
            SELECT subject_code, MAX(total_conducted)
            FROM aggregate_attendance_summaries
            GROUP BY subject_code
            """
        )
        conducted_map = dict(cur.fetchall())
        expected_conducted = {
            "BCS 501": 18,
            "BCS 503-CN": 22,
            "BCS 503-ToC": 19,
            "BAI515A": 21,
            "BRMK557": 17,
            "BCS508": 9,
        }
        for code, expected_cnt in expected_conducted.items():
            assert conducted_map.get(code) == expected_cnt, f"Subject {code} conducted count mismatch: {conducted_map.get(code)} != {expected_cnt}"

        total_conducted_all = sum(conducted_map.values())
        assert total_conducted_all == 106, f"Expected 106 conducted classes, got {total_conducted_all}"

        # Check synthetic records in attendance_records are tagged with SYNTHETIC_FIXTURE_PHASE55
        cur.execute(
            """
            SELECT COUNT(*) FROM attendance_records
            WHERE import_batch_id = 'SYNTHETIC_FIXTURE_PHASE55'
            """
        )
        synthetic_count = cur.fetchone()[0]
        assert synthetic_count == 8820, f"Expected 8820 isolated synthetic rows, found {synthetic_count}"

        # Verify genuine live camera attendance is untouched
        cur.execute(
            """
            SELECT COUNT(*) FROM attendance_records
            WHERE (import_batch_id IS NULL OR import_batch_id != 'SYNTHETIC_FIXTURE_PHASE55')
            """
        )
        live_count = cur.fetchone()[0]
        assert live_count >= 1, f"Expected at least 1 live camera record, found {live_count}"


def test_mcp_tool_get_ia_attendance_report():
    """
    Verifies MCP Tool 17: get_ia_attendance_report
    Computes exact IA-1 shortage metrics: 7 critical students (<75%) and 24 total students (<85%).
    """
    report = do_get_ia_attendance_report(
        assessment_period="1st IA",
        threshold_warning=85.0,
        threshold_critical=75.0,
        db_path=DEFAULT_DB_PATH,
    )

    assert report["assessment_period"] == "1st IA"
    assert report["total_students"] == 64
    assert report["total_subjects"] == 6
    assert report["total_classes_conducted"] == 106
    assert report["unique_students_in_critical_shortage"] == 7
    assert report["unique_students_in_any_shortage"] == 24
    assert report["provenance"] == "LECTURER_HISTORICAL_IMPORT"

    # Verify subject summaries
    subj_summaries = {s["subject_code"]: s for s in report["subject_summaries"]}
    assert len(subj_summaries) == 6

    # Verify ToC has the highest shortage count (17 students < 85%)
    toc_summary = subj_summaries["BCS 503-ToC"]
    assert toc_summary["total_shortage_count"] == 17
    assert toc_summary["critical_shortage_count"] == 2
    assert toc_summary["warning_shortage_count"] == 15

    # Verify individual student records
    student_map = {st["usn"]: st for st in report["student_summaries"]}
    
    # 1. Gowrav M (4MN24CI014) - Perfect 100% attendance
    gowrav = student_map["4MN24CI014"]
    assert gowrav["name"] == "GOWRAV M"
    assert gowrav["total_conducted"] == 106
    assert gowrav["total_attended"] == 106
    assert gowrav["overall_percentage"] == 100.0
    assert gowrav["critical_shortage_count"] == 0
    assert gowrav["warning_shortage_count"] == 0
    assert gowrav["is_eligible_all_subjects"] is True

    # 2. Student 05 (4MN24CI004) - 5 critical shortages
    anirudh = student_map["4MN24CI004"]
    assert anirudh["name"] == "Student 05"
    assert anirudh["has_critical_shortage"] is True
    assert anirudh["critical_shortage_count"] == 5

    # Verify all 7 critical shortage students
    crit_usns = {st["usn"] for st in report["student_summaries"] if st["has_critical_shortage"]}
    expected_crit = {
        "4MN23CI042",
        "4MN24CI004",
        "4MN24CI021",
        "4MN24CI022",
        "4MN24CI049",
        "4MN24CI050",
        "4MN24CI053",
    }
    assert crit_usns == expected_crit, f"Critical shortage USNs mismatch: {crit_usns} != {expected_crit}"


def test_mcp_student_timeline_fallback_to_aggregate_summary():
    """
    Verifies that do_get_student_attendance_timeline seamlessly falls back to
    aggregate_attendance_summaries when no date bounds are specified.
    """
    res = do_get_student_attendance_timeline("4MN24CI014", db_path=DEFAULT_DB_PATH)
    assert res["student_id"] == "4MN24CI014"
    assert res["student_name"] == "GOWRAV M"
    assert res["total_conducted"] == 106
    assert res["total_attended"] == 106
    assert res["overall_percentage"] == 100.0
    assert "ELIGIBLE" in res["vtu_eligibility"]
    assert res["is_aggregate_only"] is True
    assert "data_limitations_notice" in res


def test_report_artifacts_generated_and_intact():
    """Verifies that all Phase 5.6 offline and institutional report artifacts exist and are non-empty."""
    rep_dir = Path("reports")
    
    # 1. Complete Excel report
    complete_excel = rep_dir / "MIT_5th_Sem_IA1_Complete_Attendance.xlsx"
    assert complete_excel.exists()
    assert complete_excel.stat().st_size > 5000

    # 2. Shortage Excel report
    shortage_excel = rep_dir / "MIT_5th_Sem_IA1_Shortage_Report.xlsx"
    assert shortage_excel.exists()
    assert shortage_excel.stat().st_size > 5000

    # 3. JSON summaries
    json_summary = rep_dir / "MIT_5th_Sem_IA1_Student_Summaries.json"
    assert json_summary.exists()
    data = json.loads(json_summary.read_text(encoding="utf-8"))
    assert data.get("total_students") == 64
    assert len(data.get("student_summaries", [])) == 64, f"Expected 64 student summary objects, got {len(data.get('student_summaries', []))}"

    # 4. Institutional PDF notice
    pdf_notice = rep_dir / "MIT_5th_Sem_IA1_Attendance_Shortage_Notice.pdf"
    assert pdf_notice.exists()
    assert pdf_notice.stat().st_size > 1000
