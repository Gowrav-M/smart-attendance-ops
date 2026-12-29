"""
Attendance Event Recorder & Local Persistence Engine.
Logs multi-modal attendance events (Barcode, Face Recognition, Touch ID)
to durable local SQLite database, JSON audit ledger, and image evidence archive.
"""

import json
import sqlite3
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import cv2
import numpy as np

from app.core.logging import logger

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_DB_PATH = Path("data/attendance.db")
DEFAULT_LEDGER_PATH = Path("data/attendance_ledger.json")
SCANS_DIR = Path("data/scans")


class AttendanceRecorder:
    """
    Records and verifies student attendance with debounce,
    durable SQLite storage, and audit snapshots.
    """

    def __init__(
        self,
        db_path: Path = DEFAULT_DB_PATH,
        ledger_path: Path = DEFAULT_LEDGER_PATH,
        debounce_seconds: float = 5.0,
    ):
        self.db_path = db_path
        self.ledger_path = ledger_path
        self.debounce_seconds = debounce_seconds

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        SCANS_DIR.mkdir(parents=True, exist_ok=True)

        self.last_recorded: dict[str, float] = {}  # student_id -> last_timestamp
        self._init_sqlite()

    def _init_sqlite(self) -> None:
        """Initializes SQLite schema for edge attendance records with session validation and null-guards."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='attendance_records';")
            table_exists = cursor.fetchone() is not None

            if not table_exists:
                conn.execute("""
                    CREATE TABLE attendance_records (
                        record_id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL DEFAULT 'CSE-AIML-502-SANDHYA',
                        student_id TEXT NOT NULL,
                        student_name TEXT NOT NULL,
                        channel TEXT NOT NULL,
                        confidence_score REAL,
                        snapshot_path TEXT,
                        timestamp_utc TEXT NOT NULL,
                        status TEXT NOT NULL,
                        provenance TEXT NOT NULL DEFAULT 'LIVE_CAMERA_ATTENDANCE',
                        subject_code TEXT,
                        period_index INTEGER,
                        lecture_date TEXT,
                        source_row_hash TEXT,
                        match_status TEXT DEFAULT 'CONDUCTED_TIMETABLE_MATCH',
                        source_file_checksum TEXT,
                        import_batch_id TEXT,
                        source_sheet TEXT,
                        source_row_index INTEGER,
                        face_confidence REAL,
                        liveness_score REAL,
                        device_id TEXT,
                        check_out_time TEXT,
                        is_checked_out INTEGER NOT NULL DEFAULT 0,
                        exit_count INTEGER NOT NULL DEFAULT 0,
                        stay_duration_minutes REAL,
                        movement_events_json TEXT DEFAULT '[]'
                    );
                """)
            else:
                cursor.execute("PRAGMA table_info(attendance_records);")
                cols_info = cursor.fetchall()
                conf_col = next((c for c in cols_info if c[1] == "confidence_score"), None)

                # Check if legacy table has NOT NULL constraint on confidence_score
                if conf_col and conf_col[3] == 1:
                    conn.execute("ALTER TABLE attendance_records RENAME TO attendance_records_old;")
                    conn.execute("""
                        CREATE TABLE attendance_records (
                            record_id TEXT PRIMARY KEY,
                            session_id TEXT NOT NULL DEFAULT 'CSE-AIML-502-SANDHYA',
                            student_id TEXT NOT NULL,
                            student_name TEXT NOT NULL,
                            channel TEXT NOT NULL,
                            confidence_score REAL,
                            snapshot_path TEXT,
                            timestamp_utc TEXT NOT NULL,
                            status TEXT NOT NULL,
                            provenance TEXT NOT NULL DEFAULT 'LIVE_CAMERA_ATTENDANCE',
                            subject_code TEXT,
                            period_index INTEGER,
                            lecture_date TEXT,
                            source_row_hash TEXT,
                            match_status TEXT DEFAULT 'CONDUCTED_TIMETABLE_MATCH',
                            source_file_checksum TEXT,
                            import_batch_id TEXT,
                            source_sheet TEXT,
                            source_row_index INTEGER,
                            face_confidence REAL,
                            liveness_score REAL,
                            device_id TEXT
                        );
                    """)
                    old_col_names = [c[1] for c in cols_info]
                    known_cols = [
                        "record_id", "session_id", "student_id", "student_name", "channel",
                        "confidence_score", "snapshot_path", "timestamp_utc", "status",
                        "provenance", "subject_code", "period_index", "lecture_date",
                        "source_row_hash", "match_status"
                    ]
                    common_cols = [c for c in known_cols if c in old_col_names]
                    cols_str = ", ".join(common_cols)
                    conn.execute(f"INSERT INTO attendance_records ({cols_str}) SELECT {cols_str} FROM attendance_records_old;")
                    conn.execute("DROP TABLE attendance_records_old;")
                else:
                    # Table already has nullable confidence_score; add any missing columns
                    columns = [col[1] for col in cols_info]
                    if "session_id" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN session_id TEXT NOT NULL DEFAULT 'CSE-AIML-502-SANDHYA';")
                    if "provenance" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN provenance TEXT NOT NULL DEFAULT 'LIVE_CAMERA_ATTENDANCE';")
                    if "subject_code" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN subject_code TEXT;")
                    if "period_index" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN period_index INTEGER;")
                    if "lecture_date" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN lecture_date TEXT;")
                    if "source_row_hash" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN source_row_hash TEXT;")
                    if "match_status" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN match_status TEXT DEFAULT 'CONDUCTED_TIMETABLE_MATCH';")
                    if "source_file_checksum" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN source_file_checksum TEXT;")
                    if "import_batch_id" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN import_batch_id TEXT;")
                    if "source_sheet" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN source_sheet TEXT;")
                    if "source_row_index" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN source_row_index INTEGER;")
                    if "face_confidence" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN face_confidence REAL;")
                    if "liveness_score" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN liveness_score REAL;")
                    if "device_id" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN device_id TEXT;")
                    if "approved_by" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN approved_by TEXT;")
                    if "approval_token" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN approval_token TEXT;")
                    if "check_out_time" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN check_out_time TEXT;")
                    if "is_checked_out" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN is_checked_out INTEGER NOT NULL DEFAULT 0;")
                    if "exit_count" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN exit_count INTEGER NOT NULL DEFAULT 0;")
                    if "stay_duration_minutes" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN stay_duration_minutes REAL;")
                    if "movement_events_json" not in columns:
                        conn.execute("ALTER TABLE attendance_records ADD COLUMN movement_events_json TEXT DEFAULT '[]';")

            # Strict Biometric Null-Guard for all Historical Records
            conn.execute("""
                UPDATE attendance_records
                SET confidence_score = NULL,
                    face_confidence = NULL,
                    liveness_score = NULL,
                    snapshot_path = NULL,
                    device_id = NULL
                WHERE provenance = 'LECTURER_HISTORICAL_IMPORT';
            """)

            # Canonical Status Normalization for Historical Records
            conn.execute("""
                UPDATE attendance_records
                SET status = 'ATTENDED'
                WHERE status = 'PRESENT' AND provenance = 'LECTURER_HISTORICAL_IMPORT';
            """)
            conn.execute("""
                UPDATE attendance_records
                SET status = 'ABSENT_UNEXCUSED'
                WHERE status = 'ABSENT' AND provenance = 'LECTURER_HISTORICAL_IMPORT';
            """)
            conn.execute("""
                UPDATE attendance_records
                SET status = 'EXCUSED_MEDICAL'
                WHERE status = 'EXCUSED_MEDICAL_OD' AND provenance = 'LECTURER_HISTORICAL_IMPORT';
            """)

            # Create Import Approvals Governance Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS import_approvals (
                    approval_token TEXT PRIMARY KEY,
                    source_file_checksum TEXT NOT NULL,
                    approver_user_id TEXT NOT NULL,
                    approver_name TEXT NOT NULL,
                    notes TEXT,
                    created_at_utc TEXT NOT NULL,
                    is_consumed INTEGER DEFAULT 0,
                    consumed_at_utc TEXT
                );
            """)

            # Create Aggregate Attendance Summaries table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS aggregate_attendance_summaries (
                    summary_id TEXT PRIMARY KEY,
                    import_batch_id TEXT NOT NULL,
                    source_file_checksum TEXT,
                    source_sheet TEXT,
                    student_id TEXT NOT NULL,
                    student_name TEXT NOT NULL,
                    subject_code TEXT NOT NULL,
                    original_subject_code TEXT,
                    subject_name TEXT,
                    month_or_term TEXT,
                    total_conducted INTEGER NOT NULL,
                    total_attended INTEGER NOT NULL,
                    medical_excused INTEGER DEFAULT 0,
                    od_excused INTEGER DEFAULT 0,
                    attendance_percentage REAL NOT NULL,
                    created_at_utc TEXT NOT NULL
                );
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_student_timestamp
                ON attendance_records (student_id, timestamp_utc);
            """)
            cursor.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND name='idx_session_student';"
            )
            idx_row = cursor.fetchone()
            idx_sql = (idx_row[0] or "") if idx_row else ""
            if idx_row and "lecture_date" not in idx_sql.lower():
                conn.execute("DROP INDEX IF EXISTS idx_session_student;")
                idx_row = None
            if not idx_row:
                conn.execute("""
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_session_student
                    ON attendance_records (session_id, student_id, COALESCE(lecture_date, substr(timestamp_utc, 1, 10)));
                """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_hist_source_hash
                ON attendance_records (source_row_hash);
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_hist_date_subject
                ON attendance_records (lecture_date, subject_code);
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_agg_student_subject
                ON aggregate_attendance_summaries (student_id, subject_code);
            """)
            conn.commit()

    def can_record(self, student_id: str) -> bool:
        """Checks debounce interval to prevent spamming."""
        now = time.time()
        last = self.last_recorded.get(student_id, 0.0)
        return (now - last) >= self.debounce_seconds

    def is_student_recorded_in_session(
        self,
        student_id: str,
        session_id: str = "CSE-AIML-502-SANDHYA",
        check_today_only: bool = True,
        target_date: str | None = None,
        subject_code: str | None = None,
    ) -> bool:
        """Checks if a student already has a recorded attendance event in this session or subject on target_date."""
        eff_date = target_date or datetime.now(IST).strftime("%Y-%m-%d")
        norm_subject = "".join(ch for ch in (subject_code or "").upper() if ch.isalnum())
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            if check_today_only:
                if norm_subject:
                    cursor.execute(
                        """
                        SELECT 1 FROM attendance_records 
                        WHERE student_id = ? 
                          AND COALESCE(lecture_date, date(timestamp_utc, '+330 minutes')) = ?
                          AND (
                              session_id = ?
                              OR (subject_code IS NOT NULL AND REPLACE(UPPER(TRIM(subject_code)), ' ', '') = ?)
                          )
                        LIMIT 1;
                        """,
                        (student_id, eff_date, session_id, norm_subject),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT 1 FROM attendance_records 
                        WHERE student_id = ? 
                          AND session_id = ? 
                          AND COALESCE(lecture_date, date(timestamp_utc, '+330 minutes')) = ?
                        LIMIT 1;
                        """,
                        (student_id, session_id, eff_date),
                    )
            else:
                cursor.execute(
                    "SELECT 1 FROM attendance_records WHERE student_id = ? AND session_id = ? LIMIT 1;",
                    (student_id, session_id),
                )
            return cursor.fetchone() is not None

    def record_attendance(
        self,
        student_id: str,
        student_name: str,
        channel: str,  # 'BARCODE', 'FACE_BIOMETRIC', 'TOUCH_ID'
        confidence_score: float = 1.0,
        frame: np.ndarray | None = None,
        session_id: str = "CSE-AIML-502-SANDHYA",
        subject_code: str | None = None,
        period_index: int | None = None,
        lecture_date: str | None = None,
        device_id: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Durable insert into SQLite, JSON ledger, and snapshot archive.
        Returns the created record dict, or None if debounced or already recorded for session.
        """
        now = time.time()
        if not self.can_record(student_id):
            return None

        now_utc = datetime.now(UTC)
        now_iso = now_utc.isoformat()
        eff_lecture_date = lecture_date or now_utc.astimezone(IST).strftime("%Y-%m-%d")

        if self.is_student_recorded_in_session(
            student_id,
            session_id,
            target_date=eff_lecture_date,
            subject_code=subject_code,
        ):
            logger.debug(
                "Student %s already recorded for session %s on %s. Skipping duplicate.",
                student_id,
                session_id,
                eff_lecture_date,
            )
            return None

        self.last_recorded[student_id] = now
        record_id = str(uuid.uuid4())
        face_conf = round(confidence_score, 4) if "FACE" in channel.upper() else None

        # Save snapshot evidence
        snapshot_filename = f"attendance_{student_id}_{int(now)}.jpg"
        snapshot_path = SCANS_DIR / snapshot_filename
        if frame is not None:
            try:
                cv2.imwrite(str(snapshot_path), frame)
            except (cv2.error, OSError) as e:
                logger.warning("Failed to save attendance snapshot: %s", e)
                snapshot_filename = None
        else:
            snapshot_filename = None

        record = {
            "record_id": record_id,
            "session_id": session_id,
            "student_id": student_id,
            "student_name": student_name,
            "channel": channel,
            "confidence_score": round(confidence_score, 4),
            "snapshot_path": str(snapshot_path) if snapshot_filename else None,
            "timestamp_utc": now_iso,
            "status": "PRESENT",
            "lecture_date": eff_lecture_date,
            "subject_code": subject_code,
            "period_index": period_index,
        }

        # 1. SQLite insert
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO attendance_records 
                    (record_id, session_id, student_id, student_name, channel, confidence_score, snapshot_path, timestamp_utc, status, subject_code, period_index, lecture_date, face_confidence, device_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        record_id,
                        session_id,
                        student_id,
                        student_name,
                        channel,
                        confidence_score,
                        str(snapshot_path) if snapshot_filename else None,
                        now_iso,
                        "PRESENT",
                        subject_code,
                        period_index,
                        eff_lecture_date,
                        face_conf,
                        device_id,
                    ),
                )
                conn.commit()
        except sqlite3.Error as e:
            logger.error("Failed to insert attendance record into SQLite: %s", e)
            return None

        # 2. Append to JSON audit ledger
        self._append_to_ledger(record)

        logger.info(
            "ATTENDANCE RECORDED: %s (%s) via %s [Confidence: %.2f] at %s",
            student_id,
            student_name,
            channel,
            confidence_score,
            now_iso,
        )
        return record

    def _append_to_ledger(self, record: dict[str, Any]) -> None:
        """Appends record to local JSON ledger."""
        ledger = []
        if self.ledger_path.exists():
            try:
                with open(self.ledger_path, encoding="utf-8") as f:
                    ledger = json.load(f)
            except (json.JSONDecodeError, OSError):
                ledger = []

        ledger.append(record)
        try:
            with open(self.ledger_path, "w", encoding="utf-8") as f:
                json.dump(ledger, f, indent=2)
        except (OSError, TypeError) as e:
            logger.error("Failed to write to attendance ledger: %s", e)

    def get_student_session_record(
        self,
        student_id: str,
        session_id: str = "CSE-AIML-502-SANDHYA",
        target_date: str | None = None,
    ) -> dict[str, Any] | None:
        """Retrieves the student's existing SQLite attendance record for session on target_date."""
        eff_date = target_date or datetime.now(IST).strftime("%Y-%m-%d")
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                SELECT * FROM attendance_records
                WHERE student_id = ?
                  AND session_id = ?
                  AND COALESCE(lecture_date, date(timestamp_utc, '+330 minutes')) = ?
                LIMIT 1;
                """,
                (student_id, session_id, eff_date),
            ).fetchone()
            return dict(row) if row else None

    @staticmethod
    def _parse_iso_utc(ts_str: str) -> datetime:
        parsed = datetime.fromisoformat(str(ts_str).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)

    @classmethod
    def _compute_stay_minutes(
        cls,
        entry_iso: str,
        movement_events: list[dict[str, Any]],
        as_of_utc: datetime,
    ) -> float:
        """Computes cumulative minutes spent inside class across IN -> OUT segments."""
        total_seconds = 0.0
        current_in: datetime | None = cls._parse_iso_utc(entry_iso)
        for ev in movement_events:
            ev_type = str(ev.get("type") or "").upper()
            at_raw = ev.get("at")
            if not at_raw:
                continue
            ev_dt = cls._parse_iso_utc(at_raw)
            if ev_type == "OUT" and current_in is not None:
                total_seconds += max(0.0, (ev_dt - current_in).total_seconds())
                current_in = None
            elif ev_type == "IN" and current_in is None:
                current_in = ev_dt
        if current_in is not None:
            total_seconds += max(0.0, (as_of_utc - current_in).total_seconds())
        return round(total_seconds / 60.0, 2)

    def record_barcode_movement(
        self,
        student_id: str,
        student_name: str,
        session_id: str = "CSE-AIML-502-SANDHYA",
        target_date: str | None = None,
        cooldown_seconds: float = 120.0,
        face_verified_match: bool = False,
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """
        Toggles mid-class Check-Out <-> Re-Entry for an already checked-in student.
        Enforces a minimum cooldown between state flips and marks ABSENT if exit_count > 2.
        """
        existing = self.get_student_session_record(student_id, session_id, target_date=target_date)
        if not existing:
            return {
                "success": False,
                "action": "NOT_CHECKED_IN",
                "message": f"{student_name} ({student_id}) has not checked in yet.",
            }

        now_dt = now_utc.astimezone(UTC) if now_utc else datetime.now(UTC)
        now_iso = now_dt.isoformat()

        try:
            movement_events: list[dict[str, Any]] = json.loads(
                existing.get("movement_events_json") or "[]"
            )
            if not isinstance(movement_events, list):
                movement_events = []
        except (json.JSONDecodeError, TypeError):
            movement_events = []

        last_ts_raw = (
            movement_events[-1].get("at")
            if movement_events and movement_events[-1].get("at")
            else existing.get("timestamp_utc")
        )
        if last_ts_raw and cooldown_seconds > 0:
            last_dt = self._parse_iso_utc(str(last_ts_raw))
            elapsed_s = (now_dt - last_dt).total_seconds()
            if elapsed_s < cooldown_seconds:
                rem_s = round(cooldown_seconds - elapsed_s, 1)
                return {
                    "success": False,
                    "action": "COOLDOWN_ACTIVE",
                    "remaining_seconds": rem_s,
                    "exit_count": int(existing.get("exit_count") or 0),
                    "is_checked_out": bool(existing.get("is_checked_out")),
                    "message": f"Cooldown active for {student_name} ({student_id}): wait {int(rem_s)}s before scanning again.",
                }

        currently_out = bool(existing.get("is_checked_out"))
        prev_exits = int(existing.get("exit_count") or 0)

        if not currently_out:
            new_checked_out = 1
            new_exit_count = prev_exits + 1
            new_check_out_time = now_iso
            movement_events.append(
                {
                    "type": "OUT",
                    "at": now_iso,
                    "exit_index": new_exit_count,
                    "face_matched": face_verified_match,
                }
            )
            stay_mins = self._compute_stay_minutes(existing["timestamp_utc"], movement_events, now_dt)
            if new_exit_count > 2:
                new_status = "ABSENT"
                action = "AUTO_ABSENT_MAX_EXITS"
                msg = f"Marked ABSENT: {student_name} ({student_id}) exceeded 2 check-outs ({new_exit_count}x)."
            else:
                new_status = "PRESENT" if str(existing.get("status") or "").upper() in ("PRESENT", "LATE") else str(existing.get("status") or "PRESENT")
                action = "CHECKED_OUT"
                msg = f"Checked Out ({new_exit_count}x): {student_name} ({student_id}) at {now_dt.astimezone(IST).strftime('%I:%M %p')}."
        else:
            new_checked_out = 0
            new_exit_count = prev_exits
            new_check_out_time = existing.get("check_out_time")
            movement_events.append(
                {
                    "type": "IN",
                    "at": now_iso,
                    "reentry_index": new_exit_count,
                    "face_matched": face_verified_match,
                }
            )
            stay_mins = self._compute_stay_minutes(existing["timestamp_utc"], movement_events, now_dt)
            new_status = "ABSENT" if new_exit_count > 2 else "PRESENT"
            action = "RE_ENTERED"
            msg = f"Re-Entered Class: {student_name} ({student_id}) [Exits: {new_exit_count}]."

        events_json = json.dumps(movement_events)
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    UPDATE attendance_records
                    SET status = ?,
                        check_out_time = ?,
                        is_checked_out = ?,
                        exit_count = ?,
                        stay_duration_minutes = ?,
                        movement_events_json = ?
                    WHERE record_id = ?;
                    """,
                    (
                        new_status,
                        new_check_out_time,
                        new_checked_out,
                        new_exit_count,
                        stay_mins,
                        events_json,
                        existing["record_id"],
                    ),
                )
                conn.commit()
        except sqlite3.Error as exc:
            logger.error("Failed to update barcode movement for %s: %s", student_id, exc)
            return {
                "success": False,
                "action": "DB_ERROR",
                "message": "Database update failed while recording movement.",
            }

        self._append_to_ledger(
            {
                "record_id": existing["record_id"],
                "session_id": session_id,
                "student_id": student_id,
                "student_name": student_name,
                "action": action,
                "status": new_status,
                "exit_count": new_exit_count,
                "is_checked_out": bool(new_checked_out),
                "check_out_time": new_check_out_time,
                "stay_duration_minutes": stay_mins,
                "timestamp_utc": now_iso,
            }
        )

        logger.info("BARCODE MOVEMENT: %s -> %s (exits=%d, stay=%.2fm)", student_id, action, new_exit_count, stay_mins)
        return {
            "success": True,
            "action": action,
            "status": new_status,
            "exit_count": new_exit_count,
            "is_checked_out": bool(new_checked_out),
            "check_in_time": existing.get("timestamp_utc"),
            "check_out_time": new_check_out_time,
            "stay_duration_minutes": stay_mins,
            "movement_events": movement_events,
            "timestamp_utc": now_iso,
            "message": msg,
        }

    def get_recent_records(self, limit: int = 10) -> list[dict[str, Any]]:
        """Retrieves recent records from SQLite."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM attendance_records
                ORDER BY timestamp_utc DESC
                LIMIT ?
            """,
                (limit,),
            )
            return [dict(row) for row in cursor.fetchall()]
