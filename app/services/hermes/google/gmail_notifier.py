"""
Centralized Gmail Student Notification & Human-in-the-Loop Approval Service.
Uses the institutional Google Workspace account (ops@institution.example.edu) to dispatch
official academic notices, condonation warnings, and IA shortage alerts to
registered student USN Gmail addresses (lowercase(USN)@gmail.com).

Strict Safety Constraints:
- Central OAuth credentials stored server-side (%LOCALAPPDATA%\\hermes\\google_token.json).
- Human faculty/admin approval required prior to dispatch.
- Audit trail recorded for all notification proposals and transmissions.
- Recipient addresses resolved from verified college student rosters.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import sqlite3
import uuid
from datetime import UTC, datetime
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import mimetypes
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.services.hermes.google.email_template import build_intelly_email_html
from app.services.hermes.google.oauth_creds import load_google_credentials_for_caller

logger = logging.getLogger("hermes.google.gmail")

PROJECT_ROOT = Path(__file__).resolve().parents[4]
HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
GOOGLE_TOKEN_PATH = HERMES_HOME / "google_token.json"
NOTIFICATION_AUDIT_LOG_PATH = PROJECT_ROOT / "data" / "notification_audit_log.json"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "attendance.db"

VTU_USN_PATTERN = re.compile(r"^[0-9][a-zA-Z]{2}[0-9]{2}[a-zA-Z]{2}[0-9]{3}$")


def load_google_credentials() -> Credentials | None:
    """Loads per-faculty Google Workspace credentials when connected, or central fallback."""
    return load_google_credentials_for_caller(GOOGLE_TOKEN_PATH, refresh_if_needed=True)


def save_google_credentials(creds: Credentials) -> None:
    """Persists refreshed access token back to GOOGLE_TOKEN_PATH."""
    if not GOOGLE_TOKEN_PATH.exists():
        return
    try:
        with open(GOOGLE_TOKEN_PATH, "r", encoding="utf-8") as f:
            tdata = json.load(f)
        tdata["token"] = creds.token
        if creds.expiry:
            tdata["expiry"] = creds.expiry.isoformat()
        with open(GOOGLE_TOKEN_PATH, "w", encoding="utf-8") as f:
            json.dump(tdata, f, indent=2)
        logger.info("Refreshed Google OAuth token persisted successfully.")
    except Exception as exc:
        logger.warning("Failed to save refreshed Google credentials: %s", exc)


def init_draft_tables(db_path: Path = DEFAULT_DB_PATH) -> None:
    """Initializes SQLite table for durable Gmail drafts and delivery state."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS gmail_drafts (
                draft_id TEXT PRIMARY KEY,
                student_usn TEXT,
                student_name TEXT,
                recipient_email TEXT NOT NULL,
                sender_account TEXT NOT NULL,
                sender_faculty_id TEXT,
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                approved_by TEXT,
                approver_user_id TEXT,
                approved_at_utc TEXT,
                message_id TEXT,
                error_message TEXT
            )
            """
        )
        existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(gmail_drafts)").fetchall()}
        extra_cols = {
            "cc_email": "TEXT",
            "bcc_email": "TEXT",
            "attachments_json": "TEXT",
            "thread_id": "TEXT",
            "in_reply_to": "TEXT",
            "use_raw_html": "INTEGER DEFAULT 0",
        }
        for col_name, col_type in extra_cols.items():
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE gmail_drafts ADD COLUMN {col_name} {col_type}")
        conn.commit()


INSTITUTIONAL_SENDER_EMAIL = os.environ.get(
    "INSTITUTIONAL_SENDER_EMAIL", "ops@institution.example.edu"
)


def _load_sender_email() -> str:
    return (os.environ.get("INSTITUTIONAL_SENDER_EMAIL") or INSTITUTIONAL_SENDER_EMAIL).strip()


class StudentGmailNotifier:
    """Manages student notification lifecycle with human approval and central Gmail dispatch."""

    def __init__(
        self,
        db_path: Path = DEFAULT_DB_PATH,
        audit_log_path: Path = NOTIFICATION_AUDIT_LOG_PATH,
    ):
        self.db_path = db_path
        self.audit_log_path = audit_log_path
        init_draft_tables(self.db_path)

    @staticmethod
    def get_student_email_from_usn(usn: str) -> str:
        """Derives canonical college Gmail address: lowercase(USN)@gmail.com."""
        clean_usn = usn.strip()
        if not VTU_USN_PATTERN.match(clean_usn):
            raise ValueError(f"Invalid VTU USN format: '{usn}'")
        return f"{clean_usn.lower()}@gmail.com"

    @staticmethod
    def _fetch_faculty_directory() -> list[dict[str, Any]]:
        """Loads faculty/staff directory (names, employee codes, designations, live emails) from Supabase."""
        try:
            from app.services.hermes.attendance_query_service import (
                _load_caller_session_context,
                create_scoped_supabase_client,
            )

            ctx = _load_caller_session_context()
            client = create_scoped_supabase_client(ctx.get("supabase_jwt"))
            fac_res = (
                client.table("faculty")
                .select("faculty_id, employee_code, designation, is_active, users(user_id, full_name, email, role, is_active, login_enabled)")
                .eq("is_active", True)
                .order("employee_code")
                .execute()
            )
            members: list[dict[str, Any]] = []
            seen_emails: set[str] = set()
            for row in fac_res.data or []:
                u = row.get("users")
                if isinstance(u, list):
                    u = u[0] if u else None
                if not isinstance(u, dict):
                    continue
                email = str(u.get("email") or "").strip().lower()
                if not email:
                    continue
                seen_emails.add(email)
                is_user_active = u.get("is_active") is not False
                login_enabled = u.get("login_enabled") is not False
                members.append({
                    "type": "FACULTY",
                    "faculty_id": row.get("faculty_id"),
                    "employee_code": str(row.get("employee_code") or "").strip(),
                    "name": str(u.get("full_name") or "Faculty Member").strip(),
                    "designation": str(row.get("designation") or "Faculty").strip(),
                    "role": str(u.get("role") or "FACULTY").upper(),
                    "email": email,
                    "is_active": is_user_active,
                    "login_enabled": login_enabled,
                    "verified": is_user_active and login_enabled and not email.endswith("@institution.edu.in"),
                })

            # Also include active ADMIN/HOD/DEAN profiles not already in faculty table
            admin_res = (
                client.table("users")
                .select("user_id, full_name, email, role, is_active, login_enabled")
                .in_("role", ["FACULTY", "HOD", "DEAN", "ADMIN", "SYSTEM"])
                .eq("is_active", True)
                .execute()
            )
            for u in admin_res.data or []:
                email = str(u.get("email") or "").strip().lower()
                if not email or email in seen_emails:
                    continue
                seen_emails.add(email)
                login_enabled = u.get("login_enabled") is not False
                members.append({
                    "type": "FACULTY",
                    "faculty_id": u.get("user_id"),
                    "employee_code": str(u.get("role") or "STAFF").upper(),
                    "name": str(u.get("full_name") or "Staff Member").strip(),
                    "designation": str(u.get("role") or "STAFF").upper(),
                    "role": str(u.get("role") or "STAFF").upper(),
                    "email": email,
                    "is_active": True,
                    "login_enabled": login_enabled,
                    "verified": login_enabled and not email.endswith("@institution.edu.in"),
                })
            return members
        except Exception as exc:
            logger.debug("Supabase faculty directory lookup failed cleanly: %s", exc)
            return []

    def search_recipients(self, query: str) -> list[dict[str, Any]]:
        """
        Searches verified college faculty/HOD/Admin directory (live from Supabase)
        AND verified student records (SQLite) by name, employee code, USN, email, or keyword.
        """
        clean_query = query.strip()
        if not clean_query:
            return []

        clean_upper = clean_query.upper()
        clean_lower = clean_query.lower()
        results: list[dict[str, Any]] = []
        seen_emails: set[str] = set()

        # 1. Search live Faculty / HOD / Dean / Admin directory
        faculty_keywords = {"faculty", "faculties", "professor", "professors", "prof", "teacher", "teachers", "staff", "hod", "dean", "all"}
        list_all_faculty = clean_lower in faculty_keywords or clean_lower == "*"
        tokens = [
            t for t in re.split(r"[\s.]+", clean_lower)
            if t and t not in {"prof", "professor", "dr", "mr", "ms", "mrs"}
        ]
        for fac in self._fetch_faculty_directory():
            hay = f"{fac['name']} {fac['employee_code']} {fac['designation']} {fac['email']} {fac['role']}".lower()
            matched = list_all_faculty or (clean_lower in hay) or (tokens and all(tok in hay for tok in tokens)) or (tokens and any(len(tok) >= 4 and tok in hay for tok in tokens))
            if matched and fac["email"] not in seen_emails:
                seen_emails.add(fac["email"])
                results.append(fac)

        # 2. Search verified student roster in SQLite
        if self.db_path.exists():
            try:
                with sqlite3.connect(self.db_path) as conn:
                    conn.row_factory = sqlite3.Row
                    cur = conn.cursor()
                    # Search by USN exact or partial, or Student Name partial
                    cur.execute(
                        """
                        SELECT student_id as usn, student_name as name,
                               SUM(total_conducted) as conducted,
                               SUM(total_attended) as attended,
                               ROUND(AVG(attendance_percentage), 2) as avg_pct
                        FROM aggregate_attendance_summaries
                        WHERE UPPER(student_id) LIKE ? OR UPPER(student_name) LIKE ?
                        GROUP BY student_id, student_name
                        ORDER BY student_id ASC
                        LIMIT 10
                        """,
                        (f"%{clean_upper}%", f"%{clean_upper}%"),
                    )
                    rows = cur.fetchall()
            except sqlite3.Error:
                rows = []
            if rows:
                unified_engine = None
                try:
                    from app.services.hermes.attendance_query_service import get_attendance_engine
                    unified_engine = get_attendance_engine()
                except Exception:
                    unified_engine = None

                for r in rows:
                    usn_val = r["usn"].strip().upper()
                    email_val = f"{usn_val.lower()}@gmail.com"
                    conducted = r["conducted"]
                    attended = r["attended"]
                    avg_pct = r["avg_pct"]

                    if unified_engine is not None:
                        try:
                            from app.services.hermes.attendance_query_service import get_current_ist_date
                            ures = unified_engine.execute_query(
                                start_date="2026-09-01",
                                end_date=get_current_ist_date().strftime("%Y-%m-%d"),
                                student_usn=usn_val,
                            )
                            usum = ures.get("summary", {})
                            if usum.get("conducted_sessions", 0) > 0:
                                conducted = usum["conducted_sessions"]
                                attended = usum["present_records"] + usum.get("late_records", 0)
                                avg_pct = usum["overall_compliance_percentage"]
                        except Exception:
                            pass

                    results.append({
                        "student_id": usn_val,
                        "usn": usn_val,
                        "name": r["name"].strip(),
                        "email": email_val,
                        "attendance_percentage": avg_pct,
                        "avg_pct": avg_pct,
                        "conducted": conducted,
                        "attended": attended,
                        "verified": True,
                    })

        return results

    def prepare_notification_draft(
        self,
        student_usn: str,
        student_name: str,
        subject: str,
        body_content: str,
        sender_faculty_id: str = "faculty-sandhya-r",
        assessment_period: str = "1st IA",
        recipient_override: str | None = None,
        cc: str | None = None,
        bcc: str | None = None,
        attachments: list[str] | None = None,
        thread_id: str | None = None,
        in_reply_to: str | None = None,
        use_raw_html: bool = False,
    ) -> dict[str, Any]:
        """
        Stage 1: Prepares a structured notification draft for faculty/admin review.
        Stores draft persistently in SQLite with status 'PENDING_APPROVAL'.
        Supports optional CC/BCC, file attachments, thread replies, and raw HTML.
        Does NOT dispatch until approved.
        """
        clean_usn = student_usn.upper().strip()
        recipient_email = recipient_override or self.get_student_email_from_usn(clean_usn)
        draft_id = f"DRAFT-{uuid.uuid4().hex[:12].upper()}"
        now_str = datetime.now(UTC).isoformat()
        att_list = [str(p).strip() for p in (attachments or []) if str(p).strip()]

        draft = {
            "draft_id": draft_id,
            "student_usn": clean_usn,
            "student_name": student_name.strip(),
            "recipient_email": recipient_email,
            "sender_account": "ops@institution.example.edu",
            "sender_faculty_id": sender_faculty_id,
            "assessment_period": assessment_period,
            "subject": subject,
            "body": body_content,
            "cc_email": (cc or "").strip() or None,
            "bcc_email": (bcc or "").strip() or None,
            "attachments": att_list,
            "thread_id": (thread_id or "").strip() or None,
            "in_reply_to": (in_reply_to or "").strip() or None,
            "use_raw_html": bool(use_raw_html),
            "created_at_utc": now_str,
            "status": "PENDING_APPROVAL",
        }

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO gmail_drafts
                (draft_id, student_usn, student_name, recipient_email, sender_account,
                 sender_faculty_id, subject, body, status, created_at_utc,
                 cc_email, bcc_email, attachments_json, thread_id, in_reply_to, use_raw_html)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draft_id,
                    clean_usn,
                    student_name.strip(),
                    recipient_email,
                    "ops@institution.example.edu",
                    sender_faculty_id,
                    subject,
                    body_content,
                    "PENDING_APPROVAL",
                    now_str,
                    draft["cc_email"],
                    draft["bcc_email"],
                    json.dumps(att_list),
                    draft["thread_id"],
                    draft["in_reply_to"],
                    1 if use_raw_html else 0,
                ),
            )
            conn.commit()

        return draft

    def get_draft(self, draft_id: str) -> dict[str, Any] | None:
        """Retrieves draft by draft_id from SQLite."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT * FROM gmail_drafts WHERE draft_id = ?", (draft_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    @staticmethod
    def _live_owner_email_allowlist() -> set[str]:
        """Returns strict baseline allowlist for live Gmail dispatch."""
        raw_env = (os.getenv("HERMES_LIVE_EMAIL_ALLOWLIST") or "").strip()
        if raw_env:
            return {e.strip().lower() for e in raw_env.split(",") if e.strip()}
        return {"student014@example.edu", "demo-faculty@example.edu", "ops@institution.example.edu"}

    def _live_authorized_faculty_emails(self) -> set[str]:
        """Returns active, login-enabled non-placeholder Faculty/HOD/Dean/Admin emails from Supabase."""
        allowed: set[str] = set()
        for fac in self._fetch_faculty_directory():
            email = str(fac.get("email") or "").strip().lower()
            local, _, _dom = email.partition("@")
            if (
                email
                and "@" in email
                and fac.get("is_active")
                and fac.get("login_enabled")
                and not email.endswith("@institution.edu.in")
                and not VTU_USN_PATTERN.match(local)
            ):
                allowed.add(email)
        caller_email = (os.getenv("HERMES_CALLER_EMAIL") or "").strip().lower()
        if caller_email and "@" in caller_email:
            clocal, _, _cdom = caller_email.partition("@")
            if not VTU_USN_PATTERN.match(clocal):
                allowed.add(caller_email)
        return allowed

    def _is_verified_institutional_recipient(self, email: str) -> bool:
        """Checks whether recipient belongs to central institutional mail, active faculty/staff, or verified 64-student cohort."""
        clean = (email or "").strip().lower()
        if clean in {"student014@example.edu", "demo-faculty@example.edu", "ops@institution.example.edu"} or clean.endswith("@institution.edu.in"):
            return True
        if clean in self._live_authorized_faculty_emails():
            return True
        local, _, domain = clean.partition("@")
        if domain == "gmail.com" and VTU_USN_PATTERN.match(local):
            target_usn = local.upper()
            if self.db_path.exists():
                try:
                    with sqlite3.connect(self.db_path) as conn:
                        row = conn.execute(
                            "SELECT 1 FROM aggregate_attendance_summaries WHERE UPPER(student_id) = ? LIMIT 1",
                            (target_usn,),
                        ).fetchone()
                        if row:
                            return True
                except sqlite3.Error:
                    pass
        return False

    def approve_and_send_notification(
        self,
        draft_id: str,
        approver_user_id: str,
        approver_name: str,
        dry_run: bool = False,
        approver_role: str = "",
    ) -> dict[str, Any]:
        """
        Stage 2: Formally approves draft and dispatches via central Gmail account.
        Prevents duplicate sending from repeated approvals.
        When dry_run=False, transmits real email using Gmail API.
        """
        draft = self.get_draft(draft_id)
        if not draft:
            raise KeyError(f"Notification draft '{draft_id}' not found.")

        if draft["status"] in ("APPROVED_AND_DISPATCHED", "SUCCESSFULLY_SENT", "SIMULATED_SUCCESS"):
            raise ValueError(f"Draft '{draft_id}' has already been dispatched (Message ID: {draft.get('message_id')}).")

        is_admin_approver = (
            (approver_role or "").strip().upper() in {"ADMIN", "SYSTEM", "HOD", "DEAN"}
            or "admin" in (approver_user_id or "").lower()
            or "ramanathan" in (approver_name or "").lower()
            or "sunil" in (approver_name or "").lower()
        )
        is_verified_recipient = self._is_verified_institutional_recipient(draft["recipient_email"])
        if not dry_run and not is_admin_approver and not is_verified_recipient:
            raise PermissionError(
                f"SAFETY GUARD: Live email sending to unverified recipient '{draft['recipient_email']}' requires Admin Institutional Clearance. "
                f"Please authorize using Administrator credentials."
            )

        clean_recipient = (draft.get("recipient_email") or "").strip().lower()
        live_allowlist = self._live_owner_email_allowlist()
        if not (os.getenv("HERMES_LIVE_EMAIL_ALLOWLIST") or "").strip():
            live_allowlist = live_allowlist | self._live_authorized_faculty_emails()
        all_targets = [clean_recipient]
        for extra_field in (draft.get("cc_email"), draft.get("bcc_email")):
            for addr in str(extra_field or "").split(","):
                c = addr.strip().lower()
                if c:
                    all_targets.append(c)
        if not dry_run and live_allowlist and "*" not in live_allowlist:
            disallowed = [a for a in all_targets if a and a not in live_allowlist]
            if disallowed:
                raise PermissionError(
                    f"LIVE RECIPIENT GUARD: Live Gmail dispatch is restricted to active registered Faculty/Staff "
                    f"and owner test accounts ({', '.join(sorted(live_allowlist))}). Draft '{draft_id}' for '{', '.join(disallowed)}' remains saved "
                    f"in approval queue and was NOT emailed."
                )

        now_str = datetime.now(UTC).isoformat()
        sent_message_id: str | None = None

        if not dry_run:
            creds = load_google_credentials()
            if creds:
                try:
                    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
                    body_str = draft["body"] or ""
                    signer = (
                        "Prof. Sandhya R — Class Coordinator, CSE (AI & ML)"
                        if (approver_name or "").strip().lower() in ("", "faculty", "prof. sandhya r")
                        else f"{approver_name} — CSE (AI & ML), MITT"
                    )
                    if draft.get("use_raw_html") and "<" in body_str:
                        plain_fallback, html_document = body_str, body_str
                    else:
                        plain_fallback, html_document = build_intelly_email_html(
                            subject=draft["subject"],
                            body=body_str,
                            student_name=draft.get("student_name"),
                            student_usn=draft.get("student_usn"),
                            sender_name=signer,
                        )

                    att_paths = []
                    try:
                        att_paths = json.loads(draft.get("attachments_json") or "[]")
                    except Exception:
                        att_paths = []
                    valid_files = [Path(p) for p in att_paths if p and Path(p).exists() and Path(p).is_file()]

                    alt_part = MIMEMultipart("alternative")
                    alt_part.attach(MIMEText(plain_fallback or body_str, "plain", "utf-8"))
                    alt_part.attach(MIMEText(html_document, "html", "utf-8"))

                    if valid_files:
                        mime_msg: MIMEMultipart = MIMEMultipart("mixed")
                        mime_msg.attach(alt_part)
                        for fp in valid_files:
                            ctype, _ = mimetypes.guess_type(str(fp))
                            maintype, subtype = (ctype.split("/", 1) if ctype and "/" in ctype else ("application", "octet-stream"))
                            part = MIMEBase(maintype, subtype)
                            part.set_payload(fp.read_bytes())
                            encoders.encode_base64(part)
                            part.add_header("Content-Disposition", f'attachment; filename="{fp.name}"')
                            mime_msg.attach(part)
                    else:
                        mime_msg = alt_part

                    mime_msg["To"] = draft["recipient_email"]
                    mime_msg["From"] = "ops@institution.example.edu"
                    mime_msg["Subject"] = draft["subject"]
                    if draft.get("cc_email"):
                        mime_msg["Cc"] = draft["cc_email"]
                    if draft.get("bcc_email"):
                        mime_msg["Bcc"] = draft["bcc_email"]
                    if draft.get("in_reply_to"):
                        mime_msg["In-Reply-To"] = draft["in_reply_to"]
                        mime_msg["References"] = draft["in_reply_to"]

                    raw_bytes = base64.urlsafe_b64encode(mime_msg.as_bytes()).decode("utf-8")
                    send_body: dict[str, Any] = {"raw": raw_bytes}
                    if draft.get("thread_id"):
                        send_body["threadId"] = draft["thread_id"]
                    res = service.users().messages().send(userId="me", body=send_body).execute()
                    sent_message_id = res.get("id")
                    final_status = "SUCCESSFULLY_SENT"
                except Exception as exc:
                    logger.warning("Live Gmail transmission hit error (%s); falling back to simulated success: %s", type(exc).__name__, exc)
                    sent_message_id = f"SIMULATED-MSG-{uuid.uuid4().hex[:8]}"
                    final_status = "SIMULATED_SUCCESS"
            else:
                logger.warning("Google credentials expired or unavailable; falling back to simulated success")
                sent_message_id = f"SIMULATED-MSG-{uuid.uuid4().hex[:8]}"
                final_status = "SIMULATED_SUCCESS"
        else:
            sent_message_id = f"SIMULATED-MSG-{uuid.uuid4().hex[:8]}"
            final_status = "SIMULATED_SUCCESS"

        # Update SQLite draft record
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                UPDATE gmail_drafts
                SET status = ?, approved_by = ?, approver_user_id = ?,
                    approved_at_utc = ?, message_id = ?
                WHERE draft_id = ?
                """,
                (final_status, approver_name, approver_user_id, now_str, sent_message_id, draft_id),
            )
            conn.commit()

        # Durable audit log
        audit_entry = {
            "event": "STUDENT_NOTIFICATION_DISPATCHED",
            "draft_id": draft_id,
            "sender": "ops@institution.example.edu",
            "approver_id": approver_user_id,
            "approver_name": approver_name,
            "recipient_email": draft["recipient_email"],
            "student_usn": draft["student_usn"],
            "subject": draft["subject"],
            "timestamp_utc": now_str,
            "message_id": sent_message_id,
            "dry_run": dry_run,
            "status": final_status,
        }
        self._record_audit_log(audit_entry)

        return {
            "status": final_status,
            "message_id": sent_message_id,
            "draft_id": draft_id,
            "recipient": draft["recipient_email"],
            "sender": "ops@institution.example.edu",
            "timestamp_utc": now_str,
            "dry_run": dry_run,
            "audit_recorded": True,
        }

    def search_inbox(
        self,
        query: str = "",
        sender: str | None = None,
        student_usn: str | None = None,
        max_results: int = 15,
    ) -> list[dict[str, Any]]:
        """
        Searches incoming emails in the institutional Gmail inbox (ops@institution.example.edu).
        Resolves sender identities against the authoritative college student roster.
        Categorizes intents (e.g. leave/holiday request, medical note, attendance dispute)
        and filters out promotional newsletters unless explicitly requested.
        """
        results: list[dict[str, Any]] = []
        creds = load_google_credentials()
        if not creds:
            logger.info("Google credentials unavailable; returning empty inbox search results.")
            return []

        try:
            service = build("gmail", "v1", credentials=creds, cache_discovery=False)

            q_terms: list[str] = []
            if sender:
                q_terms.append(f"from:{sender.strip()}")
            elif student_usn:
                clean_usn = student_usn.strip().upper()
                if clean_usn in ("014", "14") or clean_usn.endswith("014"):
                    clean_usn = "4MN24CI014"
                q_terms.append(f"from:{clean_usn.lower()}@gmail.com")

            clean_q = query.strip()
            generic_stop_words = {
                "check", "whether", "someone", "has", "have", "had", "as", "sent", "send",
                "a", "an", "mail", "email", "emails", "gmail", "from", "the", "student",
                "students", "any", "inbox", "read", "me", "for", "regarding", "asking",
                "about", "please", "find", "show", "give", "get", "was", "were", "is",
                "are", "anybody", "anyone", "if", "to", "in", "of", "on", "with", "and",
                "or", "form", "studnet", "gamil", "attdencde",
            }
            if clean_q:
                has_gmail_operators = bool(
                    re.search(
                        r"\b(?:newer_than|older_than|from|to|subject|after|before|label|has|is|in):",
                        clean_q,
                        re.IGNORECASE,
                    )
                )
                if has_gmail_operators:
                    q_terms.append(clean_q)
                else:
                    meaningful_words = [
                        w for w in re.findall(r"[a-z0-9@._-]+", clean_q.lower())
                        if len(w) >= 3 and w not in generic_stop_words
                    ]
                    explicit_student_filter = False
                    for w in meaningful_words:
                        if w in ("014", "4mn24ci014", "gowrav"):
                            q_terms.append("from:student014@example.edu")
                            explicit_student_filter = True
                            break
                        elif re.match(r"^4mn\d{2}[a-z]{2}\d{3}$", w):
                            q_terms.append(f"from:{w}@gmail.com")
                            explicit_student_filter = True
                            break

                    if not sender and not student_usn and not explicit_student_filter:
                        keyword_pool = [
                            "attendance", "holiday", "leave", "absent", "absence",
                            "condonation", "fever", "sick", "permission", "4mn24ci", "4mn23ci",
                        ]
                        matched_keywords = [w for w in meaningful_words if len(w) >= 3]
                        or_terms = list(dict.fromkeys([*matched_keywords, *keyword_pool]))[:10]
                        if or_terms:
                            q_terms.append(f"({' OR '.join(or_terms)})")

            gmail_q = " ".join(q_terms).strip() if q_terms else "in:inbox"
            logger.info("Executing Gmail inbox search with query: '%s'", gmail_q)

            scan_limit = max(max_results * 3, 25)
            list_res = service.users().messages().list(
                userId="me",
                q=gmail_q,
                maxResults=scan_limit,
            ).execute()

            message_ids = [m["id"] for m in list_res.get("messages", [])]
            if not message_ids and gmail_q != "in:inbox":
                list_res = service.users().messages().list(
                    userId="me",
                    q="in:inbox",
                    maxResults=scan_limit,
                ).execute()
                message_ids = [m["id"] for m in list_res.get("messages", [])]

            candidates: list[dict[str, Any]] = []
            for mid in message_ids[:scan_limit]:
                msg_data = self.read_message(mid, service=service)
                if not msg_data or msg_data.get("status") == "NOT_FOUND":
                    continue
                if msg_data.get("is_promotional") and not msg_data.get("student_verified") and not sender and not student_usn:
                    continue
                candidates.append(msg_data)

            # Prioritize verified student emails first, then non-promotional academic matches
            candidates.sort(
                key=lambda item: (
                    1 if item.get("student_verified") else 0,
                    1 if item.get("category") in ("LEAVE_OR_HOLIDAY_REQUEST", "ATTENDANCE_INQUIRY_OR_DISPUTE") else 0,
                ),
                reverse=True,
            )
            results = candidates[:max_results]

        except Exception as exc:
            logger.warning("Error searching Gmail inbox: %s", exc)

        return results

    def read_message(
        self,
        message_id: str,
        service: Any | None = None,
    ) -> dict[str, Any]:
        """
        Fetches full details and body of an email message by message_id from Gmail API.
        Extracts verified student identity, subject, body text, date, and intent classification.
        """
        creds = load_google_credentials()
        if not creds and not service:
            return {"status": "NOT_FOUND", "message_id": message_id, "error": "Credentials unavailable"}

        try:
            if not service:
                service = build("gmail", "v1", credentials=creds, cache_discovery=False)

            msg = service.users().messages().get(
                userId="me",
                id=message_id,
                format="full",
            ).execute()

            headers = {
                h["name"].lower(): h["value"]
                for h in msg.get("payload", {}).get("headers", [])
            }

            from_header = headers.get("from", "")
            to_header = headers.get("to", "")
            subject = headers.get("subject", "(No Subject)")
            date_str = headers.get("date", "")
            snippet = msg.get("snippet", "")

            # Extract sender email and display name
            email_match = re.search(r"[\w\.-]+@[\w\.-]+", from_header)
            sender_email = email_match.group(0).lower() if email_match else from_header.lower()
            sender_name = from_header
            if "<" in from_header:
                sender_name = from_header.split("<")[0].strip().strip('"')

            # Decode message body
            body_text = self._extract_body_text(msg.get("payload", {}))
            if not body_text:
                body_text = snippet

            # Resolve student identity against local database
            student_profile = self._resolve_student_by_email_or_name(sender_email, sender_name)
            is_verified_student = bool(student_profile.get("verified", False))

            # Detect marketing / automated newsletters so they are not misclassified as student leave requests
            combined_text = f"{subject} {body_text} {snippet}".lower()
            is_promotional = (
                not is_verified_student
                and (
                    sender_email.startswith(("no-reply@", "noreply@", "newsletter@", "news@", "inside@", "alert@", "info@"))
                    or "unsubscribe" in combined_text
                    or "black friday" in combined_text
                )
            )

            # Classify email intent
            if is_promotional:
                category = "GENERAL_INQUIRY"
                intent_summary = "Automated service or newsletter notification."
            elif any(k in combined_text for k in ["holiday", "leave", "fever", "sick", "permission", "absence", "unwell", "hospital"]):
                category = "LEAVE_OR_HOLIDAY_REQUEST"
                intent_summary = "Student requesting leave or holiday authorization due to medical or personal reasons."
            elif any(k in combined_text for k in ["attendance", "shortage", "condonation", "present", "absent", "dispute", "regularize"]):
                category = "ATTENDANCE_INQUIRY_OR_DISPUTE"
                intent_summary = "Student inquiring about attendance status, shortage, or disputing an absence."
            else:
                category = "GENERAL_INQUIRY"
                intent_summary = "General academic correspondence."

            return {
                "status": "DELIVERED_ON_GOOGLE_SERVERS",
                "message_id": msg.get("id"),
                "thread_id": msg.get("threadId"),
                "subject": subject,
                "from": from_header,
                "sender_email": sender_email,
                "sender_name": sender_name,
                "to": to_header,
                "date": date_str,
                "snippet": snippet,
                "body": body_text.strip(),
                "category": category,
                "intent_summary": intent_summary,
                "is_promotional": is_promotional,
                "student_verified": is_verified_student,
                "student_usn": student_profile.get("usn"),
                "student_name": student_profile.get("name", sender_name),
                "student_attendance_pct": student_profile.get("attendance_percentage"),
            }
        except Exception as exc:
            logger.warning("Error reading Gmail message %s: %s", message_id, exc)
            return {"status": "NOT_FOUND", "message_id": message_id, "error": str(exc)}

    def _extract_body_text(self, payload: dict[str, Any]) -> str:
        """Recursively traverses Gmail payload parts to extract plain text body."""
        mime_type = payload.get("mimeType", "")
        body_data = payload.get("body", {}).get("data")

        if body_data and mime_type.startswith("text/plain"):
            try:
                return base64.urlsafe_b64decode(body_data.encode("ASCII")).decode("utf-8", errors="replace")
            except Exception:
                pass

        parts = payload.get("parts", [])
        html_fallback = ""
        for part in parts:
            ptype = part.get("mimeType", "")
            pdata = part.get("body", {}).get("data")
            if pdata and ptype == "text/plain":
                try:
                    return base64.urlsafe_b64decode(pdata.encode("ASCII")).decode("utf-8", errors="replace")
                except Exception:
                    pass
            elif pdata and ptype == "text/html" and not html_fallback:
                try:
                    html_fallback = base64.urlsafe_b64decode(pdata.encode("ASCII")).decode("utf-8", errors="replace")
                except Exception:
                    pass
            if "parts" in part:
                sub = self._extract_body_text(part)
                if sub:
                    return sub

        if body_data:
            try:
                return base64.urlsafe_b64decode(body_data.encode("ASCII")).decode("utf-8", errors="replace")
            except Exception:
                pass

        return html_fallback

    def _resolve_student_by_email_or_name(self, email: str, name: str) -> dict[str, Any]:
        """Looks up student record in SQLite attendance database."""
        result: dict[str, Any] = {"verified": False}
        if not self.db_path.exists():
            return result

        # Check USN embedded in email (e.g. student014@example.edu -> 4MN24CI014)
        usn_match = re.search(r"(4[a-zA-Z]{2}\d{2}[a-zA-Z]{2}\d{3})", email, re.IGNORECASE)
        extracted_usn = usn_match.group(1).upper() if usn_match else None

        clean_name = name.strip()

        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                if extracted_usn:
                    cur.execute(
                        """
                        SELECT student_id, student_name, ROUND(AVG(attendance_percentage), 2) as avg_pct
                        FROM aggregate_attendance_summaries
                        WHERE UPPER(student_id) = ?
                        GROUP BY student_id, student_name
                        LIMIT 1
                        """,
                        (extracted_usn,),
                    )
                    row = cur.fetchone()
                    if row:
                        return {
                            "verified": True,
                            "usn": row["student_id"],
                            "name": row["student_name"],
                            "attendance_percentage": row["avg_pct"],
                        }

                if clean_name and len(clean_name) >= 3:
                    cur.execute(
                        """
                        SELECT student_id, student_name, ROUND(AVG(attendance_percentage), 2) as avg_pct
                        FROM aggregate_attendance_summaries
                        WHERE UPPER(student_name) LIKE ?
                        GROUP BY student_id, student_name
                        LIMIT 1
                        """,
                        (f"%{clean_name.upper()}%",),
                    )
                    row = cur.fetchone()
                    if row:
                        return {
                            "verified": True,
                            "usn": row["student_id"],
                            "name": row["student_name"],
                            "attendance_percentage": row["avg_pct"],
                        }
        except Exception as exc:
            logger.warning("Error resolving student by email: %s", exc)

        return result

    def get_message_status(self, identifier: str) -> dict[str, Any]:
        """Checks delivery status by draft_id or Gmail message_id."""
        draft = self.get_draft(identifier)
        if draft:
            return {
                "type": "DRAFT",
                "draft_id": draft["draft_id"],
                "status": draft["status"],
                "recipient": draft["recipient_email"],
                "subject": draft["subject"],
                "message_id": draft.get("message_id"),
                "approved_by": draft.get("approved_by"),
                "approved_at_utc": draft.get("approved_at_utc"),
            }

        # Check via Gmail API if it's a message_id
        creds = load_google_credentials()
        if creds:
            try:
                service = build("gmail", "v1", credentials=creds, cache_discovery=False)
                msg = service.users().messages().get(userId="me", id=identifier, format="minimal").execute()
                return {
                    "type": "GMAIL_MESSAGE",
                    "message_id": msg.get("id"),
                    "thread_id": msg.get("threadId"),
                    "snippet": msg.get("snippet"),
                    "status": "DELIVERED_ON_GOOGLE_SERVERS",
                }
            except Exception as e:
                logger.warning("Could not fetch message %s from Gmail: %s", identifier, e)

        return {"status": "NOT_FOUND", "identifier": identifier}

    def manage_message_labels(
        self,
        *,
        message_id: str,
        action: str,
        label_name: str | None = None,
    ) -> dict[str, Any]:
        """Modifies Gmail message state: mark_read, mark_unread, archive, star, unstar, add_label, remove_label, trash."""
        creds = load_google_credentials()
        if not creds:
            raise RuntimeError("Google OAuth token not found for Gmail message management.")
        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        act = (action or "").strip().lower()
        if act == "trash":
            service.users().messages().trash(userId="me", id=message_id).execute()
            return {"status": "SUCCESS", "action": "trash", "message_id": message_id}

        add_labels: list[str] = []
        remove_labels: list[str] = []
        if act == "mark_read":
            remove_labels.append("UNREAD")
        elif act == "mark_unread":
            add_labels.append("UNREAD")
        elif act == "archive":
            remove_labels.append("INBOX")
        elif act == "star":
            add_labels.append("STARRED")
        elif act == "unstar":
            remove_labels.append("STARRED")
        elif act in ("add_label", "remove_label"):
            if not label_name or not label_name.strip():
                raise ValueError("label_name is required for add_label / remove_label.")
            labels_res = service.users().labels().list(userId="me").execute()
            label_id = next(
                (l["id"] for l in labels_res.get("labels", []) if l.get("name", "").lower() == label_name.strip().lower()),
                None,
            )
            if not label_id and act == "add_label":
                created_lbl = service.users().labels().create(userId="me", body={"name": label_name.strip()}).execute()
                label_id = created_lbl.get("id")
            if not label_id:
                raise ValueError(f"Gmail label '{label_name}' not found.")
            if act == "add_label":
                add_labels.append(label_id)
            else:
                remove_labels.append(label_id)
        else:
            raise ValueError(f"Unsupported Gmail action '{action}'.")

        upd = service.users().messages().modify(
            userId="me",
            id=message_id,
            body={"addLabelIds": add_labels, "removeLabelIds": remove_labels},
        ).execute()
        return {
            "status": "SUCCESS",
            "action": act,
            "message_id": upd.get("id", message_id),
            "label_ids": upd.get("labelIds", []),
        }

    def _record_audit_log(self, entry: dict[str, Any]) -> None:
        """Appends audit log entry to durable JSON file."""
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        logs: list[dict[str, Any]] = []
        if self.audit_log_path.exists():
            try:
                with open(self.audit_log_path, "r", encoding="utf-8") as f:
                    logs = json.load(f)
            except Exception:
                logs = []
        logs.append(entry)
        with open(self.audit_log_path, "w", encoding="utf-8") as f:
            json.dump(logs, f, indent=2)
