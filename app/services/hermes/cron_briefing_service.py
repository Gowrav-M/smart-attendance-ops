"""
Hermes Scheduled Cron Briefing & Reconciliation Service.
Synthesizes latest Hermes cron run outputs, Gmail leave requests, live Supabase
attendance_conflicts + student_correction_requests, and VTU <75% shortage risks
into Web Portal briefing digests with 1-Click Faculty Approve action items.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.services.hermes.attendance_query_service import get_operational_client
from app.services.hermes.boundaries import HermesOperationsBridge
from app.services.hermes.google.gmail_notifier import StudentGmailNotifier
from app.services.hermes.runtime_bridge import resolve_hermes_cli_exe

logger = logging.getLogger("hermes.cron_briefing")

HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
CRON_OUTPUT_DIR = HERMES_HOME / "cron" / "output"
CRON_JOBS_PATH = HERMES_HOME / "cron" / "jobs.json"
DEFAULT_BRIEFINGS_DIR = Path(r"D:\SmartAttendanceAgent\workspace\briefings")
USN_RE = re.compile(r"\b(4MN[0-9]{2}[A-Z]{2}[0-9]{3})\b", re.I)


def _extract_cron_response_body(raw_md: str) -> str:
    """Extracts the ## Response section from a Hermes cron output markdown file."""
    if not raw_md:
        return ""
    marker = "## Response"
    if marker in raw_md:
        body = raw_md.split(marker, 1)[1].strip()
        return body
    return raw_md.strip()


class CronBriefingService:
    """Stores and retrieves in-app Co-Pilot briefings for the Web Portal."""

    def __init__(
        self,
        briefings_dir: Path = DEFAULT_BRIEFINGS_DIR,
        cron_output_dir: Path = CRON_OUTPUT_DIR,
        cron_jobs_path: Path = CRON_JOBS_PATH,
    ) -> None:
        self.briefings_dir = briefings_dir
        self.cron_output_dir = cron_output_dir
        self.cron_jobs_path = cron_jobs_path
        self.briefings_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.briefings_dir / "briefings_index.json"

    def _load_index(self) -> list[dict[str, Any]]:
        if not self.index_path.exists():
            return []
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_index(self, items: list[dict[str, Any]]) -> None:
        self.index_path.write_text(
            json.dumps(items[:40], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _read_recent_cron_outputs(self, limit: int = 8) -> list[dict[str, Any]]:
        if not self.cron_output_dir.exists():
            return []
        files = [
            p for p in self.cron_output_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in {".md", ".txt", ".log", ".json"}
        ]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        out: list[dict[str, Any]] = []
        for f in files[:limit]:
            try:
                raw_text = f.read_text(encoding="utf-8", errors="replace")
                clean_resp = _extract_cron_response_body(raw_text)[:2500]
                rel_parent = f.parent.name if f.parent != self.cron_output_dir else None
                out.append({
                    "job_id": rel_parent,
                    "file_name": f.name,
                    "modified_utc": datetime.fromtimestamp(f.stat().st_mtime, UTC).isoformat(),
                    "excerpt": clean_resp,
                })
            except Exception:
                continue
        return out

    def list_cron_jobs(self) -> dict[str, Any]:
        """Reads Hermes cron/jobs.json and pairs each job with its latest parsed output file."""
        raw_jobs: list[dict[str, Any]] = []
        if self.cron_jobs_path.exists():
            try:
                data = json.loads(self.cron_jobs_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("jobs"), list):
                    raw_jobs = data["jobs"]
            except Exception as exc:
                logger.warning("Failed reading cron jobs file %s: %s", self.cron_jobs_path, exc)

        jobs_out: list[dict[str, Any]] = []
        for job in raw_jobs:
            jid = str(job.get("id") or "").strip()
            latest_response = None
            latest_output_utc = None
            job_dir = self.cron_output_dir / jid if jid else None
            if job_dir and job_dir.exists() and job_dir.is_dir():
                run_files = sorted(
                    [p for p in job_dir.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".txt"}],
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                if run_files:
                    latest_file = run_files[0]
                    try:
                        latest_response = _extract_cron_response_body(
                            latest_file.read_text(encoding="utf-8", errors="replace")
                        )
                        latest_output_utc = datetime.fromtimestamp(latest_file.stat().st_mtime, UTC).isoformat()
                    except Exception:
                        pass

            jobs_out.append({
                "id": jid,
                "name": job.get("name") or f"Job {jid}",
                "schedule": job.get("schedule_display") or str((job.get("schedule") or {}).get("display") or ""),
                "state": job.get("state") or ("scheduled" if job.get("enabled") else "paused"),
                "enabled": bool(job.get("enabled")),
                "repeat": job.get("repeat") or {},
                "next_run_at": job.get("next_run_at"),
                "last_run_at": job.get("last_run_at"),
                "last_status": job.get("last_status"),
                "last_error": job.get("last_error"),
                "deliver": job.get("deliver"),
                "created_at": job.get("created_at"),
                "latest_response": latest_response,
                "latest_output_utc": latest_output_utc,
            })

        # Sort active/running first, then newest updated/created
        jobs_out.sort(
            key=lambda j: (
                0 if j.get("enabled") else 1,
                str(j.get("last_run_at") or j.get("created_at") or ""),
            ),
            reverse=False,
        )
        # Keep non-enabled sorted newest first too
        active = [j for j in jobs_out if j.get("enabled")]
        inactive = sorted(
            [j for j in jobs_out if not j.get("enabled")],
            key=lambda j: str(j.get("last_run_at") or j.get("created_at") or ""),
            reverse=True,
        )
        ordered = active + inactive
        return {
            "status": "SUCCESS",
            "active_count": len(active),
            "total_count": len(ordered),
            "jobs": ordered,
        }

    def control_cron_job(self, job_id: str, action: str) -> dict[str, Any]:
        """Executes pause, resume, remove, cancel, or run on a scheduled Hermes cron job."""
        clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(job_id or ""))
        norm_action = (action or "").strip().lower()
        action_map = {
            "stop": "pause",
            "pause": "pause",
            "resume": "resume",
            "remove": "remove",
            "delete": "remove",
            "cancel": "cancel",
            "run": "run",
        }
        cli_action = action_map.get(norm_action)
        if not clean_id or not cli_action:
            return {"status": "ERROR", "error": f"Invalid job_id or action '{action}'"}

        hermes_exe = resolve_hermes_cli_exe(HERMES_HOME)
        if not hermes_exe or not hermes_exe.exists():
            return {"status": "ERROR", "error": "Hermes CLI executable not found"}

        proc = subprocess.run(
            [str(hermes_exe), "cron", cli_action, clean_id],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return {
            "status": "SUCCESS" if proc.returncode == 0 else "ERROR",
            "job_id": clean_id,
            "action": cli_action,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "jobs": self.list_cron_jobs().get("jobs", []),
        }

    def list_briefings(self, *, limit: int = 15, access_token: str | None = None) -> dict[str, Any]:
        """Returns persisted triage briefings alongside live pending counts."""
        items = self._load_index()
        op = get_operational_client(access_token=access_token)
        conflicts = op.fetch_pending_conflicts(limit=25)
        disputes = op.fetch_student_disputes(status="PENDING", limit=25)
        bridge = HermesOperationsBridge()
        proposals = bridge.list_unified_proposals(status="PROPOSED", access_token=access_token, limit=25)
        unacked = sum(1 for i in items if not i.get("acknowledged"))
        return {
            "status": "SUCCESS",
            "unacknowledged_briefings": unacked,
            "live_pending_counts": {
                "conflicts": len(conflicts),
                "student_disputes": len(disputes),
                "correction_proposals": len(proposals),
                "total_actionable": len(conflicts) + len(disputes) + len(proposals),
            },
            "briefings": items[:limit],
            "cron_logs": self._read_recent_cron_outputs(limit=3),
        }

    def acknowledge_briefing(self, briefing_id: str, reviewer_user_id: str = "faculty") -> dict[str, Any]:
        items = self._load_index()
        for item in items:
            if item.get("briefing_id") == briefing_id:
                item["acknowledged"] = True
                item["acknowledged_by"] = reviewer_user_id
                item["acknowledged_at_utc"] = datetime.now(UTC).isoformat()
                self._save_index(items)
                return {"status": "ACKNOWLEDGED", "briefing": item}
        return {"status": "NOT_FOUND", "briefing_id": briefing_id}

    def run_triage_pass(
        self,
        *,
        days_back: int = 7,
        access_token: str | None = None,
        trigger: str = "manual_web_trigger",
    ) -> dict[str, Any]:
        """
        Runs a bounded Co-Pilot reconciliation pass across Gmail inbox (leave/OD),
        live Supabase attendance_conflicts, student_correction_requests, and proposals.
        Strictly read/stage-only: never modifies final_attendance_records directly.
        """
        op = get_operational_client(access_token=access_token)
        conflicts = op.fetch_pending_conflicts(limit=25)
        disputes = op.fetch_student_disputes(status="PENDING", limit=25)
        bridge = HermesOperationsBridge()
        proposals = bridge.list_unified_proposals(status="PROPOSED", access_token=access_token, limit=25)

        notifier = StudentGmailNotifier()
        leave_emails: list[dict[str, Any]] = []
        try:
            inbox_res = notifier.search_student_messages(
                query=f"newer_than:{max(1, int(days_back))}d (medical OR leave OR absent OR duty OR condonation OR fever)",
                max_results=12,
            )
            leave_emails = inbox_res.get("messages", []) if isinstance(inbox_res, dict) else []
        except Exception as exc:
            logger.info("Gmail triage skipped/offline: %s", exc)

        # Match leave emails with pending conflicts/disputes by USN or sender
        matches: list[dict[str, Any]] = []
        action_cards: list[dict[str, Any]] = []

        conflict_by_usn = {str(c.get("student_usn") or "").upper(): c for c in conflicts}
        dispute_by_usn = {str(d.get("student_usn") or "").upper(): d for d in disputes}

        for mail in leave_emails:
            text_blob = f"{mail.get('subject', '')} {mail.get('snippet', '')} {mail.get('from', '')}"
            usn_m = USN_RE.search(text_blob)
            usn = (mail.get("student_usn") or (usn_m.group(1).upper() if usn_m else "")).upper()
            linked_conflict = conflict_by_usn.get(usn) if usn else None
            linked_dispute = dispute_by_usn.get(usn) if usn else None
            matches.append({
                "message_id": mail.get("message_id"),
                "student_usn": usn or None,
                "student_name": mail.get("student_name"),
                "subject": mail.get("subject"),
                "date": mail.get("date"),
                "linked_conflict_id": (linked_conflict or {}).get("conflict_id"),
                "linked_dispute_id": (linked_dispute or {}).get("request_id"),
            })

        for c in conflicts[:10]:
            action_cards.append({
                "card_type": "APPROVAL_PROPOSAL_CARD",
                "action_kind": "CONFLICT_RESOLUTION",
                "target_id": c["conflict_id"],
                "session_id": c.get("session_id"),
                "student_id": c.get("student_id"),
                "student_usn": c.get("student_usn"),
                "student_name": c.get("student_name"),
                "subject_code": c.get("subject_code") or "BCS 501",
                "session_date": c.get("session_date"),
                "current_status": "QUARANTINED",
                "proposed_status": "PRESENT",
                "reason": c.get("conflict_reason") or "Biometric kiosk conflict requiring human review",
                "evidence_reference": f"conflict:{c['conflict_id']}",
                "status": "PENDING",
            })

        for d in disputes[:10]:
            action_cards.append({
                "card_type": "APPROVAL_PROPOSAL_CARD",
                "action_kind": "DISPUTE_ADJUDICATION",
                "target_id": d["request_id"],
                "session_id": d.get("session_id"),
                "student_id": d.get("student_id"),
                "student_usn": d.get("student_usn"),
                "student_name": d.get("student_name"),
                "subject_code": d.get("subject_code") or "BCS 501",
                "session_date": d.get("session_date"),
                "current_status": "ABSENT",
                "proposed_status": d.get("claimed_status") or "PRESENT",
                "reason": d.get("reason") or "Student dispute claim",
                "evidence_reference": d.get("evidence_attachment_url") or f"dispute:{d['request_id']}",
                "status": "PENDING",
            })

        briefing_id = f"brief-{uuid.uuid4().hex[:10]}"
        briefing = {
            "briefing_id": briefing_id,
            "trigger": trigger,
            "created_at_utc": datetime.now(UTC).isoformat(),
            "acknowledged": False,
            "summary": {
                "leave_emails_scanned": len(leave_emails),
                "pending_conflicts": len(conflicts),
                "pending_disputes": len(disputes),
                "pending_proposals": len(proposals),
            },
            "leave_reconciliations": matches,
            "action_cards": action_cards,
        }

        items = self._load_index()
        items.insert(0, briefing)
        self._save_index(items)
        return briefing
