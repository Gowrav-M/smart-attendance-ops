"""
Comprehensive Regression Test Suite for BCS502 (Computer Networks) and BCS503 (Theory of Computation) Course Code Reconciliation.

Proves the 11 authoritative invariants:
1. Canonical BCS502 resolves to Computer Networks (Prof. Sandhya R, initials SR).
2. Recognized aliases for Computer Networks: CN, NETWORKS, COMPUTER NETWORKS, 21CS52, BCS 503-CN, BCS503-CN, BCS 502.
3. Canonical BCS503 resolves to Theory of Computation (Prof. Shreenidhi N Koppal, initials SNK).
4. Recognized aliases for Theory of Computation: ToC, THEORY OF COMPUTATION, 21CS51, BCS 503-ToC, BCS503-ToC, BCS 503.
5. Legacy BCS 503-CN replaces meaning with canonical BCS502.
6. Legacy BCS 503-ToC normalizes to canonical BCS503.
7. Generic BCS503 / BCS 503 NEVER maps to Computer Networks.
8. Classroom number 502 is not confused with course code BCS502.
9. SQLite database contains 0 rows with BCS 503-CN and 0 rows with BCS 503-ToC across all tables.
10. Seed files (mit_5th_sem_timetable.json and demo-simulation-data.json) contain canonical codes.
11. Hermes academic query & student timeline returns exactly 6 canonical subjects.
"""

import json
import sqlite3
from pathlib import Path
import pytest

from app.services.hermes.attendance_query_service import (
    resolve_subject_terms,
    SUBJECT_ALIASES,
    SUBJECT_DISPLAY_NAMES,
)
from app.services.hermes.historical.timetable_matcher import TimetableMatcher
from app.services.hermes.mcp_server import (
    do_get_course_attendance_analysis,
    do_get_student_attendance_timeline,
    DEFAULT_DB_PATH,
)

ROOT_DIR = Path("d:/mini-project")
SEEDS_DIR = ROOT_DIR / "data" / "seeds"


def test_invariant_1_canonical_bcs502():
    """Invariant 1: Canonical BCS502 resolves to Computer Networks taught by Prof. Sandhya R."""
    terms = resolve_subject_terms("BCS502")
    assert "BCS502" in terms
    assert "Computer Networks" in terms
    assert "Theory of Computation" not in terms
    
    display = SUBJECT_DISPLAY_NAMES.get("BCS502")
    assert display == "Computer Networks (BCS502)"


def test_invariant_2_cn_aliases():
    """Invariant 2: Recognized aliases for Computer Networks resolve to BCS502."""
    aliases = ["CN", "NETWORKS", "COMPUTER NETWORKS", "21CS52", "BCS 503-CN", "BCS502", "BCS 502"]
    for alias in aliases:
        resolved = resolve_subject_terms(alias)
        assert any(t in resolved for t in ["BCS502", "Computer Networks"]), f"Failed for alias: {alias}"
        assert "Theory of Computation" not in resolved, f"Alias {alias} leaked Theory of Computation"


def test_invariant_3_canonical_bcs503():
    """Invariant 3: Canonical BCS503 resolves to Theory of Computation taught by Prof. Shreenidhi N Koppal."""
    terms = resolve_subject_terms("BCS503")
    assert "BCS503" in terms
    assert "Theory of Computation" in terms
    assert "Computer Networks" not in terms

    display = SUBJECT_DISPLAY_NAMES.get("BCS503")
    assert display == "Theory of Computation (BCS503)"


def test_invariant_4_toc_aliases():
    """Invariant 4: Recognized aliases for Theory of Computation resolve to BCS503."""
    aliases = ["TOC", "THEORY OF COMPUTATION", "21CS51", "BCS 503-ToC", "BCS503", "BCS 503"]
    for alias in aliases:
        resolved = resolve_subject_terms(alias)
        assert any(t in resolved for t in ["BCS503", "Theory of Computation"]), f"Failed for alias: {alias}"
        assert "Computer Networks" not in resolved, f"Alias {alias} leaked Computer Networks"


def test_invariant_5_and_6_legacy_disambiguation_identifiers():
    """Invariants 5 & 6: BCS 503-CN normalizes to BCS502 and BCS 503-ToC normalizes to BCS503."""
    matcher = TimetableMatcher(timetable_path=SEEDS_DIR / "mit_5th_sem_timetable.json")
    
    # Check normalized codes
    assert matcher.normalize_subject_code("BCS 503-CN") == "BCS502"
    assert matcher.normalize_subject_code("BCS 503-ToC") == "BCS503"
    assert matcher.normalize_subject_code("CN") == "BCS502"
    assert matcher.normalize_subject_code("TOC") == "BCS503"


def test_invariant_7_never_map_generic_bcs503_to_cn():
    """Invariant 7: Generic BCS503 must strictly resolve to Theory of Computation, NEVER Computer Networks."""
    resolved_503 = resolve_subject_terms("BCS503")
    assert "Theory of Computation" in resolved_503
    assert "Computer Networks" not in resolved_503

    resolved_space_503 = resolve_subject_terms("BCS 503")
    assert "Theory of Computation" in resolved_space_503
    assert "Computer Networks" not in resolved_space_503

    analysis = do_get_course_attendance_analysis(course_code="BCS503", section="5A")
    assert analysis["course_name"] == "Theory of Computation"
    assert "Sandhya" not in analysis["instructor"]
    assert "Shreenidhi" in analysis["instructor"]


def test_invariant_8_classroom_502_distinction():
    """Invariant 8: Classroom number 502 must not be conflated with course code BCS502."""
    # Ensure SE does not alias to BCS502
    se_terms = resolve_subject_terms("SE")
    assert "BCS 501" in se_terms
    assert "BCS502" not in se_terms, "BCS502 must not be aliased under Software Engineering"


def test_invariant_9_sqlite_database_clean():
    """Invariant 9: SQLite database has zero legacy rows with BCS 503-CN or BCS 503-ToC."""
    assert DEFAULT_DB_PATH.exists(), f"Database not found at {DEFAULT_DB_PATH}"
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        cur = conn.cursor()
        
        for table in ["attendance_records", "aggregate_attendance_summaries", "demo_simulated_sessions"]:
            cur.execute(f"SELECT COUNT(*) FROM {table} WHERE subject_code = 'BCS 503-CN'")
            cnt_cn = cur.fetchone()[0]
            assert cnt_cn == 0, f"Table {table} still contains {cnt_cn} rows of BCS 503-CN"

            cur.execute(f"SELECT COUNT(*) FROM {table} WHERE subject_code = 'BCS 503-ToC'")
            cnt_toc = cur.fetchone()[0]
            assert cnt_toc == 0, f"Table {table} still contains {cnt_toc} rows of BCS 503-ToC"

        # Verify canonical rows exist
        cur.execute("SELECT COUNT(*) FROM attendance_records WHERE subject_code = 'BCS502'")
        bcs502_count = cur.fetchone()[0]
        assert bcs502_count > 0, "BCS502 attendance records must exist"

        cur.execute("SELECT COUNT(*) FROM attendance_records WHERE subject_code = 'BCS503'")
        bcs503_count = cur.fetchone()[0]
        assert bcs503_count > 0, "BCS503 attendance records must exist"


def test_invariant_10_seed_files_canonical():
    """Invariant 10: Seed files use canonical BCS502 and BCS503."""
    timetable_file = SEEDS_DIR / "mit_5th_sem_timetable.json"
    with open(timetable_file, "r", encoding="utf-8") as f:
        tt_data = json.load(f)
    
    codes = {s["code"]: s for s in tt_data["subjects"]}
    assert "BCS502" in codes, "BCS502 must exist in timetable subjects"
    assert codes["BCS502"]["name"] == "Computer Networks"
    assert codes["BCS502"]["faculty_initials"] == "SR"

    assert "BCS503" in codes, "BCS503 must exist in timetable subjects"
    assert codes["BCS503"]["name"] == "Theory of Computation"
    assert codes["BCS503"]["faculty_initials"] == "SNK"

    assert "BCS 503-CN" not in codes
    assert "BCS 503-ToC" not in codes


def test_invariant_11_hermes_student_timeline():
    """Invariant 11: Hermes student timeline returns exactly 6 canonical subjects."""
    timeline = do_get_student_attendance_timeline(student_id="4MN24CI014", db_path=DEFAULT_DB_PATH)
    assert timeline["student_id"] == "4MN24CI014"
    assert len(timeline["subject_breakdown"]) == 6, "Must contain exactly 6 canonical subjects"
    
    subject_codes = [s["subject_code"] for s in timeline["subject_breakdown"]]
    assert "BCS502" in subject_codes, "BCS502 (Computer Networks) must be present"
    assert "BCS503" in subject_codes, "BCS503 (Theory of Computation) must be present"
    assert "BCS 503-CN" not in subject_codes
    assert "BCS 503-ToC" not in subject_codes
    assert "21CS52" not in subject_codes
