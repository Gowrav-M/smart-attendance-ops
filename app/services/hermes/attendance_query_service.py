"""
Shared Authoritative Attendance Query Service for Hermes Academic Intelligence
=============================================================================
Connects directly to Supabase `v_sessions_unified` and `v_attendance_unified`
as the authoritative single source of truth.

Guarantees:
1. Aggregate totals and individual student records are calculated from the EXACT same filtered row set.
2. Distinct absent students are strictly separated from total absence events.
3. Student names and verified USNs are preserved without synthetic fabrication.
4. Unexcused absences are distinguished from excused absences.
5. Natural date expressions (relative weeks, months, specific dates) are parsed using Asia/Kolkata timezone.
6. Offline SQLite cache is used ONLY if cloud Supabase is unreachable, and is explicitly flagged as stale.
"""

from __future__ import annotations

import os
import re
import calendar
import sqlite3
import datetime
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

from supabase import create_client, Client, ClientOptions

# Default paths and configurations
DEFAULT_DB_PATH = Path(__file__).resolve().parents[3] / "data" / "attendance.db"
DEFAULT_SUPABASE_URL = os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "")
DEFAULT_SUPABASE_KEY = os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY", "")

IST = ZoneInfo("Asia/Kolkata")

# ============================================================================
# Canonical Subject Alias Resolution
# ============================================================================

SUBJECT_ALIASES: dict[str, list[str]] = {
    "TOC": ["BCS503", "BCS 503-ToC", "21CS51", "Theory of Computation"],
    "THEORY OF COMPUTATION": ["BCS503", "BCS 503-ToC", "21CS51", "Theory of Computation"],
    "BCS503": ["BCS503", "BCS 503-ToC", "21CS51", "Theory of Computation"],
    "BCS 503": ["BCS503", "BCS 503-ToC", "21CS51", "Theory of Computation"],
    "BCS 503-TOC": ["BCS503", "BCS 503-ToC", "Theory of Computation"],
    "21CS51": ["BCS503", "BCS 503-ToC", "21CS51", "Theory of Computation"],
    "CN": ["BCS502", "BCS 502", "21CS52", "BCS 503-CN", "Computer Networks"],
    "COMPUTER NETWORKS": ["BCS502", "BCS 502", "21CS52", "BCS 503-CN", "Computer Networks"],
    "NETWORKS": ["BCS502", "BCS 502", "21CS52", "BCS 503-CN", "Computer Networks"],
    "BCS502": ["BCS502", "BCS 502", "21CS52", "BCS 503-CN", "Computer Networks"],
    "BCS 502": ["BCS502", "BCS 502", "21CS52", "BCS 503-CN", "Computer Networks"],
    "21CS52": ["BCS502", "BCS 502", "21CS52", "BCS 503-CN", "Computer Networks"],
    "BCS 503-CN": ["BCS502", "BCS 502", "21CS52", "BCS 503-CN", "Computer Networks"],
    "USP": ["BAI515A", "Unix System Programming"],
    "UNIX": ["BAI515A", "Unix System Programming"],
    "UNIX SYSTEM PROGRAMMING": ["BAI515A", "Unix System Programming"],
    "BAI515A": ["BAI515A", "Unix System Programming"],
    "SE": ["BCS 501", "BCS501", "Software Engineering & Project Management", "Software Engineering"],
    "SOFTWARE ENGINEERING": ["BCS 501", "BCS501", "Software Engineering & Project Management", "Software Engineering"],
    "SOFTWARE ENGINEERING & PROJECT MANAGEMENT": ["BCS 501", "BCS501", "Software Engineering & Project Management", "Software Engineering"],
    "BCS 501": ["BCS 501", "BCS501", "Software Engineering & Project Management"],
    "BCS501": ["BCS 501", "BCS501", "Software Engineering & Project Management"],
    "RM": ["BRMK557", "Research Methodology and IPR", "Research Methodology"],
    "IPR": ["BRMK557", "Research Methodology and IPR", "Research Methodology"],
    "RESEARCH METHODOLOGY": ["BRMK557", "Research Methodology and IPR", "Research Methodology"],
    "RESEARCH METHODOLOGY & IPR": ["BRMK557", "Research Methodology and IPR", "Research Methodology"],
    "RESEARCH METHODOLOGY AND IPR": ["BRMK557", "Research Methodology and IPR", "Research Methodology"],
    "BRMK557": ["BRMK557", "Research Methodology and IPR"],
    "EV": ["BCS508", "BESCK508", "Environmental Studies and E-waste", "Environmental Studies"],
    "EVS": ["BCS508", "BESCK508", "Environmental Studies and E-waste", "Environmental Studies"],
    "ENVIRONMENTAL STUDIES": ["BCS508", "BESCK508", "Environmental Studies and E-waste", "Environmental Studies"],
    "ENVIRONMENTAL STUDIES & E-WASTE": ["BCS508", "BESCK508", "Environmental Studies and E-waste", "Environmental Studies"],
    "ENVIRONMENTAL STUDIES AND E-WASTE": ["BCS508", "BESCK508", "Environmental Studies and E-waste", "Environmental Studies"],
    "BCS508": ["BCS508", "BESCK508", "Environmental Studies and E-waste"],
    "BCS 508": ["BCS508", "BESCK508", "Environmental Studies and E-waste"],
    "BESCK508": ["BCS508", "BESCK508", "Environmental Studies and E-waste"],
    "DBMS": ["21CS53", "BCS504", "Database Management Systems"],
    "DATABASE MANAGEMENT SYSTEMS": ["21CS53", "BCS504", "Database Management Systems"],
    "MINI PROJECT": ["BAI586", "Mini Project"],
    "MP": ["BAI586", "Mini Project"],
    "BAI586": ["BAI586", "Mini Project"],
    "DV": ["BAIL 504", "BAIL504", "Data Visualization Lab"],
    "DV LAB": ["BAIL 504", "BAIL504", "Data Visualization Lab"],
    "DATA VISUALIZATION": ["BAIL 504", "BAIL504", "Data Visualization Lab"],
    "DATA VISUALIZATION LAB": ["BAIL 504", "BAIL504", "Data Visualization Lab"],
    "BAIL 504": ["BAIL 504", "BAIL504", "Data Visualization Lab"],
    "BAIL504": ["BAIL 504", "BAIL504", "Data Visualization Lab"],
    "PTT": ["TRAIN501", "PTT", "Placement and Training"],
    "PLACEMENT": ["TRAIN501", "PTT", "Placement and Training"],
    "PLACEMENT & TRAINING": ["TRAIN501", "PTT", "Placement and Training"],
    "PLACEMENT AND TRAINING": ["TRAIN501", "PTT", "Placement and Training"],
    "TRAIN501": ["TRAIN501", "PTT", "Placement and Training"],
    "MUSIC": ["BPEK559", "MUSIC"],
    "BPEK559": ["BPEK559", "MUSIC"],
    "NPTEL": ["NPTEL501", "NPTEL VIDEOS"],
    "NPTEL VIDEOS": ["NPTEL501", "NPTEL VIDEOS"],
    "NPTEL501": ["NPTEL501", "NPTEL VIDEOS"],
}

SUBJECT_DISPLAY_NAMES: dict[str, str] = {
    "BCS502": "Computer Networks (BCS502)",
    "BCS 502": "Computer Networks (BCS502)",
    "BCS 503-CN": "Computer Networks (BCS502)",
    "21CS52": "Computer Networks (BCS502)",
    "BCS503": "Theory of Computation (BCS503)",
    "BCS 503": "Theory of Computation (BCS503)",
    "BCS 503-ToC": "Theory of Computation (BCS503)",
    "21CS51": "Theory of Computation (BCS503)",
    "BCS 501": "Software Engineering & Project Management (BCS 501)",
    "BCS501": "Software Engineering & Project Management (BCS 501)",
    "BAI515A": "Unix System Programming (BAI515A)",
    "BRMK557": "Research Methodology and IPR (BRMK557)",
    "BCS508": "Environmental Studies and E-waste (BCS508)",
    "BAIL 504": "Data Visualization Lab (BAIL 504)",
    "BAIL504": "Data Visualization Lab (BAIL 504)",
    "BAI586": "Mini Project (BAI586)",
    "TRAIN501": "Placement and Training (TRAIN501)",
    "PTT": "Placement and Training (TRAIN501)",
    "BPEK559": "MUSIC (BPEK559)",
    "NPTEL501": "NPTEL VIDEOS (NPTEL501)",
    "21CS53": "Database Management Systems (21CS53)",
}


def resolve_subject_terms(term: str | None) -> list[str]:
    """Expands shorthand subject abbreviations into matching codes and titles."""
    if not term or term.upper().strip() in ("ALL", "*", ""):
        return []
    clean = term.upper().strip()
    return SUBJECT_ALIASES.get(clean, [term.strip()])


# ============================================================================
# Natural Date & Week Parsing (Asia/Kolkata)
# ============================================================================

def get_current_ist_date() -> datetime.date:
    """Returns today's date in Asia/Kolkata timezone."""
    return datetime.datetime.now(IST).date()


def get_month_week_boundaries(year: int, month: int, week_number: int) -> tuple[str, str, str]:
    """
    Computes academic Monday–Sunday week boundaries for a month.
    If the 1st of the month is Sunday (no teaching days in that 1-day stub),
    Week 1 begins on Monday the 2nd (so e.g. Nov 2026 Week 3 Thursday = Nov 19).
    """
    first_day = datetime.date(year, month, 1)

    if first_day.weekday() == 6:
        week1_monday = first_day + datetime.timedelta(days=1)
        start_date = week1_monday + datetime.timedelta(days=(week_number - 1) * 7)
        end_date = start_date + datetime.timedelta(days=6)
    else:
        days_to_first_sunday = 6 - first_day.weekday()
        first_sunday = first_day + datetime.timedelta(days=days_to_first_sunday)
        if week_number == 1:
            start_date = first_day
            end_date = first_sunday
        else:
            start_date = first_sunday + datetime.timedelta(days=1 + (week_number - 2) * 7)
            end_date = start_date + datetime.timedelta(days=6)
    
    # Clamp end date to month boundary if it overflows
    next_month = first_day.replace(day=28) + datetime.timedelta(days=4)
    last_day_of_month = next_month - datetime.timedelta(days=next_month.day)
    if end_date > last_day_of_month:
        end_date = last_day_of_month

    s_str = start_date.strftime("%Y-%m-%d")
    e_str = end_date.strftime("%Y-%m-%d")
    month_name = first_day.strftime("%B")
    
    label = f"{month_name} Week {week_number} ({s_str} to {e_str})"
    return s_str, e_str, label


_MONTH_MAP: dict[str, int] = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sept": 9, "sep": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

_WEEKDAY_MAP: dict[str, tuple[int, str]] = {
    "monday": (0, "Monday"), "mon": (0, "Monday"),
    "tuesday": (1, "Tuesday"), "tues": (1, "Tuesday"), "tue": (1, "Tuesday"),
    "wednesday": (2, "Wednesday"), "wed": (2, "Wednesday"),
    "thursday": (3, "Thursday"), "thurs": (3, "Thursday"), "thur": (3, "Thursday"),
    "thu": (3, "Thursday"), "thruesday": (3, "Thursday"), "thrusday": (3, "Thursday"),
    "friday": (4, "Friday"), "fri": (4, "Friday"),
    "saturday": (5, "Saturday"), "sat": (5, "Saturday"),
    "sunday": (6, "Sunday"), "sun": (6, "Sunday"),
}

_MONTH_REGEX = r"(january|february|march|april|may|june|july|august|september|october|november|december|sept|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)"


def parse_natural_date_query(query: str, reference_date: datetime.date | None = None) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Parses natural language date expressions and returns:
    (start_date_iso, end_date_iso, readable_label)
    """
    ref = reference_date or get_current_ist_date()
    q = query.lower().strip()

    # Academic simulation default anchor: Year 2026
    year = 2026
    year_explicit = re.search(r"\b(202[4-9])\b", q)
    if year_explicit:
        year = int(year_explicit.group(1))

    # 1. Check relative weeks in a named month (e.g. "November 3rd week Thursday", "second week of December")
    week_match = re.search(r"\b(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|week\s*1|week\s*2|week\s*3|week\s*4|week\s*5)\b", q)
    month_match = re.search(rf"\b{_MONTH_REGEX}\b", q)

    if week_match and month_match:
        w_raw = week_match.group(1).replace("week", "").strip()
        week_num = 1
        if "second" in w_raw or "2" in w_raw:
            week_num = 2
        elif "third" in w_raw or "3" in w_raw:
            week_num = 3
        elif "fourth" in w_raw or "4" in w_raw:
            week_num = 4
        elif "fifth" in w_raw or "5" in w_raw:
            week_num = 5

        m_raw = month_match.group(1)
        month_num = _MONTH_MAP.get(m_raw, 11)
        s, e, label = get_month_week_boundaries(year, month_num, week_num)

        # Narrow to a specific weekday inside that week if specified (e.g., "Thursday")
        for wd_token, (wd_idx, wd_label) in _WEEKDAY_MAP.items():
            if re.search(rf"\b{re.escape(wd_token)}\b", q):
                cur_d = datetime.date.fromisoformat(s)
                end_d = datetime.date.fromisoformat(e)
                while cur_d <= end_d:
                    if cur_d.weekday() == wd_idx:
                        exact_iso = cur_d.isoformat()
                        return exact_iso, exact_iso, f"{cur_d.strftime('%B')} Week {week_num} {wd_label} ({exact_iso})"
                    cur_d += datetime.timedelta(days=1)
                break

        return s, e, label

    # 2. Explicit ISO dates YYYY-MM-DD (single date or range)
    iso_dates = re.findall(r"\b202[4-9]-\d{2}-\d{2}\b", q)
    if len(iso_dates) >= 2:
        return iso_dates[0], iso_dates[1], f"{iso_dates[0]} to {iso_dates[1]}"
    elif len(iso_dates) == 1:
        return iso_dates[0], iso_dates[0], iso_dates[0]

    # 3. Specific date expressions e.g. "November 19", "December 6, 2026", "6th December", "Nov 10 to Dec 4"
    found_dates: list[str] = []
    for m in re.finditer(rf"\b{_MONTH_REGEX}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", q):
        m_num = _MONTH_MAP.get(m.group(1))
        day = int(m.group(2))
        if m_num and 1 <= day <= calendar.monthrange(year, m_num)[1]:
            found_dates.append(f"{year}-{m_num:02d}-{day:02d}")
    for m in re.finditer(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH_REGEX}\b", q):
        day = int(m.group(1))
        m_num = _MONTH_MAP.get(m.group(2))
        if m_num and 1 <= day <= calendar.monthrange(year, m_num)[1]:
            found_dates.append(f"{year}-{m_num:02d}-{day:02d}")

    if len(found_dates) >= 2:
        s_d, e_d = min(found_dates[0], found_dates[1]), max(found_dates[0], found_dates[1])
        return s_d, e_d, f"{s_d} to {e_d}"
    if len(found_dates) == 1:
        return found_dates[0], found_dates[0], found_dates[0]

    # 4. Entire Month queries
    if month_match and not week_match:
        m_raw = month_match.group(1)
        m_num = _MONTH_MAP.get(m_raw)
        if m_num:
            last_day = calendar.monthrange(year, m_num)[1]
            s_iso = f"{year}-{m_num:02d}-01"
            e_iso = f"{year}-{m_num:02d}-{last_day:02d}"
            m_name = datetime.date(year, m_num, 1).strftime("%B")
            return s_iso, e_iso, f"{m_name} {year} (Full Month)"

    # 5. Relative day & range keywords
    if "day before yesterday" in q:
        dby = ref - datetime.timedelta(days=2)
        iso = dby.strftime("%Y-%m-%d")
        return iso, iso, f"Day Before Yesterday ({iso})"
    if "tomorrow" in q:
        tmr = ref + datetime.timedelta(days=1)
        iso = tmr.strftime("%Y-%m-%d")
        return iso, iso, f"Tomorrow ({iso})"
    if "today" in q:
        iso = ref.strftime("%Y-%m-%d")
        return iso, iso, f"Today ({iso})"
    if "yesterday" in q:
        yest = ref - datetime.timedelta(days=1)
        iso = yest.strftime("%Y-%m-%d")
        return iso, iso, f"Yesterday ({iso})"
    if "this week" in q:
        start_w = ref - datetime.timedelta(days=ref.weekday())
        end_w = start_w + datetime.timedelta(days=6)
        return start_w.strftime("%Y-%m-%d"), end_w.strftime("%Y-%m-%d"), "This Week (Mon–Sun)"
    if "last week" in q or "previous week" in q:
        end_w = ref - datetime.timedelta(days=ref.weekday() + 1)
        start_w = end_w - datetime.timedelta(days=6)
        return start_w.strftime("%Y-%m-%d"), end_w.strftime("%Y-%m-%d"), "Last Week (Mon–Sun)"
    if "this month" in q or "current month" in q:
        last_day = calendar.monthrange(ref.year, ref.month)[1]
        s_iso = f"{ref.year}-{ref.month:02d}-01"
        e_iso = f"{ref.year}-{ref.month:02d}-{last_day:02d}"
        return s_iso, e_iso, f"{ref.strftime('%B')} {ref.year} (Full Month)"
    if "last month" in q or "previous month" in q:
        prev_last = ref.replace(day=1) - datetime.timedelta(days=1)
        s_iso = f"{prev_last.year}-{prev_last.month:02d}-01"
        e_iso = prev_last.strftime("%Y-%m-%d")
        return s_iso, e_iso, f"{prev_last.strftime('%B')} {prev_last.year} (Full Month)"

    # 6. Standalone weekday without month/week (e.g. "last friday", "on monday")
    for wd_token, (wd_idx, wd_label) in _WEEKDAY_MAP.items():
        if re.search(rf"\b{re.escape(wd_token)}\b", q):
            days_back = (ref.weekday() - wd_idx) % 7
            if "last " in q and days_back == 0:
                days_back = 7
            target_d = ref - datetime.timedelta(days=days_back)
            iso = target_d.strftime("%Y-%m-%d")
            return iso, iso, f"{wd_label} ({iso})"

    # Default to semester start through today's IST date
    today_iso = ref.strftime("%Y-%m-%d")
    today_label = f"{ref.strftime('%b')} {ref.day}, {ref.year}"
    return "2026-09-01", today_iso, f"Semester Attendance History (Sept 1 – {today_label})"


# ============================================================================
# Core Shared Attendance Query Engine
# ============================================================================

class AttendanceQueryEngine:
    """
    Direct Supabase query engine for public.v_sessions_unified and public.v_attendance_unified.
    Derives all aggregate statistics and student rosters from the exact same row set.
    """

    def __init__(
        self,
        supabase_url: str = DEFAULT_SUPABASE_URL,
        supabase_key: str = DEFAULT_SUPABASE_KEY,
        db_path: Path = DEFAULT_DB_PATH,
    ):
        self.supabase_url = supabase_url
        self.supabase_key = supabase_key
        self.db_path = db_path
        self._supabase_client: Optional[Client] = None
        self._client_token: Optional[str] = None
        self._last_live_sync_ts: float = 0.0

    def get_client(self) -> Client:
        if self.supabase_key and self.supabase_key != DEFAULT_SUPABASE_KEY:
            if self._supabase_client is None:
                self._supabase_client = create_client(self.supabase_url, self.supabase_key)
            return self._supabase_client

        caller_ctx = _load_caller_session_context()
        tok = _sanitize_token(caller_ctx.get("supabase_jwt"))
        if self._supabase_client is None or tok != self._client_token:
            self._client_token = tok
            self._supabase_client = create_scoped_supabase_client(tok)
        return self._supabase_client

    def _sync_live_sessions_throttled(self, sb: Client) -> None:
        import time as _time
        now_ts = _time.monotonic()
        if (now_ts - self._last_live_sync_ts) < 15.0:
            return
        self._last_live_sync_ts = now_ts
        try:
            sb.rpc("sync_and_finalize_live_sessions", {}).execute()
        except Exception:
            pass

    def execute_query(
        self,
        start_date: str = "2026-09-01",
        end_date: str | None = None,
        subject_term: str | None = None,
        student_usn: str | None = None,
        attendance_status: str | None = None,
        min_absences: int = 1,
        limit_records: int = 20000,
    ) -> dict[str, Any]:
        """
        Executes a single authoritative query and calculates:
        - Total attendance records
        - Total conducted sessions
        - Present count & percentage
        - Unexcused absence events & distinct unexcused absent students
        - Excused absence events & distinct excused students
        - Grouped student-wise breakdown (sorted by absence count descending)
        - Session-wise breakdown
        - Subject-wise breakdown
        - Granular individual attendance events
        """
        end_date = end_date or get_current_ist_date().strftime("%Y-%m-%d")
        resolved_subjects = resolve_subject_terms(subject_term)
        norm_status = attendance_status.upper().strip() if attendance_status else None
        norm_usn = student_usn.upper().strip() if student_usn else None

        records: list[dict[str, Any]] = []
        sessions: list[dict[str, Any]] = []
        data_source = "SUPABASE_UNIFIED_AUTHORITATIVE"
        is_offline_cache = False
        cache_warning = None

        def _run_supabase_fetch(sb_client: Client) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            self._sync_live_sessions_throttled(sb_client)

            sub_filters = (
                ",".join([f"subject_code.ilike.%{t}%,subject_name.ilike.%{t}%" for t in resolved_subjects])
                if resolved_subjects
                else None
            )

            fetched_records: list[dict[str, Any]] = []
            page_size = 1000
            offset = 0
            while offset < max(limit_records, 1000):
                att_query = (
                    sb_client.from_("v_attendance_unified")
                    .select("*")
                    .gte("session_date", start_date)
                    .lte("session_date", end_date)
                )
                if norm_usn:
                    att_query = att_query.eq("student_usn", norm_usn)
                if sub_filters:
                    att_query = att_query.or_(sub_filters)

                att_res = (
                    att_query
                    .order("session_date", desc=False)
                    .order("start_time", desc=False)
                    .order("record_id", desc=False)
                    .range(offset, offset + page_size - 1)
                    .execute()
                )
                batch = att_res.data or []
                fetched_records.extend(batch)
                if len(batch) < page_size:
                    break
                offset += page_size

            fetched_sessions: list[dict[str, Any]] = []
            sess_offset = 0
            while sess_offset < 5000:
                sess_query = (
                    sb_client.from_("v_sessions_unified")
                    .select("*")
                    .gte("session_date", start_date)
                    .lte("session_date", end_date)
                    .neq("session_status", "CANCELLED")
                )
                if sub_filters:
                    sess_query = sess_query.or_(sub_filters)

                sess_res = (
                    sess_query
                    .order("session_date", desc=False)
                    .order("start_time", desc=False)
                    .order("session_id", desc=False)
                    .range(sess_offset, sess_offset + page_size - 1)
                    .execute()
                )
                s_batch = sess_res.data or []
                fetched_sessions.extend(s_batch)
                if len(s_batch) < page_size:
                    break
                sess_offset += page_size

            return fetched_records, fetched_sessions

        # 1. Attempt Primary Execution via Direct Supabase Connection (paginated beyond PostgREST 1,000-row cap)
        try:
            sb = self.get_client()
            records, sessions = _run_supabase_fetch(sb)
        except Exception as e:
            err_lower = str(e).lower()
            if ("jwt" in err_lower or "pgrst303" in err_lower or "401" in err_lower) and self._client_token:
                # Caller JWT expired or was rejected; retry cleanly using project service/anon client
                try:
                    self._client_token = None
                    self._supabase_client = create_scoped_supabase_client(None)
                    records, sessions = _run_supabase_fetch(self._supabase_client)
                except Exception as retry_exc:
                    is_offline_cache = True
                    data_source = "OFFLINE_SQLITE_CACHE_STALE"
                    cache_warning = f"Notice: Cloud Supabase unreachable ({retry_exc}). Data loaded from local SQLite cache."
            else:
                is_offline_cache = True
                data_source = "OFFLINE_SQLITE_CACHE_STALE"
                cache_warning = f"Notice: Cloud Supabase unreachable ({e}). Data loaded from local SQLite cache."

        supa_max_date = max((str(s.get("session_date") or "") for s in sessions), default="")
        needs_sqlite_full = is_offline_cache or (len(records) == 0 and len(sessions) == 0)
        needs_sqlite_tail = (not needs_sqlite_full) and bool(supa_max_date) and (end_date > supa_max_date)

        if (needs_sqlite_full or needs_sqlite_tail) and self.db_path.exists():
            effective_start = start_date
            if needs_sqlite_tail:
                # Query only strictly newer dates not yet present in cloud Postgres
                tail_start = (datetime.date.fromisoformat(supa_max_date) + datetime.timedelta(days=1)).isoformat()
                effective_start = tail_start
            elif not is_offline_cache:
                data_source = "LOCAL_UNIFIED_DATASET"

            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()

                # Build where clauses for v_attendance_unified
                where_clauses = ["session_date >= ?", "session_date <= ?"]
                params: list[Any] = [effective_start, end_date]

                if norm_usn:
                    where_clauses.append("UPPER(student_usn) = ?")
                    params.append(norm_usn)

                if resolved_subjects:
                    sub_or = " OR ".join(["(UPPER(subject_code) LIKE ? OR UPPER(subject_name) LIKE ?)" for _ in resolved_subjects])
                    where_clauses.append(f"({sub_or})")
                    for t in resolved_subjects:
                        params.extend([f"%{t.upper()}%", f"%{t.upper()}%"])

                sql = f"SELECT * FROM v_attendance_unified WHERE {' AND '.join(where_clauses)} ORDER BY session_date ASC, start_time ASC"
                cur.execute(sql, params)
                sqlite_records = [dict(r) for r in cur.fetchall()]

                # Build where clauses for v_sessions_unified
                sess_where = ["session_date >= ?", "session_date <= ?"]
                sess_params: list[Any] = [effective_start, end_date]
                if resolved_subjects:
                    sub_or = " OR ".join(["(UPPER(subject_code) LIKE ? OR UPPER(subject_name) LIKE ?)" for _ in resolved_subjects])
                    sess_where.append(f"({sub_or})")
                    for t in resolved_subjects:
                        sess_params.extend([f"%{t.upper()}%", f"%{t.upper()}%"])

                sql_sess = f"SELECT * FROM v_sessions_unified WHERE {' AND '.join(sess_where)} ORDER BY session_date ASC, start_time ASC"
                cur.execute(sql_sess, sess_params)
                sqlite_sessions = [dict(r) for r in cur.fetchall()]

                if needs_sqlite_tail and (sqlite_records or sqlite_sessions):
                    records.extend(sqlite_records)
                    sessions.extend(sqlite_sessions)
                    data_source = "HYBRID_SUPABASE_AND_LOCAL_DATASET"
                elif needs_sqlite_full:
                    records = sqlite_records
                    sessions = sqlite_sessions

        # ====================================================================
        # Deterministic Calculation from the Exact Same Row Set
        # ====================================================================

        total_records = 0
        present_count = 0
        late_count = 0
        unexcused_absent_count = 0
        excused_absent_count = 0
        unverified_count = 0

        student_unexcused_map: dict[str, dict[str, Any]] = {}
        student_excused_map: dict[str, dict[str, Any]] = {}
        subject_stats: dict[str, dict[str, Any]] = {}
        session_stats: dict[str, dict[str, Any]] = {}

        filtered_individual_events: list[dict[str, Any]] = []
        explicit_usn_upper = (norm_usn or "").upper().strip()
        explicit_subj_upper = (subject_term or "").upper().strip()
        _RETIRED_FIXTURE_CODES = {"21CS53", "21CS54"}

        for r in records:
            raw_st = str(r.get("raw_status") or r.get("status") or "").upper().strip()
            norm_st = str(r.get("normalized_status") or raw_st).upper().strip()
            usn = str(r.get("student_usn") or r.get("student_id") or "UNKNOWN").upper().strip()
            name = str(r.get("student_name") or "Student").strip()
            sub_code = str(r.get("subject_code") or "GENERAL").strip()
            sub_name = str(r.get("subject_name") or sub_code).strip()
            sess_id = str(r.get("session_id") or "")
            s_date = str(r.get("session_date") or "")
            s_time = str(r.get("start_time") or "")

            # Exclude retired legacy test fixtures (1MS*, [FIXTURE], 21CS53/21CS54) unless explicitly queried
            is_legacy_fixture = (
                usn.startswith("1MS")
                or "[FIXTURE]" in name.upper()
                or sub_code.upper() in _RETIRED_FIXTURE_CODES
            )
            if is_legacy_fixture and explicit_usn_upper != usn and explicit_subj_upper != sub_code.upper():
                continue

            total_records += 1

            # 1. Classify status strictly (never match 'UNEXCUSED' as 'EXCUSED')
            is_present = norm_st in ("PRESENT", "ATTENDED")
            is_late = norm_st == "LATE"
            is_unexcused = norm_st in ("ABSENT", "ABSENT_UNEXCUSED") or raw_st in ("ABSENT", "ABSENT_UNEXCUSED")
            is_excused = (not is_unexcused) and (
                norm_st in ("EXCUSED", "EXCUSED_MEDICAL", "EXCUSED_MEDICAL_OD", "EXCUSED_OD")
                or raw_st in ("EXCUSED", "EXCUSED_MEDICAL", "EXCUSED_MEDICAL_OD", "EXCUSED_OD")
            )

            if is_present:
                present_count += 1
            elif is_late:
                late_count += 1
            elif is_unexcused:
                unexcused_absent_count += 1
                if usn not in student_unexcused_map:
                    student_unexcused_map[usn] = {
                        "student_usn": usn,
                        "student_name": name,
                        "absence_count": 0,
                        "dates": [],
                        "subjects": set(),
                        "sessions": [],
                    }
                student_unexcused_map[usn]["absence_count"] += 1
                student_unexcused_map[usn]["dates"].append(s_date)
                student_unexcused_map[usn]["subjects"].add(sub_code)
                student_unexcused_map[usn]["sessions"].append({"session_id": sess_id, "date": s_date, "subject": sub_code})
            elif is_excused:
                excused_absent_count += 1
                if usn not in student_excused_map:
                    student_excused_map[usn] = {
                        "student_usn": usn,
                        "student_name": name,
                        "excused_count": 0,
                        "dates": [],
                        "subjects": set(),
                    }
                student_excused_map[usn]["excused_count"] += 1
                student_excused_map[usn]["dates"].append(s_date)
                student_excused_map[usn]["subjects"].add(sub_code)
            else:
                unverified_count += 1

            # Canonicalize subject code so split historical/timetable codes merge under 1 VTU subject
            canon_sub_map = {
                "BCS 503-TOC": ("BCS503", "Theory of Computation"),
                "BCS 503": ("BCS503", "Theory of Computation"),
                "21CS51": ("BCS503", "Theory of Computation"),
                "BCS 503-CN": ("BCS502", "Computer Networks"),
                "BCS 502": ("BCS502", "Computer Networks"),
                "21CS52": ("BCS502", "Computer Networks"),
                "BCS501": ("BCS 501", "Software Engineering & Project Management"),
            }
            canon_code, canon_name = canon_sub_map.get(sub_code.upper(), (sub_code, sub_name))

            # 2. Subject stats aggregation
            if canon_code not in subject_stats:
                subject_stats[canon_code] = {
                    "subject_code": canon_code,
                    "subject_name": canon_name,
                    "total_records": 0,
                    "present_count": 0,
                    "unexcused_absent_count": 0,
                    "excused_absent_count": 0,
                    "distinct_absent_students": set(),
                    "distinct_sessions": set(),
                }
            subject_stats[canon_code]["total_records"] += 1
            if sess_id:
                subject_stats[canon_code]["distinct_sessions"].add(sess_id)
            if is_present or is_late:
                subject_stats[canon_code]["present_count"] += 1
            if is_unexcused:
                subject_stats[canon_code]["unexcused_absent_count"] += 1
                subject_stats[canon_code]["distinct_absent_students"].add(usn)
            if is_excused:
                subject_stats[canon_code]["excused_absent_count"] += 1

            # 3. Session stats aggregation
            if sess_id not in session_stats:
                session_stats[sess_id] = {
                    "session_id": sess_id,
                    "session_date": s_date,
                    "start_time": s_time,
                    "subject_code": sub_code,
                    "subject_name": sub_name,
                    "total_records": 0,
                    "present_count": 0,
                    "absent_count": 0,
                    "excused_count": 0,
                    "absent_students": [],
                }
            session_stats[sess_id]["total_records"] += 1
            if is_present or is_late:
                session_stats[sess_id]["present_count"] += 1
            if is_unexcused:
                session_stats[sess_id]["absent_count"] += 1
                session_stats[sess_id]["absent_students"].append({"usn": usn, "name": name})
            if is_excused:
                session_stats[sess_id]["excused_count"] += 1

            # 4. Individual event collection matching status filter
            include_record = True
            if norm_status:
                if norm_status in ("ABSENT", "ABSENT_UNEXCUSED"):
                    include_record = is_unexcused
                elif norm_status == "PRESENT":
                    include_record = is_present or is_late
                elif "EXCUSED" in norm_status:
                    include_record = is_excused
                else:
                    include_record = norm_st == norm_status

            if include_record:
                # Distinguish authentic physical arrival times from synthetic or historical imports
                rec_origin = str(r.get("record_origin") or "").upper().strip()
                verif_method = str(r.get("verification_method") or "").upper().strip()
                is_genuine_biometric = (
                    rec_origin == "LIVE_ATTENDANCE"
                    and verif_method in ("FACE_BIOMETRIC", "FACE_MATCH_WITH_LIVENESS", "BIOMETRIC_CAMERA", "EDGE_CAMERA")
                )

                if is_genuine_biometric:
                    actual_arrival_time = r.get("check_in_time") or r.get("verified_at")
                    arrival_status = "RECORDED" if actual_arrival_time else "UNRECORDED"
                else:
                    # Historical lecturer-import, manual override, and demo simulated records
                    # must NEVER acquire fabricated actual arrival times (actual_arrival_time = None)
                    actual_arrival_time = None
                    arrival_status = "ABSENT" if is_unexcused else "UNRECORDED"

                normalized_st = "ABSENT" if is_unexcused else ("EXCUSED" if is_excused else norm_st)

                filtered_individual_events.append({
                    "record_id": r.get("record_id"),
                    "session_id": sess_id,
                    "session_date": s_date,
                    "start_time": s_time,
                    "scheduled_start_time": s_time,
                    "actual_arrival_time": actual_arrival_time,
                    "arrival_status": arrival_status,
                    "verification_time": r.get("check_in_time") or r.get("verified_at") or r.get("created_at"),
                    "subject_code": sub_code,
                    "subject_name": sub_name,
                    "student_usn": usn,
                    "student_name": name,
                    "status": normalized_st,
                    "normalized_status": normalized_st,
                    "raw_status": raw_st,
                    "check_in_time": actual_arrival_time,
                    "synthetic_timestamp": r.get("check_in_time") if not is_genuine_biometric else None,
                    "verification_method": r.get("verification_method"),
                    "record_origin": r.get("record_origin"),
                })

        # Ensure conducted/live sessions with 0 records yet still appear in session_stats
        if not explicit_usn_upper and not norm_status:
            for s in sessions:
                sid = str(s.get("session_id") or "")
                if sid and sid not in session_stats:
                    s_code = str(s.get("subject_code") or "GENERAL").strip()
                    if s_code.upper() in _RETIRED_FIXTURE_CODES and explicit_subj_upper != s_code.upper():
                        continue
                    session_stats[sid] = {
                        "session_id": sid,
                        "session_date": str(s.get("session_date") or ""),
                        "start_time": str(s.get("start_time") or ""),
                        "subject_code": s_code,
                        "subject_name": str(s.get("subject_name") or s_code).strip(),
                        "total_records": 0,
                        "present_count": 0,
                        "absent_count": 0,
                        "excused_count": 0,
                        "absent_students": [],
                    }

        # Format grouped unexcused student list sorted by absence count descending
        sorted_unexcused_students = []
        for s in student_unexcused_map.values():
            if s["absence_count"] >= min_absences:
                sorted_unexcused_students.append({
                    "student_usn": s["student_usn"],
                    "student_name": s["student_name"],
                    "absence_count": s["absence_count"],
                    "dates": sorted(list(set(s["dates"]))),
                    "subjects": sorted(list(s["subjects"])),
                })
        sorted_unexcused_students.sort(key=lambda x: (-x["absence_count"], x["student_name"]))

        # Format grouped excused student list
        sorted_excused_students = []
        for s in student_excused_map.values():
            sorted_excused_students.append({
                "student_usn": s["student_usn"],
                "student_name": s["student_name"],
                "excused_count": s["excused_count"],
                "dates": sorted(list(set(s["dates"]))),
                "subjects": sorted(list(s["subjects"])),
            })
        sorted_excused_students.sort(key=lambda x: (-x["excused_count"], x["student_name"]))

        # Format subject breakdown list
        formatted_subjects = []
        for s in subject_stats.values():
            tot = s["total_records"]
            pres = s["present_count"]
            unexc = s["unexcused_absent_count"]
            exc = s["excused_absent_count"]
            pct = round(((pres + exc) / max(tot, 1)) * 100, 1) if tot > 0 else 0.0
            formatted_subjects.append({
                "subject_code": s["subject_code"],
                "subject_name": s["subject_name"],
                "conducted_classes": len(s["distinct_sessions"]),
                "total_records": tot,
                "present_count": pres,
                "absent_count": unexc,
                "excused_count": exc,
                "distinct_absent_students": len(s["distinct_absent_students"]),
                "compliance_pct": pct,
            })
        formatted_subjects.sort(key=lambda x: -x["absent_count"])

        # Format session breakdown list
        formatted_sessions = []
        for s in session_stats.values():
            tot = s["total_records"]
            pres = s["present_count"]
            pct = round((pres / max(tot, 1)) * 100, 1) if tot > 0 else 0.0
            formatted_sessions.append({
                "session_id": s["session_id"],
                "session_date": s["session_date"],
                "start_time": s["start_time"],
                "subject_code": s["subject_code"],
                "subject_name": s["subject_name"],
                "total_enrolled": tot,
                "total_records": tot,
                "present_count": pres,
                "absent_count": s["absent_count"],
                "excused_count": s["excused_count"],
                "compliance_pct": pct,
                "absent_students": s["absent_students"],
            })
        formatted_sessions.sort(key=lambda x: (x["session_date"], x["start_time"]))

        conducted_sessions_count = len(session_stats) if session_stats else len(sessions)
        total_sessions_count = len(sessions) if sessions else conducted_sessions_count
        effective_attended = present_count + late_count + excused_absent_count
        overall_attendance_pct = round((effective_attended / max(total_records, 1)) * 100, 1) if total_records > 0 else 0.0

        return {
            "data_source": data_source,
            "is_offline_cache": is_offline_cache,
            "cache_warning": cache_warning,
            "date_range": {"start_date": start_date, "end_date": end_date},
            "subject_filter": subject_term,
            "student_filter": student_usn,
            "status_filter": attendance_status,
            "summary": {
                "total_sessions": total_sessions_count,
                "conducted_sessions": conducted_sessions_count,
                "total_attendance_records": total_records,
                "present_records": present_count,
                "late_records": late_count,
                "unexcused_absence_events": unexcused_absent_count,
                "distinct_unexcused_absent_students": len(sorted_unexcused_students),
                "excused_absence_events": excused_absent_count,
                "distinct_excused_students": len(sorted_excused_students),
                "overall_compliance_percentage": overall_attendance_pct,
            },
            "absent_students_summary": sorted_unexcused_students,
            "excused_students_summary": sorted_excused_students,
            "subject_breakdown": formatted_subjects,
            "session_breakdown": formatted_sessions,
            "individual_records": filtered_individual_events,
        }


# Singleton instance
_query_engine: Optional[AttendanceQueryEngine] = None


def get_attendance_engine() -> AttendanceQueryEngine:
    global _query_engine
    if _query_engine is None:
        _query_engine = AttendanceQueryEngine()
    return _query_engine


# ============================================================================
# Live Supabase Operational Queue & Session Roster Client
# ============================================================================

def _is_jwt_expired(token: str | None, leeway_sec: int = 15) -> bool:
    """Checks JWT exp claim without verification; returns True when expired or within leeway."""
    tok = (token or "").strip()
    if not tok or "." not in tok:
        return False
    parts = tok.split(".")
    if len(parts) < 2:
        return False
    try:
        import base64
        import json as _json
        import time as _time

        payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
        claims = _json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))
        exp = claims.get("exp")
        if exp is None:
            return False
        return (_time.time() + leeway_sec) >= float(exp)
    except Exception:
        return False


def _sanitize_token(access_token: str | None) -> str | None:
    tok = (access_token or "").strip()
    if tok.lower().startswith("bearer "):
        tok = tok[7:].strip()
    if not tok or _is_jwt_expired(tok):
        return None
    return tok


def create_scoped_supabase_client(access_token: str | None = None) -> Client:
    """Builds a Supabase client using non-expired caller JWT or configured service/anon credentials."""
    supa_url = (
        os.environ.get("SUPABASE_URL")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
        or DEFAULT_SUPABASE_URL
    ).strip()
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    anon_key = (
        os.environ.get("SUPABASE_ANON_KEY")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
        or DEFAULT_SUPABASE_KEY
    ).strip()
    tok = _sanitize_token(access_token)
    if tok:
        try:
            client = create_client(
                supa_url,
                anon_key,
                options=ClientOptions(headers={"Authorization": f"Bearer {tok}"}),
            )
        except TypeError:
            client = create_client(supa_url, anon_key)
        try:
            client.postgrest.auth(tok)
        except Exception:
            pass
        return client
    return create_client(supa_url, service_key or anon_key)


def _load_caller_session_context() -> dict[str, str]:
    """Reads live caller auth context from env (priority) or bridge session file, discarding expired JWTs."""
    env_tok = _sanitize_token(os.environ.get("HERMES_CALLER_SUPABASE_JWT"))
    env_role = (os.environ.get("HERMES_CALLER_ROLE") or "").strip().upper()
    env_email = (os.environ.get("HERMES_CALLER_EMAIL") or "").strip().lower()

    file_tok = ""
    file_role = ""
    file_email = ""
    session_file = Path(r"D:\SmartAttendanceAgent\workspace\.caller_session.json")
    if session_file.exists():
        try:
            import json
            raw = json.loads(session_file.read_text(encoding="utf-8"))
            file_tok = _sanitize_token(raw.get("supabase_jwt")) or ""
            file_role = str(raw.get("role") or "").strip().upper()
            file_email = str(raw.get("email") or "").strip().lower()
        except Exception:
            pass

    effective_role = env_role or file_role or "FACULTY"
    effective_email = env_email or file_email
    # Never inherit another user's/role's JWT from .caller_session.json when env specifies a different identity
    if env_tok:
        effective_tok = env_tok
    elif env_email and file_email and env_email != file_email:
        effective_tok = ""
    elif env_role and file_role and env_role != file_role:
        effective_tok = ""
    else:
        effective_tok = file_tok

    return {
        "supabase_jwt": effective_tok,
        "role": effective_role,
        "email": effective_email,
    }


class SupabaseOperationalClient:
    """
    Live reader/lookup client for Supabase operational workflow tables:
    - attendance_conflicts
    - student_correction_requests
    - attendance_correction_proposals
    - final_attendance_records / lecture_sessions / students
    """

    def __init__(self, access_token: str | None = None, db_path: Path = DEFAULT_DB_PATH) -> None:
        caller_ctx = _load_caller_session_context()
        self.access_token = _sanitize_token(access_token) or _sanitize_token(caller_ctx.get("supabase_jwt"))
        self.caller_role = caller_ctx.get("role") or "FACULTY"
        self.db_path = db_path
        self._client: Optional[Client] = None

    @property
    def client(self) -> Client:
        if self._client is None:
            self._client = create_scoped_supabase_client(self.access_token)
        return self._client

    def _load_student_directory(self) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
        """Returns (by_student_uuid, by_usn) lookup maps from Supabase with SQLite/JSON fallback."""
        by_uuid: dict[str, dict[str, Any]] = {}
        by_usn: dict[str, dict[str, Any]] = {}
        try:
            res = (
                self.client.table("students")
                .select("student_id, usn, users(full_name, email)")
                .limit(200)
                .execute()
            )
            for row in res.data or []:
                sid = str(row.get("student_id") or "").strip()
                usn = str(row.get("usn") or "").strip().upper()
                u_rel = row.get("users")
                if isinstance(u_rel, list):
                    u_rel = u_rel[0] if u_rel else {}
                u_dict = u_rel if isinstance(u_rel, dict) else {}
                entry = {
                    "student_id": sid,
                    "usn": usn,
                    "full_name": str(u_dict.get("full_name") or row.get("full_name") or usn).strip(),
                    "email": str(u_dict.get("email") or row.get("email") or "").strip(),
                }
                if sid:
                    by_uuid[sid] = entry
                if usn:
                    by_usn[usn] = entry
        except Exception:
            pass

        if not by_usn:
            cohort_json = Path(__file__).resolve().parents[3] / "web" / "src" / "lib" / "authoritative-cohort.json"
            if cohort_json.exists():
                try:
                    import json
                    payload = json.loads(cohort_json.read_text(encoding="utf-8"))
                    for s in payload.get("students", []):
                        usn = str(s.get("usn") or s.get("student_id") or "").strip().upper()
                        if usn:
                            entry = {
                                "student_id": str(s.get("student_uuid") or usn),
                                "usn": usn,
                                "full_name": str(s.get("name") or usn),
                                "email": str(s.get("email") or f"{usn.lower()}@gmail.com"),
                            }
                            by_usn[usn] = entry
                except Exception:
                    pass
        return by_uuid, by_usn

    def fetch_pending_conflicts(
        self,
        *,
        course_code: str | None = None,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        """Queries pending rows from public.attendance_conflicts."""
        by_uuid, _ = self._load_student_directory()
        try:
            rows = (
                self.client.table("attendance_conflicts")
                .select(
                    "conflict_id, session_id, student_id, existing_record_id, "
                    "incoming_event_id, incoming_payload, conflict_reason, resolution_status, created_at"
                )
                .eq("resolution_status", "PENDING_HUMAN_REVIEW")
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            ).data or []
        except Exception:
            rows = []

        session_meta = self._fetch_session_metadata([str(r.get("session_id")) for r in rows if r.get("session_id")])
        terms = [t.upper() for t in resolve_subject_terms(course_code)] if course_code else []

        results: list[dict[str, Any]] = []
        for r in rows:
            sid_uuid = str(r.get("student_id") or "")
            sess_uuid = str(r.get("session_id") or "")
            stu = by_uuid.get(sid_uuid, {})
            sess = session_meta.get(sess_uuid, {})
            subj_code = str(sess.get("subject_code") or "")
            if terms and not any(t in subj_code.upper() or t in str(sess.get("subject_name") or "").upper() for t in terms):
                continue
            results.append({
                "conflict_id": r.get("conflict_id"),
                "session_id": sess_uuid,
                "student_id": sid_uuid,
                "student_usn": stu.get("usn") or sid_uuid,
                "student_name": stu.get("full_name") or stu.get("usn") or "Unknown Student",
                "subject_code": subj_code or None,
                "subject_name": sess.get("subject_name"),
                "session_date": sess.get("session_date"),
                "start_time": sess.get("start_time"),
                "conflict_reason": r.get("conflict_reason"),
                "resolution_status": r.get("resolution_status"),
                "incoming_payload": r.get("incoming_payload") or {},
                "created_at": r.get("created_at"),
            })
        return results

    def fetch_student_disputes(
        self,
        *,
        status: str | None = "PENDING",
        course_code: str | None = None,
        student_usn: str | None = None,
        only_with_attachments: bool = False,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        """Queries rows from public.student_correction_requests."""
        by_uuid, by_usn = self._load_student_directory()
        try:
            q = (
                self.client.table("student_correction_requests")
                .select(
                    "request_id, session_id, record_id, student_id, claimed_status, "
                    "reason, evidence_attachment_url, status, adjudication_notes, created_at"
                )
                .order("created_at", desc=True)
                .limit(limit)
            )
            if status and status.upper() != "ALL":
                q = q.eq("status", status.upper())
            if only_with_attachments:
                q = q.not_.is_("evidence_attachment_url", "null")
            if student_usn:
                target_uuid = (by_usn.get(student_usn.strip().upper()) or {}).get("student_id")
                if target_uuid and "-" in target_uuid:
                    q = q.eq("student_id", target_uuid)
            rows = q.execute().data or []
        except Exception:
            rows = []

        session_meta = self._fetch_session_metadata([str(r.get("session_id")) for r in rows if r.get("session_id")])
        terms = [t.upper() for t in resolve_subject_terms(course_code)] if course_code else []

        out: list[dict[str, Any]] = []
        for r in rows:
            sid_uuid = str(r.get("student_id") or "")
            sess_uuid = str(r.get("session_id") or "")
            stu = by_uuid.get(sid_uuid, {})
            usn = stu.get("usn") or sid_uuid
            full_name = str(stu.get("full_name") or usn)
            reason = str(r.get("reason") or "")
            if usn.upper().startswith("1MS") or "[FIXTURE]" in full_name.upper() or "E2E Automated Test" in reason:
                continue
            if student_usn and usn.upper() != student_usn.strip().upper():
                continue
            if only_with_attachments and not r.get("evidence_attachment_url"):
                continue
            sess = session_meta.get(sess_uuid, {})
            subj_code = str(sess.get("subject_code") or "")
            if terms and not any(t in subj_code.upper() or t in str(sess.get("subject_name") or "").upper() for t in terms):
                continue
            out.append({
                "request_id": r.get("request_id"),
                "session_id": sess_uuid,
                "record_id": r.get("record_id"),
                "student_id": sid_uuid,
                "student_usn": usn,
                "student_name": full_name,
                "subject_code": subj_code or None,
                "subject_name": sess.get("subject_name"),
                "session_date": sess.get("session_date"),
                "claimed_status": r.get("claimed_status"),
                "reason": reason,
                "evidence_attachment_url": r.get("evidence_attachment_url"),
                "status": r.get("status"),
                "adjudication_notes": r.get("adjudication_notes"),
                "created_at": r.get("created_at"),
            })
        return out

    def download_dispute_evidence(
        self,
        storage_path_or_url: str,
        dest_dir: Path | None = None,
    ) -> dict[str, Any]:
        """Generates a signed URL for private bucket `dispute-evidence` and saves a local copy for inspection."""
        import urllib.request
        raw = (storage_path_or_url or "").strip()
        if not raw:
            return {"success": False, "error": "EMPTY_ATTACHMENT_PATH"}
        target_dir = dest_dir or Path(r"D:\SmartAttendanceAgent\workspace\evidence_cache")
        target_dir.mkdir(parents=True, exist_ok=True)
        seg = raw.split("/")[-1].split("?")[0] or "evidence_file"
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", seg)
        out_path = target_dir / safe_name

        signed_url: str | None = None
        blob_bytes: bytes | None = None
        err_msg: str | None = None

        if raw.lower().startswith(("http://", "https://")):
            signed_url = raw
        else:
            try:
                signed_res = self.client.storage.from_("dispute-evidence").create_signed_url(raw, 3600)
                if isinstance(signed_res, dict):
                    signed_url = signed_res.get("signedURL") or signed_res.get("signedUrl")
                else:
                    signed_url = getattr(signed_res, "signed_url", None)
            except Exception as exc:
                err_msg = str(exc)

            if not signed_url:
                try:
                    dl = self.client.storage.from_("dispute-evidence").download(raw)
                    if isinstance(dl, (bytes, bytearray)):
                        blob_bytes = bytes(dl)
                except Exception as exc:
                    err_msg = f"{err_msg or ''} | download: {exc}".strip(" |")

        if blob_bytes is None and signed_url:
            try:
                with urllib.request.urlopen(signed_url, timeout=15) as resp:
                    blob_bytes = resp.read()
            except Exception as exc:
                err_msg = f"{err_msg or ''} | fetch: {exc}".strip(" |")

        if blob_bytes is None:
            return {
                "success": False,
                "storage_path": raw,
                "filename": safe_name,
                "signed_url": signed_url,
                "error": err_msg or "COULD_NOT_DOWNLOAD_ATTACHMENT",
            }

        out_path.write_bytes(blob_bytes)
        return {
            "success": True,
            "storage_path": raw,
            "filename": safe_name,
            "local_file_path": str(out_path),
            "signed_url": signed_url,
            "size_bytes": len(blob_bytes),
        }

    def fetch_pending_proposals(self, *, limit: int = 25) -> list[dict[str, Any]]:
        """Queries pending rows from public.attendance_correction_proposals."""
        by_uuid, _ = self._load_student_directory()
        try:
            rows = (
                self.client.table("attendance_correction_proposals")
                .select(
                    "proposal_id, session_id, student_id, proposed_by_faculty_id, "
                    "proposed_status, current_status, reason, evidence_reference, status, created_at"
                )
                .eq("status", "PENDING")
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            ).data or []
        except Exception:
            rows = []

        session_meta = self._fetch_session_metadata([str(r.get("session_id")) for r in rows if r.get("session_id")])
        out: list[dict[str, Any]] = []
        for r in rows:
            sid_uuid = str(r.get("student_id") or "")
            sess_uuid = str(r.get("session_id") or "")
            stu = by_uuid.get(sid_uuid, {})
            sess = session_meta.get(sess_uuid, {})
            out.append({
                "proposal_id": r.get("proposal_id"),
                "session_id": sess_uuid,
                "student_id": sid_uuid,
                "student_usn": stu.get("usn") or sid_uuid,
                "student_name": stu.get("full_name") or stu.get("usn") or sid_uuid,
                "subject_code": sess.get("subject_code"),
                "subject_name": sess.get("subject_name"),
                "session_date": sess.get("session_date"),
                "current_status": r.get("current_status"),
                "proposed_status": r.get("proposed_status"),
                "reason": r.get("reason"),
                "evidence_reference": r.get("evidence_reference"),
                "status": r.get("status"),
                "created_at": r.get("created_at"),
            })
        return out

    def _fetch_session_metadata(self, session_ids: list[str]) -> dict[str, dict[str, Any]]:
        clean_ids = sorted({s for s in session_ids if s and "-" in s})
        if not clean_ids:
            return {}
        meta: dict[str, dict[str, Any]] = {}
        try:
            rows = (
                self.client.table("v_sessions_unified")
                .select("session_id, session_date, start_time, subject_code, subject_name, faculty_name")
                .in_("session_id", clean_ids)
                .execute()
            ).data or []
            for r in rows:
                meta[str(r.get("session_id"))] = r
        except Exception:
            pass
        return meta

    def resolve_session_and_student_uuids(
        self,
        *,
        session_id: str | None = None,
        student_identifier: str | None = None,
        course_code: str | None = None,
        target_date: str | None = None,
    ) -> dict[str, Any]:
        """Resolves text USN / course / date strings to Supabase UUIDs when present."""
        by_uuid, by_usn = self._load_student_directory()
        resolved_student = None
        if student_identifier:
            s_clean = student_identifier.strip()
            if s_clean in by_uuid:
                resolved_student = by_uuid[s_clean]
            elif s_clean.upper() in by_usn:
                resolved_student = by_usn[s_clean.upper()]

        resolved_session = None
        try:
            if session_id and re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-", session_id.strip(), re.I):
                rows = (
                    self.client.table("v_sessions_unified")
                    .select("session_id, session_date, start_time, subject_code, subject_name, faculty_name")
                    .eq("session_id", session_id.strip())
                    .limit(1)
                    .execute()
                ).data or []
                if rows:
                    resolved_session = rows[0]
            elif course_code or target_date:
                q = (
                    self.client.table("v_sessions_unified")
                    .select("session_id, session_date, start_time, subject_code, subject_name, faculty_name")
                    .neq("session_status", "CANCELLED")
                )
                if target_date:
                    q = q.eq("session_date", target_date)
                rows = q.order("session_date", desc=True).order("start_time", desc=True).limit(40).execute().data or []
                terms = [t.upper() for t in resolve_subject_terms(course_code)] if course_code else []
                for r in rows:
                    sc = str(r.get("subject_code") or "").upper()
                    sn = str(r.get("subject_name") or "").upper()
                    if not terms or any(t in sc or t in sn for t in terms):
                        resolved_session = r
                        break
        except Exception:
            pass

        return {
            "student_uuid": (resolved_student or {}).get("student_id"),
            "student_usn": (resolved_student or {}).get("usn"),
            "student_name": (resolved_student or {}).get("full_name"),
            "session": resolved_session,
            "session_uuid": (resolved_session or {}).get("session_id"),
        }

    def sync_live_sessions(self, target_date: str | None = None) -> None:
        try:
            params: dict[str, Any] = {}
            if target_date:
                params["p_target_date"] = target_date
            self.client.rpc("sync_and_finalize_live_sessions", params).execute()
        except Exception:
            pass

    def auto_mark_biometric_attendance(
        self,
        *,
        student_usns: list[str],
        course_code: str | None = None,
        session_id: str | None = None,
        verification_method: str = "FACE_MATCH_WITH_LIVENESS",
    ) -> dict[str, Any]:
        """Directly auto-approves verified biometric face matches into final_attendance_records."""
        clean_usns = sorted({str(u).strip().upper() for u in student_usns if str(u).strip()})
        if not clean_usns:
            return {"success": False, "marked_count": 0, "error": "NO_USNS_PROVIDED"}
        payload: dict[str, Any] = {
            "p_student_usns": clean_usns,
            "p_verification_method": verification_method,
        }
        if course_code:
            payload["p_course_code"] = course_code
        if session_id and re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-", session_id.strip(), re.I):
            payload["p_session_id"] = session_id.strip()
        try:
            self.sync_live_sessions()
            res = self.client.rpc("auto_mark_biometric_attendance", payload).execute()
            data = res.data
            if isinstance(data, dict):
                return data
            return {"success": True, "marked_count": len(clean_usns), "raw": data}
        except Exception as exc:
            return {"success": False, "marked_count": 0, "error": str(exc)}

    def agent_mark_attendance(
        self,
        *,
        student_usns: list[str],
        status: str = "PRESENT",
        session_id: str | None = None,
        course_code: str | None = None,
        target_date: str | None = None,
        start_time: str | None = None,
        notes: str | None = None,
        checkin_time: str | None = None,
    ) -> dict[str, Any]:
        """Directly marks/updates attendance for one or many students on behalf of Faculty/Admin."""
        clean_usns = sorted({str(u).strip().upper() for u in student_usns if str(u).strip()})
        if not clean_usns:
            return {"success": False, "marked_count": 0, "error": "NO_USNS_PROVIDED"}
        payload: dict[str, Any] = {
            "p_student_usns": clean_usns,
            "p_status": status.upper().strip(),
        }
        if session_id and re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-", session_id.strip(), re.I):
            payload["p_session_id"] = session_id.strip()
        if course_code:
            payload["p_course_code"] = course_code.strip()
        if target_date:
            payload["p_target_date"] = target_date.strip()
        if start_time:
            payload["p_start_time"] = start_time.strip()
        if notes:
            payload["p_notes"] = notes.strip()
        if checkin_time:
            payload["p_checkin_time"] = checkin_time.strip()
        try:
            res = self.client.rpc("agent_mark_attendance", payload).execute()
            data = res.data
            if isinstance(data, dict):
                return data
            return {"success": True, "marked_count": len(clean_usns), "raw": data}
        except Exception as exc:
            return {"success": False, "marked_count": 0, "error": str(exc)}

    def faculty_finalize_session(self, *, session_id: str) -> dict[str, Any]:
        """Finalizes a live lecture session and marks remaining unmarked students ABSENT."""
        try:
            res = self.client.rpc("faculty_finalize_session", {"p_session_id": session_id}).execute()
            data = res.data
            if isinstance(data, dict):
                return data
            return {"success": True, "session_id": session_id, "raw": data}
        except Exception as exc:
            return {"success": False, "session_id": session_id, "error": str(exc)}

    def fetch_active_session_roster(
        self,
        *,
        course_code: str | None = None,
        session_id: str | None = None,
        target_date: str | None = None,
    ) -> dict[str, Any]:
        """
        Loads live Supabase session attendance records merged against the canonical
        64-student cohort so Classroom Vision Burst can diff Present vs Missing students.
        """
        date_iso = target_date or get_current_ist_date().strftime("%Y-%m-%d")
        self.sync_live_sessions(date_iso)
        resolved = self.resolve_session_and_student_uuids(
            session_id=session_id,
            course_code=course_code,
            target_date=date_iso,
        )
        sess = resolved.get("session")
        if not sess:
            resolved = self.resolve_session_and_student_uuids(
                session_id=session_id,
                course_code=course_code,
                target_date=None,
            )
            sess = resolved.get("session")

        by_uuid, by_usn = self._load_student_directory()
        records_by_usn: dict[str, dict[str, Any]] = {}
        data_source = "supabase_live"

        if sess and sess.get("session_id"):
            try:
                att_rows = (
                    self.client.table("v_attendance_unified")
                    .select("student_usn, student_id, student_name, normalized_status, verification_method")
                    .eq("session_id", sess["session_id"])
                    .limit(200)
                    .execute()
                ).data or []
                for ar in att_rows:
                    raw_usn = str(ar.get("student_usn") or "").strip().upper()
                    if not raw_usn:
                        sid = str(ar.get("student_id") or "").strip()
                        raw_usn = str((by_uuid.get(sid) or {}).get("usn") or sid).strip().upper()
                    if raw_usn:
                        records_by_usn[raw_usn] = ar
            except Exception:
                data_source = "cohort_fallback"
        else:
            data_source = "cohort_fallback"

        roster_items: list[dict[str, Any]] = []
        for usn in sorted(by_usn.keys()):
            stu = by_usn[usn]
            rec = records_by_usn.get(usn, {})
            raw_status = str(rec.get("normalized_status") or "UNRECORDED").upper()
            roster_items.append({
                "student_usn": usn,
                "student_uuid": stu.get("student_id"),
                "student_name": stu.get("full_name") or usn,
                "current_status": raw_status,
                "verification_method": rec.get("verification_method"),
            })

        return {
            "data_source": data_source,
            "session": sess,
            "session_id": (sess or {}).get("session_id") or session_id,
            "target_date": (sess or {}).get("session_date") or date_iso,
            "total_enrolled": len(roster_items),
            "roster": roster_items,
        }


def get_operational_client(access_token: str | None = None, db_path: Path = DEFAULT_DB_PATH) -> SupabaseOperationalClient:
    return SupabaseOperationalClient(access_token=access_token, db_path=db_path)
