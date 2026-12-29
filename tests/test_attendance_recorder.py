import sqlite3
from pathlib import Path

import numpy as np

from app.services.attendance_recorder import AttendanceRecorder


def test_attendance_recorder_lifecycle(tmp_path: Path):
    db_file = tmp_path / "test_attendance.db"
    ledger_file = tmp_path / "test_ledger.json"

    recorder = AttendanceRecorder(db_path=db_file, ledger_path=ledger_file, debounce_seconds=1.0)

    # 1. First record succeeds
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    rec1 = recorder.record_attendance("4MN24CI014", "Gowrav M", "BARCODE", 1.0, frame)
    assert rec1 is not None
    assert rec1["student_id"] == "4MN24CI014"
    assert rec1["status"] == "PRESENT"

    # 2. Debounce blocks immediate duplicate
    rec2 = recorder.record_attendance("4MN24CI014", "Gowrav M", "BARCODE", 1.0, frame)
    assert rec2 is None

    # 3. Verify SQLite persistence
    with sqlite3.connect(db_file) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT student_id, student_name, channel, status FROM attendance_records")
        rows = cursor.fetchall()
        assert len(rows) == 1
        assert rows[0] == ("4MN24CI014", "Gowrav M", "BARCODE", "PRESENT")

    # 4. Verify recent records
    recent = recorder.get_recent_records(5)
    assert len(recent) == 1
    assert recent[0]["student_id"] == "4MN24CI014"
