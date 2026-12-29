"""
Historical Attendance Dataset Import Engine.
Parses, validates, and ingests historical academic attendance spreadsheets (XLSX, CSV)
into Smart Attendance edge database with strict provenance and timetable alignment.
"""

from __future__ import annotations

import csv
import hashlib
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import datetime, UTC
from pathlib import Path
from typing import Any
import re
import uuid

import openpyxl

from app.core.logging import logger
from app.services.hermes.historical.timetable_matcher import TimetableMatcher

DEFAULT_DB_PATH = Path("data/attendance.db")


class HistoricalImportError(Exception):
    """Base exception for historical attendance import failures."""
    pass


class UnapprovedImportError(HistoricalImportError):
    """Raised when an import attempt lacks explicit, valid faculty/admin approval."""
    pass


class ImportApprovalMismatchError(HistoricalImportError):
    """Raised when an approval token does not match the file's current SHA-256 checksum."""
    pass


@dataclass
class ParsedAttendanceRecord:
    record_id: str
    session_id: str
    student_id: str
    student_name: str
    subject_code: str
    lecture_date: str
    period_index: int | None
    status: str  # ATTENDED, ABSENT_UNEXCUSED, EXCUSED_MEDICAL, EXCUSED_OD, CANCELLED_OR_NOT_CONDUCTED_SESSION, UNVERIFIED
    match_status: str  # CONDUCTED_TIMETABLE_MATCH, RESCHEDULED_OR_EXTRA_LECTURE, OFF_TIMETABLE_UNMATCHED, COLLEGE_HOLIDAY
    source_row_hash: str
    source_sheet: str
    source_row_index: int
    legacy_row_hash: str = ""


@dataclass
class ParsedAggregateSummary:
    summary_id: str
    student_id: str
    student_name: str
    subject_code: str
    month_or_term: str
    total_conducted: int
    total_attended: int
    medical_excused: int
    od_excused: int
    attendance_percentage: float
    source_sheet: str
    source_row_index: int
    source_row_hash: str
    original_subject_code: str = ""
    subject_name: str = ""


@dataclass
class ImportPreviewSummary:
    file_path: str
    detected_format: str
    total_source_rows: int
    valid_records: int
    invalid_records: int
    duplicate_records: int
    unmatched_students: list[str]
    unmatched_subjects: list[str]
    unmatched_timetable_entries: list[dict[str, Any]]
    date_range: dict[str, str | None]
    total_distinct_students: int
    total_distinct_subjects: int
    total_distinct_sessions: int
    source_file_checksum: str = ""
    import_batch_id: str = ""
    aggregate_summary_records: int = 0
    quarantined_records: list[dict[str, Any]] = field(default_factory=list)


class HistoricalAttendanceImporter:
    """
    Modular, format-agnostic tabular attendance ingestion pipeline.
    Reconciles records with MIT Thandavapura 5th Sem timetable and preserves
    source file immutability with SHA-256 verification and biometric null-guards.
    """

    def __init__(
        self,
        db_path: Path = DEFAULT_DB_PATH,
        timetable_matcher: TimetableMatcher | None = None,
    ):
        self.db_path = db_path
        self.matcher = timetable_matcher or TimetableMatcher()
        self.quarantine_log: list[dict[str, Any]] = []
        self.aggregate_summaries: list[ParsedAggregateSummary] = []

    def _normalize_usn(self, raw_usn: str) -> str:
        """Cleans and standardizes student USN to uppercase."""
        return raw_usn.strip().upper().replace(" ", "")

    def _normalize_status(
        self, raw_val: Any, context_info: dict[str, Any] | None = None
    ) -> str:
        """
        Maps spreadsheet status codes to canonical enum values:
        - ATTENDED (canonical, alias for PRESENT)
        - ABSENT_UNEXCUSED (canonical, alias for ABSENT)
        - EXCUSED_MEDICAL (excused on certified medical grounds)
        - EXCUSED_OD (excused on institutional On-Duty representation)
        - CANCELLED_OR_NOT_CONDUCTED_SESSION (session cancelled / not conducted)
        - UNVERIFIED (ambiguous / unknown status code quarantined for review)
        """
        if raw_val is None:
            return "ABSENT_UNEXCUSED"
        s = str(raw_val).strip().upper()
        if not s or s in ("-", "NA", "N/A", "NULL"):
            if context_info:
                self.quarantine_log.append({
                    "type": "EMPTY_OR_UNSPECIFIED_STATUS",
                    "raw_status": raw_val,
                    "reason": "Empty or N/A attendance cell quarantined as UNVERIFIED",
                    **context_info,
                })
            return "UNVERIFIED"

        if s in ("P", "PRESENT", "1", "YES", "TRUE", "Y", "ATTENDED"):
            return "ATTENDED"
        if s in ("A", "ABSENT", "0", "NO", "FALSE", "N", "ABSENT_UNEXCUSED"):
            return "ABSENT_UNEXCUSED"
        if s in ("OD", "ON DUTY", "ON_DUTY", "DUTY", "SPORTS", "NSS", "EXCUSED_OD"):
            return "EXCUSED_OD"
        if s in ("M", "ML", "MED", "MEDICAL", "CONDONED", "EXCUSED_MEDICAL", "EXCUSED_MEDICAL_OD"):
            return "EXCUSED_MEDICAL"
        if s in ("CANCELLED", "CANCELED", "NOT_CONDUCTED", "NO_CLASS", "SUSPENDED", "HOLIDAY"):
            return "CANCELLED_OR_NOT_CONDUCTED_SESSION"

        # Ambiguous status code -> quarantine
        if context_info:
            self.quarantine_log.append({
                "type": "AMBIGUOUS_STATUS_CODE",
                "raw_status": s,
                "reason": f"Unrecognized status code '{raw_val}'; quarantined as UNVERIFIED",
                **context_info,
            })
        return "UNVERIFIED"

    def _parse_date_string(self, raw_date: Any) -> str | None:
        """Normalizes varied date formats into canonical YYYY-MM-DD."""
        if isinstance(raw_date, datetime):
            return raw_date.strftime("%Y-%m-%d")

        s = str(raw_date).strip().split(" ")[0]
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d"):
            try:
                dt = datetime.strptime(s, fmt)
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue
        return None

    def _detect_file_format(self, sheet_rows: list[list[Any]]) -> str:
        """
        Infers whether sheet is:
        - EVENT_LOG: Row-wise events (Date, USN, Subject, Status)
        - GRID_MATRIX: Matrix where rows are students and columns are dates
        - AGGREGATE_SUMMARY: Student-wise cumulative totals (Conducted, Attended)
        - MULTI_SUBJECT_CUMULATIVE_REGISTER: Matrix where rows are students and columns are multi-subject [Classes/Attended, %]
        """
        if not sheet_rows:
            return "UNKNOWN"

        # Check for Multi-Subject Cumulative / IA Shortage Register (e.g. Sheet2)
        # Check first 5 rows for USN/SL NO. and multi-subject classes/percentage subheaders
        for r_idx in range(min(5, len(sheet_rows))):
            row_cells = [str(c).strip().upper() for c in sheet_rows[r_idx] if c is not None]
            if "USN" in row_cells or "SL NO." in row_cells:
                if r_idx + 1 < len(sheet_rows):
                    next_row_cells = [str(c).strip().upper() for c in sheet_rows[r_idx + 1] if c is not None]
                    if any("CLASSES" in c for c in next_row_cells) or any("%" in c for c in next_row_cells):
                        return "MULTI_SUBJECT_CUMULATIVE_REGISTER"
                subj_matches = sum(1 for c in row_cells if any(prefix in c for prefix in ("BCS", "BAI", "BRMK", "BCA", "BTE")))
                if subj_matches >= 3:
                    return "MULTI_SUBJECT_CUMULATIVE_REGISTER"

        header = [str(cell).strip().upper() for cell in sheet_rows[0] if cell is not None]

        # Check for Aggregate Summary
        if any(h in header for h in ("TOTAL CONDUCTED", "CLASSES CONDUCTED", "ATTENDED", "TOTAL PRESENT")):
            return "AGGREGATE_SUMMARY"

        # Check for Event Log
        if any(h in header for h in ("USN", "STUDENT ID", "STUDENT_ID")) and any(
            h in header for h in ("DATE", "ATTENDANCE DATE", "TIMESTAMP")
        ):
            return "EVENT_LOG"

        # Check for Grid Matrix (Dates in header row)
        date_header_count = 0
        for cell in sheet_rows[0]:
            if self._parse_date_string(cell):
                date_header_count += 1

        if date_header_count >= 2:
            return "GRID_MATRIX"

        # Default fallback: inspect second row if first was title
        if len(sheet_rows) > 1:
            date_header_count_r2 = sum(1 for c in sheet_rows[1] if self._parse_date_string(c))
            if date_header_count_r2 >= 2:
                return "GRID_MATRIX"

        return "EVENT_LOG"

    def _compute_row_hash(
        self,
        file_name: str,
        sheet_name: str,
        row_idx: int,
        student_id: str,
        date_str: str,
        subject_code: str,
        period: int | None,
    ) -> tuple[str, str]:
        """
        Generates idempotent row hashes:
        1. Canonical SHA-256 row hash (semantic data independent of transient file names).
        2. Legacy MD5 row hash (for 100% backward compatibility with earlier imported rows).
        """
        canonical_raw = f"CANONICAL_V2:{sheet_name}:{student_id}:{date_str}:{subject_code}:{period}"
        canonical_sha256 = hashlib.sha256(canonical_raw.encode("utf-8")).hexdigest()

        legacy_raw = f"{file_name}:{sheet_name}:{row_idx}:{student_id}:{date_str}:{subject_code}:{period}"
        legacy_md5 = hashlib.md5(legacy_raw.encode("utf-8")).hexdigest()
        return canonical_sha256, legacy_md5

    def parse_sheet_records(
        self,
        file_path: Path,
        sheet_name: str,
        rows: list[list[Any]],
    ) -> tuple[list[ParsedAttendanceRecord], list[dict[str, Any]]]:
        """Parses sheet rows into normalized ParsedAttendanceRecord instances."""
        records: list[ParsedAttendanceRecord] = []
        invalid_rows: list[dict[str, Any]] = []

        if not rows:
            return records, invalid_rows

        fmt = self._detect_file_format(rows)
        file_name = file_path.name

        if fmt == "EVENT_LOG":
            # Find column indices from header
            header = [str(c).strip().upper() if c is not None else "" for c in rows[0]]
            col_usn = -1
            col_name = -1
            col_date = -1
            col_subj = -1
            col_period = -1
            col_status = -1

            for idx, h in enumerate(header):
                if h in ("USN", "STUDENT ID", "STUDENT_ID", "ID"):
                    col_usn = idx
                elif h in ("STUDENT NAME", "NAME", "STUDENT"):
                    col_name = idx
                elif h in ("DATE", "ATTENDANCE DATE", "LECTURE DATE"):
                    col_date = idx
                elif h in ("SUBJECT", "COURSE", "SUBJECT CODE", "COURSE CODE", "SUB"):
                    col_subj = idx
                elif h in ("PERIOD", "SLOT", "HOUR", "PERIOD INDEX"):
                    col_period = idx
                elif h in ("STATUS", "ATTENDANCE", "PRESENT/ABSENT", "P/A"):
                    col_status = idx

            for r_idx, row in enumerate(rows[1:], start=2):
                if not any(row):
                    continue

                usn = self._normalize_usn(str(row[col_usn])) if col_usn != -1 and col_usn < len(row) and row[col_usn] else ""
                if not usn:
                    invalid_rows.append({"sheet": sheet_name, "row": r_idx, "reason": "Missing USN"})
                    continue

                name = str(row[col_name]).strip() if col_name != -1 and col_name < len(row) and row[col_name] else f"Student {usn}"
                date_val = self._parse_date_string(row[col_date]) if col_date != -1 and col_date < len(row) else None
                if not date_val:
                    invalid_rows.append({"sheet": sheet_name, "row": r_idx, "reason": f"Invalid date: {row[col_date] if col_date < len(row) else ''}"})
                    continue

                raw_subj = str(row[col_subj]).strip() if col_subj != -1 and col_subj < len(row) and row[col_subj] else "BCS 501"
                period_idx: int | None = None
                if col_period != -1 and col_period < len(row) and row[col_period] is not None:
                    try:
                        period_idx = int(str(row[col_period]).strip())
                    except ValueError:
                        period_idx = 1
                else:
                    period_idx = 1

                raw_status = row[col_status] if col_status != -1 and col_status < len(row) else "PRESENT"
                status = self._normalize_status(
                    raw_status,
                    context_info={"file": file_name, "sheet": sheet_name, "row": r_idx, "student_id": usn}
                )

                # Validate against timetable
                tt_val = self.matcher.validate_session(date_val, raw_subj, period_idx)
                norm_subject = tt_val["subject_code"]
                match_status = tt_val["match_status"]

                if match_status == "OFF_TIMETABLE_UNMATCHED":
                    self.quarantine_log.append({
                        "type": "OFF_TIMETABLE_UNMATCHED",
                        "file": file_name,
                        "sheet": sheet_name,
                        "row": r_idx,
                        "student_id": usn,
                        "date": date_val,
                        "raw_subject": raw_subj,
                        "reason": tt_val["notes"],
                    })

                canonical_hash, legacy_md5 = self._compute_row_hash(
                    file_name, sheet_name, r_idx, usn, date_val, norm_subject, period_idx
                )
                session_id = f"HIST-{date_val}-P{period_idx}-{norm_subject.replace(' ', '')}"
                rec_id = f"hist-{canonical_hash[:16]}"

                records.append(
                    ParsedAttendanceRecord(
                        record_id=rec_id,
                        session_id=session_id,
                        student_id=usn,
                        student_name=name,
                        subject_code=norm_subject,
                        lecture_date=date_val,
                        period_index=period_idx,
                        status=status,
                        match_status=match_status,
                        source_row_hash=canonical_hash,
                        source_sheet=sheet_name,
                        source_row_index=r_idx,
                        legacy_row_hash=legacy_md5,
                    )
                )

        elif fmt == "GRID_MATRIX":
            # Grid layout: Row 1 has dates; Column 0 is USN, Column 1 is Name
            header_row = rows[0]
            date_cols: list[tuple[int, str]] = []  # (col_index, date_str)

            for c_idx, cell in enumerate(header_row):
                d_str = self._parse_date_string(cell)
                if d_str:
                    date_cols.append((c_idx, d_str))

            # Subject could be sheet name or default
            subj_candidate = sheet_name
            norm_subj = self.matcher.normalize_subject_code(subj_candidate) or "BCS 501"

            for r_idx, row in enumerate(rows[1:], start=2):
                if not any(row):
                    continue
                raw_usn = str(row[0]) if len(row) > 0 and row[0] is not None else ""
                usn = self._normalize_usn(raw_usn)
                if not usn or len(usn) < 3:
                    continue

                name = str(row[1]).strip() if len(row) > 1 and row[1] is not None else f"Student {usn}"

                for c_idx, date_val in date_cols:
                    if c_idx < len(row):
                        cell_val = row[c_idx]
                        status = self._normalize_status(
                            cell_val,
                            context_info={"file": file_name, "sheet": sheet_name, "row": r_idx, "student_id": usn}
                        )
                        period_idx = 1
                        tt_val = self.matcher.validate_session(date_val, norm_subj, period_idx)
                        norm_subject = tt_val["subject_code"]
                        match_status = tt_val["match_status"]

                        canonical_hash, legacy_md5 = self._compute_row_hash(
                            file_name, sheet_name, r_idx, usn, date_val, norm_subject, period_idx
                        )
                        session_id = f"HIST-{date_val}-P{period_idx}-{norm_subject.replace(' ', '')}"
                        rec_id = f"hist-{canonical_hash[:16]}"

                        records.append(
                            ParsedAttendanceRecord(
                                record_id=rec_id,
                                session_id=session_id,
                                student_id=usn,
                                student_name=name,
                                subject_code=norm_subject,
                                lecture_date=date_val,
                                period_index=period_idx,
                                status=status,
                                match_status=match_status,
                                source_row_hash=canonical_hash,
                                source_sheet=sheet_name,
                                source_row_index=r_idx,
                                legacy_row_hash=legacy_md5,
                            )
                        )

        elif fmt == "AGGREGATE_SUMMARY":
            header = [str(c).strip().upper() if c is not None else "" for c in rows[0]]
            col_usn = -1
            col_name = -1
            col_conducted = -1
            col_attended = -1
            col_med = -1
            col_od = -1
            col_subj = -1

            for idx, h in enumerate(header):
                if h in ("USN", "STUDENT ID", "STUDENT_ID", "ID"):
                    col_usn = idx
                elif h in ("STUDENT NAME", "NAME", "STUDENT"):
                    col_name = idx
                elif any(k in h for k in ("CONDUCTED", "TOTAL CLASSES", "TOTAL_CLASSES", "HELD")):
                    col_conducted = idx
                elif any(k in h for k in ("ATTENDED", "PRESENT", "TOTAL PRESENT")):
                    col_attended = idx
                elif any(k in h for k in ("MEDICAL", "ML", "MED")):
                    col_med = idx
                elif any(k in h for k in ("OD", "DUTY", "ON DUTY")):
                    col_od = idx
                elif any(k in h for k in ("SUBJECT", "COURSE", "SUB")):
                    col_subj = idx

            subj_candidate = sheet_name
            if col_subj != -1 and len(rows) > 1 and col_subj < len(rows[1]) and rows[1][col_subj]:
                subj_candidate = str(rows[1][col_subj]).strip()
            norm_subj = self.matcher.normalize_subject_code(subj_candidate) or "BCS 501"

            for r_idx, row in enumerate(rows[1:], start=2):
                if not any(row):
                    continue
                raw_usn = str(row[col_usn]) if col_usn != -1 and col_usn < len(row) and row[col_usn] else ""
                usn = self._normalize_usn(raw_usn)
                if not usn or len(usn) < 3:
                    continue

                name = str(row[col_name]).strip() if col_name != -1 and col_name < len(row) and row[col_name] else f"Student {usn}"

                try:
                    conducted = int(float(str(row[col_conducted]).strip())) if col_conducted != -1 and col_conducted < len(row) and row[col_conducted] is not None else 0
                except (ValueError, TypeError):
                    conducted = 0

                try:
                    attended = int(float(str(row[col_attended]).strip())) if col_attended != -1 and col_attended < len(row) and row[col_attended] is not None else 0
                except (ValueError, TypeError):
                    attended = 0

                try:
                    med = int(float(str(row[col_med]).strip())) if col_med != -1 and col_med < len(row) and row[col_med] is not None else 0
                except (ValueError, TypeError):
                    med = 0

                try:
                    od = int(float(str(row[col_od]).strip())) if col_od != -1 and col_od < len(row) and row[col_od] is not None else 0
                except (ValueError, TypeError):
                    od = 0

                pct = round(((attended + od) / max(conducted, 1)) * 100, 1)
                row_raw = f"AGG:{sheet_name}:{r_idx}:{usn}:{norm_subj}:{conducted}:{attended}"
                row_hash = hashlib.sha256(row_raw.encode("utf-8")).hexdigest()

                self.aggregate_summaries.append(
                    ParsedAggregateSummary(
                        summary_id=f"agg-{row_hash[:16]}",
                        student_id=usn,
                        student_name=name,
                        subject_code=norm_subj,
                        month_or_term="HISTORICAL_TERM",
                        total_conducted=conducted,
                        total_attended=attended,
                        medical_excused=med,
                        od_excused=od,
                        attendance_percentage=pct,
                        source_sheet=sheet_name,
                        source_row_index=r_idx,
                        source_row_hash=row_hash,
                    )
                )

        elif fmt == "MULTI_SUBJECT_CUMULATIVE_REGISTER":
            # 1. Locate header row containing USN
            hdr_idx = -1
            for idx, r in enumerate(rows[:5]):
                if any(str(c).strip().upper() == "USN" for c in r if c is not None):
                    hdr_idx = idx
                    break

            if hdr_idx == -1:
                invalid_rows.append({"sheet": sheet_name, "row": 1, "reason": "Could not locate USN header in multi-subject register"})
                return records, invalid_rows

            header_row = rows[hdr_idx]
            sub_header_row = rows[hdr_idx + 1] if hdr_idx + 1 < len(rows) else []

            col_usn = -1
            col_name = -1
            for c_idx, c in enumerate(header_row):
                val = str(c).strip().upper() if c is not None else ""
                if val == "USN":
                    col_usn = c_idx
                elif val in ("NAME", "STUDENT NAME"):
                    col_name = c_idx

            # 2. Extract multi-subject columns
            subjects_meta: list[dict[str, Any]] = []
            for c_idx in range(col_name + 1 if col_name != -1 else col_usn + 1, len(header_row)):
                cell_val = header_row[c_idx]
                if cell_val:
                    raw_header = str(cell_val).strip()
                    norm_code = self.matcher.normalize_subject_code(raw_header)
                    if not norm_code:
                        continue

                    subj_info = self.matcher.subjects_by_code.get(norm_code, {})
                    full_name = subj_info.get("name", raw_header.replace("\n", " / "))

                    conducted = 0
                    if c_idx < len(sub_header_row) and sub_header_row[c_idx]:
                        m = re.search(r"\((\s*\d+)\)", str(sub_header_row[c_idx]))
                        if m:
                            conducted = int(m.group(1))

                    pct_col = c_idx + 1
                    subjects_meta.append({
                        "col_att": c_idx,
                        "col_pct": pct_col,
                        "raw_header": raw_header.replace("\n", " / "),
                        "canonical_code": norm_code,
                        "subject_name": full_name,
                        "conducted": conducted,
                    })

            # Quarantine criteria:
            # 1. Sheet name indicates duplicate/draft (e.g. '(2)', 'copy', 'draft')
            # 2. Contains 7th sem or non-5th sem subjects (e.g., BCA701, BAI702, BCS703, BCS714D, BTE755C)
            # 3. Not all subjects are legitimate 5th sem timetable subjects
            has_7th_sem_codes = any(re.search(r'[A-Z]{3}7\d{2}', s["raw_header"]) for s in subjects_meta)
            is_secondary_sheet = any(term in sheet_name.lower() for term in ("(2)", "(3)", "copy", "draft", "test"))
            if has_7th_sem_codes or is_secondary_sheet:
                self.quarantine_log.append({
                    "type": "UNMAPPED_DRAFT_OR_OTHER_SEMESTER_SHEET",
                    "file": file_name,
                    "sheet": sheet_name,
                    "reason": "Secondary or 7th Semester template sheet quarantined; excluded from 5th sem real import",
                    "detected_subjects": [s["raw_header"] for s in subjects_meta],
                })
                return records, invalid_rows

            # Check if sheet contains 5th sem timetable subjects
            valid_5th_sem = [s for s in subjects_meta if s["canonical_code"] in self.matcher.subjects_by_code]
            if not valid_5th_sem or len(valid_5th_sem) < 5:
                self.quarantine_log.append({
                    "type": "UNMAPPED_SEMESTER_TEMPLATE_SHEET",
                    "file": file_name,
                    "sheet": sheet_name,
                    "reason": "Sheet subject codes do not match 5th Sem CSE-AIML timetable; quarantined",
                    "detected_subjects": [s["raw_header"] for s in subjects_meta],
                })
                return records, invalid_rows

            term_label = "1st IA"
            if len(rows) > 0 and rows[0] and any("1ST IA" in str(c).upper() for c in rows[0] if c):
                term_label = "1st IA"

            # 3. Parse student data rows
            for r_idx in range(hdr_idx + 2, len(rows)):
                row = rows[r_idx]
                if not any(row):
                    continue
                raw_usn = str(row[col_usn]).strip() if col_usn != -1 and col_usn < len(row) and row[col_usn] is not None else ""
                usn = self._normalize_usn(raw_usn)
                if not usn or len(usn) < 5 or not any(char.isdigit() for char in usn):
                    # Footer row (e.g. Note : or HoD)
                    continue

                name = str(row[col_name]).strip() if col_name != -1 and col_name < len(row) and row[col_name] is not None else f"Student {usn}"

                for s in subjects_meta:
                    try:
                        att = int(float(str(row[s["col_att"]]).strip())) if s["col_att"] < len(row) and row[s["col_att"]] is not None else 0
                    except (ValueError, TypeError):
                        att = 0

                    try:
                        pct = round(float(str(row[s["col_pct"]]).strip()), 2) if s["col_pct"] < len(row) and row[s["col_pct"]] is not None else round((att / max(s["conducted"], 1)) * 100, 2)
                    except (ValueError, TypeError):
                        pct = round((att / max(s["conducted"], 1)) * 100, 2)

                    row_raw = f"AGG_REAL_V1:{sheet_name}:{usn}:{s['canonical_code']}:{s['conducted']}:{att}"
                    row_hash = hashlib.sha256(row_raw.encode("utf-8")).hexdigest()

                    self.aggregate_summaries.append(
                        ParsedAggregateSummary(
                            summary_id=f"agg-{row_hash[:16]}",
                            student_id=usn,
                            student_name=name,
                            subject_code=s["canonical_code"],
                            month_or_term=term_label,
                            total_conducted=s["conducted"],
                            total_attended=att,
                            medical_excused=0,
                            od_excused=0,
                            attendance_percentage=pct,
                            source_sheet=sheet_name,
                            source_row_index=r_idx,
                            source_row_hash=row_hash,
                            original_subject_code=s["raw_header"],
                            subject_name=s["subject_name"],
                        )
                    )

        return records, invalid_rows

    def load_tabular_data(self, file_path: Path) -> dict[str, list[list[Any]]]:
        """Loads all sheets from XLSX or CSV into raw rows."""
        sheets: dict[str, list[list[Any]]] = {}

        if file_path.suffix.lower() in (".xlsx", ".xlsm", ".xltx"):
            wb = openpyxl.load_workbook(file_path, data_only=True)
            for sname in wb.sheetnames:
                ws = wb[sname]
                sheet_rows: list[list[Any]] = []
                for r in ws.iter_rows(values_only=True):
                    sheet_rows.append(list(r))
                sheets[sname] = sheet_rows
        elif file_path.suffix.lower() == ".csv":
            with open(file_path, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f)
                sheets["Sheet1"] = [row for row in reader]

        return sheets

    def generate_preview(self, file_path: Path) -> ImportPreviewSummary:
        """Generates dry-run import preview with validation statistics without altering DB."""
        file_checksum = hashlib.sha256(file_path.read_bytes()).hexdigest()
        sheets = self.load_tabular_data(file_path)
        all_records: list[ParsedAttendanceRecord] = []
        all_invalid: list[dict[str, Any]] = []
        detected_formats: set[str] = set()

        for sname, rows in sheets.items():
            fmt = self._detect_file_format(rows)
            detected_formats.add(fmt)
            recs, invalids = self.parse_sheet_records(file_path, sname, rows)
            all_records.extend(recs)
            all_invalid.extend(invalids)

        # Calculate distincts and date range
        dates = [r.lecture_date for r in all_records if r.lecture_date]
        min_date = min(dates) if dates else None
        max_date = max(dates) if dates else None

        students = {r.student_id for r in all_records}
        subjects = {r.subject_code for r in all_records}
        sessions = {r.session_id for r in all_records}

        all_students = students | {a.student_id for a in self.aggregate_summaries}
        all_subjects = subjects | {a.subject_code for a in self.aggregate_summaries}
        total_valid = len(all_records) + len(self.aggregate_summaries)

        if not min_date and not max_date and self.aggregate_summaries:
            terms = {a.month_or_term for a in self.aggregate_summaries}
            min_date = next(iter(terms)) if terms else "1st IA"
            max_date = min_date

        # Check existing duplicates in DB (checking canonical and legacy hashes)
        duplicate_count = 0
        if self.db_path.exists() and all_records:
            with sqlite3.connect(self.db_path) as conn:
                cur = conn.cursor()
                all_hashes = [r.source_row_hash for r in all_records] + [
                    r.legacy_row_hash for r in all_records if r.legacy_row_hash
                ]
                # Chunked hash check
                for i in range(0, len(all_hashes), 500):
                    batch = all_hashes[i : i + 500]
                    placeholders = ",".join("?" for _ in batch)
                    cur.execute(f"SELECT COUNT(*) FROM attendance_records WHERE source_row_hash IN ({placeholders})", batch)
                    duplicate_count += cur.fetchone()[0]

        unmatched_tt = [
            asdict(r)
            for r in all_records
            if r.match_status in ("OFF_TIMETABLE_UNMATCHED", "COLLEGE_HOLIDAY")
        ][:20]

        return ImportPreviewSummary(
            file_path=str(file_path),
            detected_format=" / ".join(detected_formats) or "UNKNOWN",
            total_source_rows=sum(len(r) for r in sheets.values()),
            valid_records=len(all_records),
            invalid_records=len(all_invalid),
            duplicate_records=duplicate_count,
            unmatched_students=[],
            unmatched_subjects=[s for s in all_subjects if s not in self.matcher.subjects_by_code],
            unmatched_timetable_entries=unmatched_tt,
            date_range={"start": min_date, "end": max_date},
            total_distinct_students=len(all_students),
            total_distinct_subjects=len(all_subjects),
            total_distinct_sessions=len(sessions) if sessions else len(all_subjects),
            source_file_checksum=file_checksum,
            import_batch_id="",
            aggregate_summary_records=len(self.aggregate_summaries),
            quarantined_records=self.quarantine_log[:50],
        )

    def create_approval(
        self,
        file_checksum: str,
        approver_user_id: str,
        approver_name: str,
        notes: str = "",
        token: str | None = None,
    ) -> str:
        """
        Creates an explicit, auditable approval token for a specific source file SHA-256 checksum.
        Stage 2 of the 3-stage governance import workflow.
        """
        approval_token = token or f"APPR-{file_checksum[:8].upper()}-{uuid.uuid4().hex[:8].upper()}"
        now_utc = datetime.now(UTC).isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO import_approvals (
                    approval_token, source_file_checksum, approver_user_id,
                    approver_name, notes, created_at_utc, is_consumed, consumed_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, 0, NULL)
                """,
                (approval_token, file_checksum, approver_user_id, approver_name, notes, now_utc),
            )
            conn.commit()

        logger.info(
            "Created historical import approval token %s for checksum %s by %s",
            approval_token,
            file_checksum[:12],
            approver_name,
        )
        return approval_token

    def import_file(
        self,
        file_path: Path,
        approval_token: str | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """
        Executes idempotent insertion of historical attendance records into attendance_records.
        Enforces strict biometric null-guard (face_confidence=NULL, liveness=NULL, snapshot=NULL)
        and requires explicit faculty/admin approval token tied to file SHA-256 checksum.
        """
        file_checksum = hashlib.sha256(file_path.read_bytes()).hexdigest()
        batch_id = f"BATCH-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"

        preview = self.generate_preview(file_path)
        preview.import_batch_id = batch_id
        if dry_run:
            return {"status": "DRY_RUN", "preview": asdict(preview)}

        # Stage 3 Enforcement: Explicit Human Approval Token Verification
        if not approval_token:
            raise UnapprovedImportError(
                "Import rejected: Explicit faculty/admin approval token is required before importing attendance data."
            )

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(
                """
                SELECT approval_token, source_file_checksum, approver_user_id, approver_name, is_consumed
                FROM import_approvals
                WHERE approval_token = ?
                """,
                (approval_token,),
            )
            appr_row = cur.fetchone()
            if not appr_row:
                raise UnapprovedImportError(f"Import rejected: Approval token '{approval_token}' was not found.")
            if appr_row["is_consumed"]:
                raise UnapprovedImportError(f"Import rejected: Approval token '{approval_token}' has already been consumed.")
            if appr_row["source_file_checksum"] != file_checksum:
                raise ImportApprovalMismatchError(
                    f"Import rejected: File SHA-256 checksum ({file_checksum}) does not match approval token checksum ({appr_row['source_file_checksum']})."
                )

            approver_name = appr_row["approver_name"]

            # Consume the approval token
            cur.execute(
                """
                UPDATE import_approvals
                SET is_consumed = 1, consumed_at_utc = ?
                WHERE approval_token = ?
                """,
                (datetime.now(UTC).isoformat(), approval_token),
            )
            conn.commit()

        self.quarantine_log.clear()
        self.aggregate_summaries.clear()
        sheets = self.load_tabular_data(file_path)
        all_records: list[ParsedAttendanceRecord] = []
        for sname, rows in sheets.items():
            recs, _ = self.parse_sheet_records(file_path, sname, rows)
            all_records.extend(recs)

        inserted_count = 0
        skipped_count = 0

        with sqlite3.connect(self.db_path) as conn:
            cur = conn.cursor()

            # 1. Insert aggregate summaries if present
            if self.aggregate_summaries:
                for agg in self.aggregate_summaries:
                    cur.execute(
                        """
                        INSERT OR REPLACE INTO aggregate_attendance_summaries (
                            summary_id, import_batch_id, source_file_checksum, source_sheet,
                            student_id, student_name, subject_code, original_subject_code,
                            subject_name, month_or_term, total_conducted, total_attended,
                            medical_excused, od_excused, attendance_percentage, created_at_utc
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            agg.summary_id,
                            batch_id,
                            file_checksum,
                            agg.source_sheet,
                            agg.student_id,
                            agg.student_name,
                            agg.subject_code,
                            agg.original_subject_code,
                            agg.subject_name,
                            agg.month_or_term,
                            agg.total_conducted,
                            agg.total_attended,
                            agg.medical_excused,
                            agg.od_excused,
                            agg.attendance_percentage,
                            datetime.now(UTC).isoformat(),
                        ),
                    )
                inserted_count += len(self.aggregate_summaries)

            # 2. Insert event-log / grid records with strict biometric null-guards
            for r in all_records:
                # Check for duplicate by canonical hash, legacy hash, or (session_id, student_id)
                cur.execute(
                    """
                    SELECT record_id FROM attendance_records
                    WHERE source_row_hash = ? OR source_row_hash = ? OR (session_id = ? AND student_id = ?)
                    """,
                    (r.source_row_hash, r.legacy_row_hash, r.session_id, r.student_id),
                )
                existing = cur.fetchone()
                if existing:
                    skipped_count += 1
                    continue

                timestamp_utc = f"{r.lecture_date}T08:30:00Z"
                cur.execute(
                    """
                    INSERT INTO attendance_records (
                        record_id, session_id, student_id, student_name,
                        channel, confidence_score, snapshot_path, timestamp_utc,
                        status, provenance, subject_code, period_index, lecture_date,
                        source_row_hash, match_status, source_file_checksum,
                        import_batch_id, source_sheet, source_row_index,
                        face_confidence, liveness_score, device_id,
                        approved_by, approval_token
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r.record_id,
                        r.session_id,
                        r.student_id,
                        r.student_name,
                        "LECTURER_EXCEL_IMPORT",
                        None,  # Strict Null-Guard: No fake biometric confidence
                        None,  # Strict Null-Guard: No fake snapshot path
                        timestamp_utc,
                        r.status,
                        "LECTURER_HISTORICAL_IMPORT",
                        r.subject_code,
                        r.period_index,
                        r.lecture_date,
                        r.source_row_hash,
                        r.match_status,
                        file_checksum,
                        batch_id,
                        r.source_sheet,
                        r.source_row_index,
                        None,  # Strict Null-Guard: face_confidence = NULL
                        None,  # Strict Null-Guard: liveness_score = NULL
                        None,  # Strict Null-Guard: device_id = NULL
                        approver_name,
                        approval_token,
                    ),
                )
                inserted_count += 1

            conn.commit()

        logger.info(
            "Historical Import completed: %d inserted, %d skipped duplicates from %s [Batch: %s, SHA256: %s, Approver: %s]",
            inserted_count,
            skipped_count,
            file_path.name,
            batch_id,
            file_checksum[:12],
            approver_name,
        )

        return {
            "status": "SUCCESS",
            "file": file_path.name,
            "import_batch_id": batch_id,
            "source_file_checksum": file_checksum,
            "approval_token": approval_token,
            "approved_by": approver_name,
            "inserted_records": inserted_count,
            "skipped_duplicates": skipped_count,
            "preview": asdict(preview),
            "quarantined_sessions_count": len(self.quarantine_log),
        }
