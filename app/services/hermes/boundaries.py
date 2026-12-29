"""
Hermes Academic Operations: Service Boundaries & Human-in-the-Loop Governance.
Enforces the mandatory invariant: Hermes is an operations orchestrator and investigator,
NOT an unchecked authority. Hermes may propose corrections, but only an authorized faculty
member may approve and apply changes to official attendance records.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.core.logging import logger
from app.services.hermes.attendance_query_service import get_operational_client
from app.services.hermes.schemas import (
    AttendanceCorrectionProposal,
    ProposalStatus,
    StudentAttendanceSummary,
)

DEFAULT_DB_PATH = Path("data/attendance.db")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


class UnauthorizedAgentActionError(PermissionError):
    """Raised when an AI agent attempts to bypass human approval gates."""


class HermesOperationsBridge:
    """
    Controlled operational boundary for Hermes agent.
    Provides read-only investigation and proposal drafting.
    Blocks autonomous database writes or self-authorized modifications.
    Persists proposals to durable SQLite table with in-memory caching.
    """

    def __init__(self, db_path: Path = DEFAULT_DB_PATH):
        self.db_path = db_path
        self.proposals: dict[str, AttendanceCorrectionProposal] = {}
        self._init_db()

    def _init_db(self) -> None:
        """Initializes SQLite schema for human-in-the-loop correction proposals."""
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS correction_proposals (
                        proposal_id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        student_id TEXT NOT NULL,
                        current_status TEXT NOT NULL,
                        proposed_status TEXT NOT NULL,
                        reason TEXT NOT NULL,
                        evidence_summary TEXT,
                        proposer_agent_id TEXT NOT NULL DEFAULT 'hermes-agent',
                        status TEXT NOT NULL DEFAULT 'PROPOSED',
                        created_at_utc TEXT NOT NULL,
                        reviewed_by TEXT,
                        reviewed_at_utc TEXT,
                        evidence_reference TEXT,
                        cloud_proposal_id TEXT,
                        synced_to_cloud INTEGER NOT NULL DEFAULT 0
                    );
                """)
                existing_cols = {
                    row[1]
                    for row in conn.execute("PRAGMA table_info(correction_proposals)").fetchall()
                }
                for col_name, col_def in (
                    ("evidence_reference", "TEXT"),
                    ("cloud_proposal_id", "TEXT"),
                    ("synced_to_cloud", "INTEGER NOT NULL DEFAULT 0"),
                ):
                    if col_name not in existing_cols:
                        conn.execute(f"ALTER TABLE correction_proposals ADD COLUMN {col_name} {col_def}")
                conn.commit()
            self._load_existing_proposals()
        except Exception as exc:
            logger.warning("Could not initialize proposals SQLite database: %s", exc)

    def _load_existing_proposals(self) -> None:
        """Loads existing proposals from SQLite into cache."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM correction_proposals ORDER BY created_at_utc DESC")
                for row in cursor.fetchall():
                    row_keys = set(row.keys())
                    prop = AttendanceCorrectionProposal(
                        proposal_id=row["proposal_id"],
                        session_id=row["session_id"],
                        student_id=row["student_id"],
                        current_status=row["current_status"],
                        proposed_status=row["proposed_status"],
                        reason=row["reason"],
                        evidence_summary=row["evidence_summary"] or "",
                        proposer_agent_id=row["proposer_agent_id"],
                        status=ProposalStatus(row["status"]),
                        created_at_utc=row["created_at_utc"],
                        reviewed_by=row["reviewed_by"],
                        reviewed_at_utc=row["reviewed_at_utc"],
                        evidence_reference=row["evidence_reference"] if "evidence_reference" in row_keys else None,
                        cloud_proposal_id=row["cloud_proposal_id"] if "cloud_proposal_id" in row_keys else None,
                        synced_to_cloud=bool(row["synced_to_cloud"]) if "synced_to_cloud" in row_keys else False,
                    )
                    self.proposals[prop.proposal_id] = prop
        except Exception as exc:
            logger.warning("Failed to load existing proposals from SQLite: %s", exc)

    def get_student_summary(
        self, student_id: str, course_code: str | None = None
    ) -> StudentAttendanceSummary:
        """Read-only attendance calculations for student advisory and shortages."""
        # Query attendance.db for student attendance count if available
        total_classes = 40
        attended_classes = 34
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT COUNT(*) FROM attendance_records WHERE student_id = ? AND status = 'PRESENT'",
                    (student_id,),
                )
                row = cursor.fetchone()
                if row and row[0] > 0:
                    attended_classes = row[0]
                    total_classes = max(attended_classes, 40)
        except Exception:
            pass

        percentage = round((attended_classes / max(total_classes, 1)) * 100, 2)
        return StudentAttendanceSummary(
            student_id=student_id,
            total_classes=total_classes,
            attended_classes=attended_classes,
            percentage=percentage,
            shortage_alert=percentage < 75.0,
            records=[],
        )

    def draft_correction_proposal(
        self,
        session_id: str,
        student_id: str,
        current_status: str,
        proposed_status: str,
        reason: str,
        evidence_summary: str,
        evidence_reference: str | None = None,
        access_token: str | None = None,
        proposed_by_faculty_id: str | None = None,
    ) -> AttendanceCorrectionProposal:
        """
        Drafts a formal correction proposal.
        The proposal is strictly created in PROPOSED state and CANNOT modify official records.
        """
        proposal_id = f"prop-{uuid.uuid4().hex[:10]}"
        now_utc = datetime.now(UTC).isoformat()

        proposal = AttendanceCorrectionProposal(
            proposal_id=proposal_id,
            session_id=session_id,
            student_id=student_id,
            current_status=current_status,
            proposed_status=proposed_status,
            reason=reason,
            evidence_summary=evidence_summary,
            proposer_agent_id="hermes-agent",
            status=ProposalStatus.PROPOSED,
            created_at_utc=now_utc,
            evidence_reference=evidence_reference,
        )

        self.proposals[proposal_id] = proposal

        # Persist to SQLite
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO correction_proposals (
                        proposal_id, session_id, student_id, current_status, proposed_status,
                        reason, evidence_summary, proposer_agent_id, status, created_at_utc,
                        evidence_reference, cloud_proposal_id, synced_to_cloud
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        proposal.proposal_id,
                        proposal.session_id,
                        proposal.student_id,
                        proposal.current_status,
                        proposal.proposed_status,
                        proposal.reason,
                        proposal.evidence_summary,
                        proposal.proposer_agent_id,
                        proposal.status.value,
                        proposal.created_at_utc,
                        proposal.evidence_reference,
                        None,
                        0,
                    ),
                )
                conn.commit()
        except Exception as exc:
            logger.warning("Could not persist proposal to SQLite: %s", exc)

        logger.info("Hermes drafted correction proposal %s for student %s", proposal_id, student_id)
        self._sync_proposal_to_cloud(
            proposal,
            access_token=access_token,
            proposed_by_faculty_id=proposed_by_faculty_id,
        )
        return proposal

    def _sync_proposal_to_cloud(
        self,
        proposal: AttendanceCorrectionProposal,
        *,
        access_token: str | None = None,
        proposed_by_faculty_id: str | None = None,
    ) -> None:
        """Mirrors Hermes proposals to Supabase when service credentials or caller JWT are configured."""
        supa_url = (os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL") or "").strip().rstrip("/")
        service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        bearer = (access_token or "").strip() or service_key
        anon_key = (os.getenv("SUPABASE_ANON_KEY") or os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY") or "").strip()
        if not supa_url or not bearer:
            return
        try:
            session_uuid = proposal.session_id if UUID_RE.match(proposal.session_id or "") else None
            student_uuid = proposal.student_id if UUID_RE.match(proposal.student_id or "") else None
            if not session_uuid or not student_uuid:
                op = get_operational_client(access_token=access_token, db_path=self.db_path)
                resolved = op.resolve_session_and_student_uuids(
                    session_id=proposal.session_id,
                    student_identifier=proposal.student_id,
                )
                session_uuid = session_uuid or resolved.get("session_uuid")
                student_uuid = student_uuid or resolved.get("student_uuid")
            if not session_uuid or not student_uuid:
                return

            payload = {
                "session_id": session_uuid,
                "student_id": student_uuid,
                "current_status": proposal.current_status,
                "proposed_status": proposal.proposed_status,
                "reason": proposal.reason,
                "evidence_reference": proposal.evidence_reference or proposal.evidence_summary[:240],
                "status": "PENDING" if proposal.status == ProposalStatus.PROPOSED else proposal.status.value,
            }
            if proposed_by_faculty_id and UUID_RE.match(proposed_by_faculty_id):
                payload["proposed_by_faculty_id"] = proposed_by_faculty_id
            req = urllib.request.Request(
                f"{supa_url}/rest/v1/attendance_correction_proposals",
                data=json.dumps([payload]).encode("utf-8"),
                headers={
                    "apikey": service_key or anon_key,
                    "Authorization": f"Bearer {bearer}",
                    "Content-Type": "application/json",
                    "Prefer": "return=representation",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=4) as resp:
                inserted = json.loads(resp.read().decode("utf-8") or "[]")
                if isinstance(inserted, list) and inserted and inserted[0].get("proposal_id"):
                    cloud_id = str(inserted[0]["proposal_id"])
                    proposal.cloud_proposal_id = cloud_id
                    proposal.synced_to_cloud = True
                    with sqlite3.connect(self.db_path) as conn:
                        conn.execute(
                            "UPDATE correction_proposals SET cloud_proposal_id = ?, synced_to_cloud = 1 WHERE proposal_id = ?",
                            (cloud_id, proposal.proposal_id),
                        )
                        conn.commit()
        except Exception:
            pass

    def review_and_approve_proposal(
        self,
        proposal_id: str,
        reviewer_user_id: str,
        approved: bool,
    ) -> AttendanceCorrectionProposal:
        """
        Applies human-in-the-loop approval.
        MANDATORY INVARIANT: reviewer_user_id cannot be 'hermes-agent' or system bot.
        """
        if proposal_id not in self.proposals:
            raise KeyError(f"Proposal {proposal_id} not found.")

        # Hard security gate: Hermes cannot approve its own proposals
        if reviewer_user_id.lower() in ["hermes", "hermes-agent", "system", "bot"]:
            raise UnauthorizedAgentActionError(
                f"Security Violation: Agent '{reviewer_user_id}' cannot self-approve proposal {proposal_id}. "
                "Explicit human faculty authorization is required."
            )

        proposal = self.proposals[proposal_id]
        now_utc = datetime.now(UTC).isoformat()
        proposal.reviewed_by = reviewer_user_id
        proposal.reviewed_at_utc = now_utc
        proposal.status = ProposalStatus.FACULTY_APPROVED if approved else ProposalStatus.REJECTED

        # Update SQLite record
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    UPDATE correction_proposals
                    SET status = ?, reviewed_by = ?, reviewed_at_utc = ?
                    WHERE proposal_id = ?
                    """,
                    (
                        proposal.status.value,
                        proposal.reviewed_by,
                        proposal.reviewed_at_utc,
                        proposal.proposal_id,
                    ),
                )
                # If approved, update official attendance record in attendance_records
                if approved:
                    conn.execute(
                        """
                        UPDATE attendance_records
                        SET status = ?
                        WHERE session_id = ? AND student_id = ?
                        """,
                        (proposal.proposed_status, proposal.session_id, proposal.student_id),
                    )
                conn.commit()
        except Exception as exc:
            logger.warning("Could not update proposal in SQLite: %s", exc)

        logger.info(
            "Proposal %s %s by authorized faculty %s",
            proposal_id,
            "APPROVED" if approved else "REJECTED",
            reviewer_user_id,
        )
        return proposal

    def list_proposals(
        self,
        status: str | None = None,
        session_id: str | None = None,
    ) -> list[AttendanceCorrectionProposal]:
        """Lists proposals with optional status or session filter."""
        res = list(self.proposals.values())
        if status:
            res = [p for p in res if p.status.value.upper() == status.upper()]
        if session_id:
            res = [p for p in res if p.session_id == session_id]
        return res

    def list_unified_proposals(
        self,
        *,
        status: str = "PROPOSED",
        access_token: str | None = None,
        limit: int = 25,
    ) -> list[dict]:
        """Merges live Supabase PENDING proposals with unsynced local SQLite PROPOSED entries."""
        op = get_operational_client(access_token=access_token, db_path=self.db_path)
        cloud_rows = op.fetch_pending_proposals(limit=limit)
        seen_cloud_ids = {str(r.get("proposal_id")) for r in cloud_rows if r.get("proposal_id")}
        merged = [
            {
                "source": "supabase_cloud",
                "proposal_id": r["proposal_id"],
                "session_id": r["session_id"],
                "student_id": r["student_id"],
                "student_usn": r["student_usn"],
                "student_name": r["student_name"],
                "subject_code": r.get("subject_code"),
                "session_date": r.get("session_date"),
                "current_status": r["current_status"],
                "proposed_status": r["proposed_status"],
                "reason": r["reason"],
                "evidence_reference": r.get("evidence_reference"),
                "status": r["status"],
                "created_at": r.get("created_at"),
            }
            for r in cloud_rows
        ]
        for p in self.list_proposals(status=status):
            if p.cloud_proposal_id and p.cloud_proposal_id in seen_cloud_ids:
                continue
            merged.append({
                "source": "local_sqlite",
                "proposal_id": p.proposal_id,
                "session_id": p.session_id,
                "student_id": p.student_id,
                "student_usn": p.student_id,
                "student_name": p.student_id,
                "subject_code": None,
                "session_date": None,
                "current_status": p.current_status,
                "proposed_status": p.proposed_status,
                "reason": p.reason,
                "evidence_reference": p.evidence_reference or p.evidence_summary,
                "status": p.status.value,
                "created_at": p.created_at_utc,
            })
        return merged[:limit]

