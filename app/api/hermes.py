"""
FastAPI Endpoints for Hermes Academic Operations Intelligence & Integration Hub.
Surfaces native agent conversations, SSE streaming, integration status, and
human-in-the-loop proposal authorization for Next.js Faculty & Admin portals.
"""

from __future__ import annotations

import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.services.hermes.boundaries import UnauthorizedAgentActionError
from app.services.hermes.historical.importer import (
    DEFAULT_DB_PATH,
    HistoricalAttendanceImporter,
    ImportApprovalMismatchError,
    UnapprovedImportError,
)
from app.services.hermes.runtime_bridge import HermesRuntimeBridge

router = APIRouter(prefix="/api/v1/hermes", tags=["Hermes Academic AI"])

# Shared bridge instance
bridge = HermesRuntimeBridge()


# ============================================================================
# Request / Response Schemas
# ============================================================================
class ChatRequest(BaseModel):
    query: str = Field(..., description="Faculty or administrator query in plain English")
    session_id: str | None = Field(None, description="Conversation session ID (auto-generated if omitted)")
    faculty_user_id: str = Field("faculty-sandhya-r", description="Authenticated faculty user ID")


class ModelConfigUpdate(BaseModel):
    provider: str = Field("openrouter", description="Model provider (e.g. openrouter, nous_portal, openai, openai-codex)")
    model: str = Field(..., description="Model ID")
    api_key: str | None = None


class CodexPollRequest(BaseModel):
    device_auth_id: str = Field(..., description="Device authorization ID returned from start")
    user_code: str | None = Field(None, description="Optional user code for verification")


class ProposalReviewRequest(BaseModel):
    reviewer_user_id: str = Field(..., description="Authenticated faculty user ID performing the review")
    approved: bool = Field(..., description="True to approve and commit to records, False to reject")


class GmailDraftRequest(BaseModel):
    recipient: str = Field(..., description="Recipient email address")
    subject: str = Field(..., description="Email subject")
    body: str = Field(..., description="Email body content")
    student_id: str | None = Field(None, description="Optional student USN")
    student_name: str | None = Field(None, description="Optional student name")
    sender_faculty_id: str = Field("faculty-sandhya-r", description="Faculty sender ID")


class GmailSendRequest(BaseModel):
    draft_id: str = Field(..., description="Durable draft ID in gmail_drafts table")
    approver_user_id: str = Field("faculty-sandhya-r", description="Approver faculty ID")
    approver_name: str = Field("Prof. Sandhya R", description="Approver full name")
    dry_run: bool = Field(False, description="Dry-run simulation mode")


class HistoricalPreviewRequest(BaseModel):
    file_path: str | None = Field(None, description="Path to historical spreadsheet file (.csv or .xlsx)")


class HistoricalApproveRequest(BaseModel):
    file_checksum: str = Field(..., description="SHA-256 checksum of the verified spreadsheet file")
    approver_user_id: str = Field(..., description="Faculty or admin user ID providing formal authorization")
    approver_name: str = Field(..., description="Full name of the faculty/admin approver")
    notes: str | None = Field("", description="Optional justification or verification notes")


class HistoricalImportRequest(BaseModel):
    file_path: str | None = Field(None, description="Path to historical spreadsheet file (.csv or .xlsx)")
    approval_token: str = Field(..., description="Cryptographic approval token generated in Stage 2")
    dry_run: bool = Field(False, description="Dry-run simulation mode")


# ============================================================================
# Chat & Streaming Endpoints
# ============================================================================
@router.post("/chat")
def chat_with_hermes(req: ChatRequest) -> dict[str, Any]:
    """
    Synchronous conversational turn with Hermes Academic Intelligence.
    Executes reasoning, executes relevant MCP tools, and returns formatted
    evidence cards and correction proposals.
    """
    try:
        return bridge.execute_chat(
            query=req.query,
            session_id=req.session_id,
            faculty_user_id=req.faculty_user_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Hermes Agent conversation failed: {exc}",
        ) from exc


@router.post("/chat/stream")
async def stream_chat_with_hermes(req: ChatRequest):
    """
    Server-Sent Events (SSE) streaming endpoint.
    Emits real-time thinking states, tool invocation events, delta text chunks,
    and interactive proposal cards.
    """
    try:
        generator = bridge.stream_chat(
            query=req.query,
            session_id=req.session_id,
            faculty_user_id=req.faculty_user_id,
        )
        return StreamingResponse(
            generator,
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Hermes streaming failed: {exc}",
        ) from exc


@router.get("/sessions")
def list_chat_sessions() -> dict[str, Any]:
    """Lists all active chat sessions from database and in-memory store."""
    convs = bridge.conversation_manager.list_conversations(user_id="default", limit=50)
    sessions_list = []
    for c in convs:
        sessions_list.append({
            "session_id": c["conversation_id"],
            "title": c["title"],
            "message_count": c.get("message_count", 0),
            "last_timestamp_utc": c.get("last_activity_utc") or c.get("updated_at_utc"),
        })
    return {"sessions": sessions_list}


@router.get("/sessions/{session_id}")
def get_session_history(session_id: str) -> dict[str, Any]:
    """Retrieves full conversation history for a session from SQLite database."""
    db_messages = bridge.conversation_manager.get_messages(session_id)
    if db_messages:
        return {"session_id": session_id, "messages": db_messages}

    if session_id in bridge.sessions:
        return {"session_id": session_id, "messages": bridge.sessions[session_id]}

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Session {session_id} not found")


@router.get("/conversations")
def list_user_conversations(
    user_id: str = "faculty-sandhya-r",
    role: str = "FACULTY",
    limit: int = 30,
) -> dict[str, Any]:
    """Lists persistent conversations for a user and role."""
    convs = bridge.conversation_manager.list_conversations(user_id=user_id, role=role, limit=limit)
    return {"user_id": user_id, "role": role, "count": len(convs), "conversations": convs}


@router.get("/conversations/{conversation_id}")
def get_conversation_details(conversation_id: str) -> dict[str, Any]:
    """Retrieves conversation metadata and full message history."""
    conv = bridge.conversation_manager.get_or_create_conversation(conversation_id, user_id="default")
    messages = bridge.conversation_manager.get_messages(conversation_id)
    return {"conversation": conv, "messages": messages}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str) -> dict[str, Any]:
    """Deletes conversation and cascading message history."""
    deleted = bridge.conversation_manager.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Conversation {conversation_id} not found")
    return {"status": "DELETED", "conversation_id": conversation_id}


# ============================================================================
# Gmail Notification & Human Approval Endpoints
# ============================================================================
@router.post("/gmail/draft")
def create_gmail_draft(req: GmailDraftRequest) -> dict[str, Any]:
    """Creates a new durable email draft in SQLite requiring human faculty approval."""
    try:
        from app.services.hermes.mcp_server import do_gmail_create_draft
        res = do_gmail_create_draft(
            recipient=req.recipient,
            subject=req.subject,
            body=req.body,
            student_id=req.student_id,
            student_name=req.student_name,
            sender_faculty_id=req.sender_faculty_id,
            db_path=bridge.db_path,
        )
        return {"status": "SUCCESS", "draft": res}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create Gmail draft: {exc}",
        ) from exc


@router.post("/gmail/send")
def send_approved_gmail(req: GmailSendRequest) -> dict[str, Any]:
    """
    Formally approves and dispatches a Gmail draft via the central Google Workspace OAuth account.
    Validates human authorization and prevents duplicate sends.
    """
    try:
        from app.services.hermes.mcp_server import do_gmail_send_approved_message
        res = do_gmail_send_approved_message(
            draft_id=req.draft_id,
            approver_user_id=req.approver_user_id,
            approver_name=req.approver_name,
            dry_run=req.dry_run,
            db_path=bridge.db_path,
        )
        return {"status": "SUCCESS", "result": res}
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Gmail dispatch failed: {exc}",
        ) from exc


@router.get("/gmail/drafts/{draft_id}")
def get_gmail_draft_status(draft_id: str) -> dict[str, Any]:
    """Checks the status and delivery telemetry of a Gmail draft."""
    draft = bridge.gmail_notifier.get_draft(draft_id)
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Draft {draft_id} not found")
    return {"status": "SUCCESS", "draft": draft}


# ============================================================================
# Integration Hub Endpoints
# ============================================================================
@router.get("/integrations")
def get_integrations_status() -> dict[str, Any]:
    """
    Returns live health and connection status of all external services:
    Nous Research Hermes Runtime, Academic Operations MCP, Model Providers,
    Nous Portal, and Google Workspace.
    """
    return bridge.get_integrations_status()


@router.post("/integrations/model")
def update_model_provider(req: ModelConfigUpdate) -> dict[str, Any]:
    """Updates AI model provider and default model in Hermes configuration."""
    return bridge.update_model_config(
        provider=req.provider,
        model=req.model,
        api_key=req.api_key,
    )


# ============================================================================
# OpenAI Codex OAuth Provider Endpoints
# ============================================================================
@router.post("/auth/codex/start")
def start_codex_oauth() -> dict[str, Any]:
    """
    Step 1 of OpenAI Codex OAuth: requests a device code from OpenAI.
    Returns verification_url (https://auth.openai.com/codex/device) and user_code.
    """
    from app.services.hermes import codex_oauth
    try:
        return codex_oauth.request_device_code()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to initiate Codex device OAuth: {exc}",
        )


@router.post("/auth/codex/poll")
def poll_codex_oauth(req: CodexPollRequest) -> dict[str, Any]:
    """
    Step 2 of OpenAI Codex OAuth: polls OpenAI to check if user authorized the device.
    When complete, saves tokens to %LOCALAPPDATA%\\hermes\\auth.json.
    """
    from app.services.hermes import codex_oauth
    try:
        return codex_oauth.poll_device_code(req.device_auth_id, req.user_code)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Polling failed: {exc}",
        )


@router.get("/auth/codex/status")
def get_codex_oauth_status() -> dict[str, Any]:
    """
    Returns live connection and expiration status of OpenAI Codex subscription.
    """
    from app.services.hermes import codex_oauth
    return codex_oauth.get_codex_status()


@router.get("/codex/models")
def get_codex_available_models() -> dict[str, Any]:
    """
    Returns list of curated OpenAI Codex models available to the Hermes runtime.
    """
    from app.services.hermes import codex_oauth
    return {"models": codex_oauth.get_available_codex_models()}


# ============================================================================
# Human-in-the-Loop Governance Endpoints
# ============================================================================
@router.get("/proposals")
def list_attendance_proposals(
    status_filter: str | None = Query(None, alias="status"),
    session_id: str | None = Query(None),
) -> dict[str, Any]:
    """
    Lists attendance correction proposals drafted by Hermes Agent.
    Proposals require faculty authorization to alter official records.
    """
    proposals = bridge.list_proposals(status=status_filter, session_id=session_id)
    return {
        "count": len(proposals),
        "proposals": proposals,
    }


@router.post("/proposals/{proposal_id}/review")
def review_proposal(proposal_id: str, req: ProposalReviewRequest) -> dict[str, Any]:
    """
    Applies human faculty authorization to a proposed correction.
    STRICT GOVERNANCE: Rejects self-approval by AI agent.
    """
    try:
        if req.approved:
            res = bridge.approve_proposal(proposal_id, reviewer_user_id=req.reviewer_user_id)
        else:
            res = bridge.reject_proposal(proposal_id, reviewer_user_id=req.reviewer_user_id)
        return {"status": "SUCCESS", "proposal": res}
    except KeyError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Proposal {proposal_id} not found",
        )
    except UnauthorizedAgentActionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to review proposal: {exc}",
        )


# ============================================================================
# Historical Attendance Visibility & 3-Stage Governance Endpoints
# ============================================================================
@router.get("/historical/sessions")
def list_historical_sessions(
    limit: int = Query(200, ge=1, le=500),
    subject_code: str | None = Query(None),
) -> dict[str, Any]:
    """
    Retrieves historical sessions stored in SQLite edge database (provenance = 'LECTURER_HISTORICAL_IMPORT').
    Enables faculty dashboard visibility of offline-imported historical academic records.
    """
    if not DEFAULT_DB_PATH.exists():
        return {"total_sessions": 0, "sessions": []}

    where_clauses = ["provenance = 'LECTURER_HISTORICAL_IMPORT'"]
    params: list[Any] = []
    if subject_code:
        norm_subj = subject_code.upper().strip()
        where_clauses.append("(UPPER(subject_code) = ? OR UPPER(session_id) LIKE ?)")
        params.extend([norm_subj, f"%{norm_subj.replace(' ', '')}%"])

    where_str = " AND ".join(where_clauses)
    sessions: list[dict[str, Any]] = []

    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        sql = f"""
            SELECT
                session_id,
                COALESCE(subject_code, 'GENERAL') as subject_code,
                lecture_date,
                period_index,
                import_batch_id,
                provenance,
                approved_by,
                approval_token,
                COUNT(*) as total_records,
                SUM(CASE WHEN status IN ('ATTENDED', 'PRESENT') THEN 1 ELSE 0 END) as attended_count,
                SUM(CASE WHEN status IN ('ABSENT_UNEXCUSED', 'ABSENT') THEN 1 ELSE 0 END) as absent_count,
                SUM(CASE WHEN status IN ('EXCUSED_MEDICAL', 'EXCUSED_MEDICAL_OD', 'EXCUSED_OD') THEN 1 ELSE 0 END) as excused_count,
                SUM(CASE WHEN status = 'CANCELLED_OR_NOT_CONDUCTED_SESSION' THEN 1 ELSE 0 END) as cancelled_count
            FROM attendance_records
            WHERE {where_str}
            GROUP BY session_id
            ORDER BY lecture_date DESC, period_index ASC
            LIMIT ?
        """
        cur.execute(sql, params + [limit])
        for r in cur.fetchall():
            effective = (r["total_records"] or 0) - (r["cancelled_count"] or 0)
            att = r["attended_count"] or 0
            exc = r["excused_count"] or 0
            rate = round(((att + exc) / max(effective, 1)) * 100, 1) if effective > 0 else 0.0
            sessions.append({
                "session_id": r["session_id"],
                "subject_code": r["subject_code"],
                "lecture_date": r["lecture_date"],
                "period_index": r["period_index"],
                "import_batch_id": r["import_batch_id"],
                "provenance": r["provenance"],
                "approved_by": r["approved_by"],
                "approval_token": r["approval_token"],
                "total_records": r["total_records"],
                "attended_count": att,
                "absent_count": r["absent_count"] or 0,
                "excused_count": exc,
                "attendance_percentage": rate,
            })

    return {"total_sessions": len(sessions), "sessions": sessions}


@router.get("/historical/sessions/{session_id}")
def get_historical_session_details(
    session_id: str,
) -> dict[str, Any]:
    """
    Retrieves full student attendance roster and provenance telemetry for a specific historical session.
    Enforces strict biometric null-guards (face_confidence=None, liveness=None, snapshot=None).
    """
    if not DEFAULT_DB_PATH.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Database not found")

    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            """
            SELECT record_id, session_id, student_id, student_name, channel,
                   confidence_score, snapshot_path, timestamp_utc, status, provenance,
                   subject_code, period_index, lecture_date, source_row_hash, match_status,
                   source_file_checksum, import_batch_id, source_sheet, source_row_index,
                   face_confidence, liveness_score, device_id, approved_by, approval_token
            FROM attendance_records
            WHERE session_id = ?
            ORDER BY student_id ASC
            """,
            (session_id,),
        )
        rows = cur.fetchall()
        if not rows:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Session '{session_id}' not found")

        first = rows[0]
        records = [
            {
                "record_id": r["record_id"],
                "student_id": r["student_id"],
                "student_name": r["student_name"],
                "status": r["status"],
                "channel": r["channel"],
                "provenance": r["provenance"],
                # Strict Biometric Null-Guard
                "confidence_score": None,
                "face_confidence": None,
                "liveness_score": None,
                "snapshot_path": None,
                "device_id": None,
                "timestamp_utc": r["timestamp_utc"],
                "import_batch_id": r["import_batch_id"],
                "approved_by": r["approved_by"],
                "approval_token": r["approval_token"],
                "source_sheet": r["source_sheet"],
                "source_row_index": r["source_row_index"],
                "match_status": r["match_status"],
            }
            for r in rows
        ]

        total = len(records)
        attended = sum(1 for r in records if r["status"] in ("ATTENDED", "PRESENT"))
        absent = sum(1 for r in records if r["status"] in ("ABSENT_UNEXCUSED", "ABSENT"))
        excused = sum(1 for r in records if r["status"] in ("EXCUSED_MEDICAL", "EXCUSED_MEDICAL_OD", "EXCUSED_OD"))
        pct = round(((attended + excused) / max(total, 1)) * 100, 1) if total > 0 else 0.0

        return {
            "session_id": session_id,
            "subject_code": first["subject_code"],
            "lecture_date": first["lecture_date"],
            "period_index": first["period_index"],
            "provenance": first["provenance"],
            "import_batch_id": first["import_batch_id"],
            "approved_by": first["approved_by"],
            "approval_token": first["approval_token"],
            "total_records": total,
            "attended_count": attended,
            "absent_count": absent,
            "excused_count": excused,
            "attendance_percentage": pct,
            "records": records,
        }


@router.get("/historical/student/{usn}")
def get_student_historical_summary(
    usn: str,
) -> dict[str, Any]:
    """
    Retrieves official IA-1 aggregate attendance summaries for a specific student USN.
    Powers student portal hybrid sourcing and personal attendance transparency.
    """
    if not DEFAULT_DB_PATH.exists():
        return {"usn": usn, "found": False, "records": [], "overall": None}

    clean_usn = usn.strip().upper()
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            """
            SELECT summary_id, student_id, student_name, subject_code, original_subject_code,
                   subject_name, month_or_term, total_conducted, total_attended,
                   medical_excused, od_excused, attendance_percentage, import_batch_id
            FROM aggregate_attendance_summaries
            WHERE UPPER(student_id) = ?
            ORDER BY subject_code ASC
            """,
            (clean_usn,),
        )
        rows = cur.fetchall()
        if not rows:
            return {"usn": clean_usn, "found": False, "records": [], "overall": None}

        total_cond = sum(r["total_conducted"] or 0 for r in rows)
        total_att = sum(r["total_attended"] or 0 for r in rows)
        pct = round((total_att / max(total_cond, 1)) * 100, 1) if total_cond > 0 else 0.0

        records = [
            {
                "subject_code": r["subject_code"],
                "subject_name": r["subject_name"] or r["subject_code"],
                "conducted": r["total_conducted"],
                "attended": r["total_attended"],
                "attendance_percentage": r["attendance_percentage"],
                "assessment_period": r["month_or_term"],
                "is_critical": (r["attendance_percentage"] or 0) < 75.0,
                "is_condonation": 75.0 <= (r["attendance_percentage"] or 0) < 85.0,
            }
            for r in rows
        ]

        return {
            "usn": clean_usn,
            "student_name": rows[0]["student_name"],
            "found": True,
            "total_conducted": total_cond,
            "total_attended": total_att,
            "overall_percentage": pct,
            "assessment_period": rows[0]["month_or_term"],
            "records": records,
        }


@router.get("/historical/students")
def get_historical_students(
    section: str = Query("5A", description="Cohort section identifier (default: 5A)"),
) -> dict[str, Any]:
    """
    Hybrid Sourcing Endpoint for Section Cohort (Option A).
    Returns the authoritative 64-student cohort for Section 5A from the edge aggregate attendance dataset.
    Provides verified student roster data to faculty and admin dashboards without synthetic cloud auth accounts.
    """
    if not DEFAULT_DB_PATH.exists():
        return {"section": section, "count": 0, "students": []}

    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            """
            SELECT 
                student_id as usn,
                student_name as name,
                SUM(total_conducted) as total_conducted,
                SUM(total_attended) as total_attended,
                ROUND(AVG(attendance_percentage), 2) as avg_attendance_pct,
                COUNT(DISTINCT subject_code) as enrolled_subjects
            FROM aggregate_attendance_summaries
            GROUP BY student_id, student_name
            ORDER BY student_id ASC
            """
        )
        rows = cur.fetchall()

        students = []
        for r in rows:
            usn = r["usn"].strip().upper()
            email = f"{usn.lower()}@gmail.com"
            students.append({
                "student_id": usn,
                "usn": usn,
                "name": r["name"].strip(),
                "email": email,
                "total_conducted": r["total_conducted"],
                "total_attended": r["total_attended"],
                "attendance_percentage": r["avg_attendance_pct"],
                "enrolled_subjects": r["enrolled_subjects"],
                "section": section,
                "semester": 5,
                "department": "CSE (AI & ML)",
            })

        return {
            "section": section,
            "count": len(students),
            "students": students,
        }


@router.post("/historical/preview")
def preview_historical_import(req: HistoricalPreviewRequest) -> dict[str, Any]:
    """
    Stage 1: Generates dry-run validation preview and computes SHA-256 checksum without mutating database.
    """
    file_path_str = req.file_path
    if not file_path_str:
        p_xlsx = Path("data/fixtures/mit_5th_sem_historical_attendance.xlsx")
        p_csv = Path("data/fixtures/mit_5th_sem_historical_attendance.csv")
        file_path = p_xlsx if p_xlsx.exists() else p_csv
    else:
        file_path = Path(file_path_str)

    if not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Historical file '{file_path}' not found",
        )

    importer = HistoricalAttendanceImporter()
    preview = importer.generate_preview(file_path)
    return {"status": "SUCCESS", "preview": asdict(preview)}


@router.post("/historical/approve")
def approve_historical_import(req: HistoricalApproveRequest) -> dict[str, Any]:
    """
    Stage 2: Records formal human approval token tied to file SHA-256 checksum.
    Required before official import execution.
    """
    importer = HistoricalAttendanceImporter()
    try:
        token = importer.create_approval(
            file_checksum=req.file_checksum,
            approver_user_id=req.approver_user_id,
            approver_name=req.approver_name,
            notes=req.notes or "",
        )
        return {
            "status": "APPROVED",
            "approval_token": token,
            "file_checksum": req.file_checksum,
            "approver_name": req.approver_name,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create approval token: {exc}",
        )


@router.post("/historical/import")
def execute_historical_import(req: HistoricalImportRequest) -> dict[str, Any]:
    """
    Stage 3: Executes idempotent ingestion into edge attendance_records.
    Strictly verifies approval token matches file SHA-256 and has not been consumed.
    """
    file_path_str = req.file_path
    if not file_path_str:
        p_xlsx = Path("data/fixtures/mit_5th_sem_historical_attendance.xlsx")
        p_csv = Path("data/fixtures/mit_5th_sem_historical_attendance.csv")
        file_path = p_xlsx if p_xlsx.exists() else p_csv
    else:
        file_path = Path(file_path_str)

    if not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Historical file '{file_path}' not found",
        )

    importer = HistoricalAttendanceImporter()
    try:
        return importer.import_file(
            file_path=file_path,
            approval_token=req.approval_token,
            dry_run=req.dry_run,
        )
    except UnapprovedImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        )
    except ImportApprovalMismatchError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Historical import failed: {exc}",
        )
