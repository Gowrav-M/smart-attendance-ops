"""
Phase 5.6 Data Isolation Script.
Creates verified backup of data/attendance.db, tags 8,820 synthetic fixture records
with 'SYNTHETIC_FIXTURE_PHASE55', ensures aggregate_attendance_summaries has
extended columns, and preserves the live camera attendance record.
"""

from __future__ import annotations
import shutil
import sqlite3
from pathlib import Path

DB_PATH = Path("data/attendance.db")
BACKUP_PATH = Path("data/attendance_backup_pre_phase56.db")

def run_backup_and_isolation():
    assert DB_PATH.exists(), f"Database not found at {DB_PATH}"

    # 1. Create verified backup
    shutil.copy2(DB_PATH, BACKUP_PATH)
    orig_size = DB_PATH.stat().st_size
    backup_size = BACKUP_PATH.stat().st_size
    assert orig_size == backup_size, f"Backup size mismatch: {orig_size} != {backup_size}"
    print(f"Verified DB Backup created at {BACKUP_PATH} ({backup_size} bytes)")

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        # 2. Check counts before tagging
        total_before = cur.execute("SELECT COUNT(*) FROM attendance_records").fetchone()[0]
        synth_before = cur.execute(
            "SELECT COUNT(*) FROM attendance_records WHERE provenance = 'LECTURER_HISTORICAL_IMPORT' AND (import_batch_id IS NULL OR import_batch_id = '')"
        ).fetchone()[0]
        live_before = cur.execute(
            "SELECT COUNT(*) FROM attendance_records WHERE provenance = 'LIVE_CAMERA_ATTENDANCE'"
        ).fetchone()[0]

        print(f"Before Tagging: Total={total_before}, Synthetic Candidate={synth_before}, Live={live_before}")
        assert synth_before == 8820, f"Expected exactly 8820 synthetic records, found {synth_before}"
        assert live_before >= 1, f"Expected at least 1 live camera record, found {live_before}"

        # 3. Tag the 8,820 synthetic records
        cur.execute(
            """
            UPDATE attendance_records
            SET import_batch_id = 'SYNTHETIC_FIXTURE_PHASE55'
            WHERE provenance = 'LECTURER_HISTORICAL_IMPORT' AND (import_batch_id IS NULL OR import_batch_id = '')
            """
        )
        tagged_count = cur.rowcount
        print(f"Tagged {tagged_count} synthetic records with 'SYNTHETIC_FIXTURE_PHASE55'")
        assert tagged_count == 8820

        # Verify live camera record untouched
        live_after = cur.execute(
            "SELECT COUNT(*) FROM attendance_records WHERE provenance = 'LIVE_CAMERA_ATTENDANCE' AND (import_batch_id IS NULL OR import_batch_id != 'SYNTHETIC_FIXTURE_PHASE55')"
        ).fetchone()[0]
        assert live_after == live_before
        print(f"Verified live camera records untouched: {live_after} record(s)")

        # 4. Ensure extended columns in aggregate_attendance_summaries
        agg_cols = [c["name"] for c in cur.execute("PRAGMA table_info(aggregate_attendance_summaries)").fetchall()]
        if "original_subject_code" not in agg_cols:
            cur.execute("ALTER TABLE aggregate_attendance_summaries ADD COLUMN original_subject_code TEXT")
            print("Added column 'original_subject_code' to aggregate_attendance_summaries")
        if "subject_name" not in agg_cols:
            cur.execute("ALTER TABLE aggregate_attendance_summaries ADD COLUMN subject_name TEXT")
            print("Added column 'subject_name' to aggregate_attendance_summaries")

        conn.commit()

    print("Synthetic isolation and DB schema preparation completed successfully.")

if __name__ == "__main__":
    run_backup_and_isolation()
