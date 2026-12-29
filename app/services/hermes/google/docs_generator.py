"""
Google Docs VTU Academic Compliance Document Generator.
Creates institutional Google Docs (using authorized https://www.googleapis.com/auth/documents
scope) and cleanly formatted PDF/XLSX compliance exports without leaking Python scripts.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.services.hermes.google.oauth_creds import load_google_credentials_for_caller

logger = logging.getLogger("hermes.google.docs")

HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
GOOGLE_TOKEN_PATH = HERMES_HOME / "google_token.json"
DEFAULT_REPORTS_DIR = Path(r"D:\SmartAttendanceAgent\workspace\reports")


def load_google_credentials() -> Credentials | None:
    return load_google_credentials_for_caller(GOOGLE_TOKEN_PATH)


class AcademicDocsGenerator:
    """Generates VTU Shortage Warning Notices & Condonation Petitions in Google Docs."""

    def __init__(
        self,
        creds: Credentials | None = None,
        reports_dir: Path = DEFAULT_REPORTS_DIR,
        *,
        offline_only: bool = False,
    ) -> None:
        self.creds = None if offline_only else (creds or load_google_credentials())
        self.reports_dir = reports_dir
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    def _build_shortage_notice_text(
        self,
        *,
        course_code: str | None = None,
        assessment_period: str = "1st IA",
        shortage_rows: list[dict[str, Any]],
    ) -> tuple[str, str]:
        date_str = datetime.now().strftime("%d %b %Y")
        scope_label = course_code or "All 5th Sem Section A Subjects"
        title = f"MIT Thandavapura - VTU Attendance Shortage Notice ({scope_label})"
        lines = [
            "MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA",
            "Department of CSE (Artificial Intelligence & Machine Learning)",
            "5th Semester - Section A | VTU 2022 Scheme (Clause 22OB4.3)",
            f"Date: {date_str} | Period: {assessment_period} | Scope: {scope_label}",
            "",
            "STATUTORY ATTENDANCE SHORTAGE & CONDONATION NOTICE",
            "Students below 75% face semester-end detention; students between 75%-84.99% require valid medical/OD condonation.",
            "",
        ]
        if not shortage_rows:
            lines.append("No students currently below the configured threshold.")
        else:
            for idx, r in enumerate(shortage_rows[:64], start=1):
                usn = r.get("student_id") or r.get("student_usn") or ""
                name = r.get("student_name") or usn
                pct = (
                    r.get("current_percentage")
                    if r.get("current_percentage") is not None
                    else (r.get("percentage") or r.get("attendance_percentage") or r.get("overall_percentage") or 0)
                )
                att = r.get("attended") or r.get("total_attended") or 0
                cond = r.get("conducted") or r.get("total_conducted") or 0
                needed = (
                    r.get("consecutive_needed")
                    if r.get("consecutive_needed") is not None
                    else (
                        r.get("consecutive_needed_to_reach_target")
                        or r.get("classes_needed_to_reach_75")
                        or r.get("deficit_classes")
                        or 0
                    )
                )
                lines.append(
                    f"{idx:02d}. {usn} | {name} | {att}/{cond} ({pct}%) | Classes needed for target %: {needed}"
                )
        lines.extend([
            "",
            "Approved By:",
            "Prof. Sandhya R (Class Teacher)          Dr. Sunil C (HOD, Dept. of CSE (AI & ML))",
        ])
        return title, "\n".join(lines)

    def _build_condonation_petition_text(
        self,
        *,
        student_usn: str,
        student_name: str,
        overall_pct: float,
        attended: int,
        conducted: int,
        reason: str,
        evidence_reference: str | None = None,
    ) -> tuple[str, str]:
        date_str = datetime.now().strftime("%d %b %Y")
        title = f"MIT Thandavapura - VTU Condonation Petition ({student_usn})"
        lines = [
            "MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA",
            "Department of CSE (Artificial Intelligence & Machine Learning)",
            "VTU 2022 SCHEME - ATTENDANCE CONDONATION PETITION",
            f"Generated On: {date_str}",
            "",
            f"Student Name : {student_name}",
            f"USN          : {student_usn}",
            "Semester/Sec : 5th Semester, Section A",
            f"Attendance   : {attended} / {conducted} classes ({overall_pct:.1f}%)",
            f"Reason       : {reason}",
            f"Evidence Ref : {evidence_reference or 'Attached Gmail / Dispute Record'}",
            "",
            "Recommendation Note:",
            "Submitted for 1-click Faculty / HOD review. Official records update only after faculty authorization.",
            "",
            "Class Teacher: Prof. Sandhya R          HOD: Dr. Sunil C",
        ]
        return title, "\n".join(lines)

    def generate_vtu_doc(
        self,
        *,
        doc_type: str = "shortage_warning_notice",
        student_usn: str | None = None,
        student_name: str | None = None,
        course_code: str | None = None,
        assessment_period: str = "1st IA",
        shortage_rows: list[dict[str, Any]] | None = None,
        overall_pct: float = 0.0,
        attended: int = 0,
        conducted: int = 0,
        reason: str = "Medical / Academic On-Duty Condonation Review",
        evidence_reference: str | None = None,
        share_anyone_role: str | None = None,
    ) -> dict[str, Any]:
        """Creates a formatted Google Doc when OAuth Documents scope is active, or clean local doc fallback."""
        norm_type = (doc_type or "shortage_warning_notice").strip().lower()
        if "petition" in norm_type or "condonation" in norm_type:
            title, body_text = self._build_condonation_petition_text(
                student_usn=(student_usn or "4MN24CI014").upper(),
                student_name=student_name or student_usn or "Student",
                overall_pct=overall_pct,
                attended=attended,
                conducted=conducted,
                reason=reason,
                evidence_reference=evidence_reference,
            )
        else:
            title, body_text = self._build_shortage_notice_text(
                course_code=course_code,
                assessment_period=assessment_period,
                shortage_rows=shortage_rows or [],
            )

        has_docs_scope = bool(
            self.creds and any("documents" in s or "drive" in s for s in (self.creds.scopes or []))
        )
        if has_docs_scope and self.creds:
            try:
                docs_service = build("docs", "v1", credentials=self.creds)
                doc = docs_service.documents().create(body={"title": title}).execute()
                doc_id = doc["documentId"]
                docs_service.documents().batchUpdate(
                    documentId=doc_id,
                    body={
                        "requests": [
                            {"insertText": {"location": {"index": 1}, "text": body_text}}
                        ]
                    },
                ).execute()
                sharing = None
                if share_anyone_role:
                    from app.services.hermes.google.drive_sharing import share_drive_file
                    sharing = share_drive_file(self.creds, doc_id, role=share_anyone_role, share_type="anyone")
                res = {
                    "status": "SUCCESS",
                    "source": "GOOGLE_DOCS_API_V1",
                    "doc_type": norm_type,
                    "document_id": doc_id,
                    "document_url": f"https://docs.google.com/document/d/{doc_id}/edit",
                    "title": title,
                    "created_at_utc": datetime.now(UTC).isoformat(),
                }
                if sharing:
                    res["sharing"] = sharing
                return res
            except Exception as exc:
                logger.warning("Google Docs API fallback triggered: %s", exc)

        # Clean local document fallback (TXT + PDF)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        slug = (student_usn or course_code or norm_type).replace(" ", "_")
        txt_path = self.reports_dir / f"VTU_{norm_type}_{slug}_{ts}.txt"
        txt_path.write_text(body_text, encoding="utf-8")
        return {
            "status": "SUCCESS",
            "source": "LOCAL_COMPLIANCE_DOC",
            "doc_type": norm_type,
            "document_id": txt_path.stem,
            "file_path": str(txt_path),
            "title": title,
            "created_at_utc": datetime.now(UTC).isoformat(),
        }

    def create_custom_doc(
        self,
        *,
        title: str,
        content: str,
        share_anyone_role: str | None = None,
        share_with_email: str | None = None,
    ) -> dict[str, Any]:
        """Creates any custom Google Doc (circular, minutes, lab manual, notice) via Docs API v1."""
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Google Docs creation.")
        docs_service = build("docs", "v1", credentials=self.creds)
        doc = docs_service.documents().create(body={"title": title.strip() or "MIT Thandavapura Document"}).execute()
        doc_id = doc["documentId"]
        if content:
            docs_service.documents().batchUpdate(
                documentId=doc_id,
                body={"requests": [{"insertText": {"location": {"index": 1}, "text": content}}]},
            ).execute()
        from app.services.hermes.google.drive_sharing import share_drive_file

        sharing = None
        if share_with_email:
            sharing = share_drive_file(self.creds, doc_id, role=share_anyone_role or "writer", share_type="user", email_address=share_with_email)
        elif share_anyone_role:
            sharing = share_drive_file(self.creds, doc_id, role=share_anyone_role, share_type="anyone")

        res: dict[str, Any] = {
            "status": "SUCCESS",
            "document_id": doc_id,
            "document_url": f"https://docs.google.com/document/d/{doc_id}/edit",
            "title": doc.get("title", title),
            "created_at_utc": datetime.now(UTC).isoformat(),
        }
        if sharing:
            res["sharing"] = sharing
        return res

    def read_workspace_file(
        self,
        *,
        service: str,
        file_id: str,
        range_a1: str = "A1:Z100",
    ) -> dict[str, Any]:
        """Reads structured text/element IDs from Google Docs, Slides, or Sheets before editing."""
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Google Workspace read.")
        from app.services.hermes.google.drive_sharing import extract_drive_file_id

        clean_id = extract_drive_file_id(file_id)
        svc_norm = (service or "").strip().lower()
        if svc_norm in ("sheet", "sheets", "spreadsheet", "spreadsheets"):
            from app.services.hermes.google.historical_sheets_exporter import HistoricalSheetsExporter
            return HistoricalSheetsExporter(creds=self.creds).read_sheet_values(clean_id, range_a1=range_a1)

        if svc_norm in ("doc", "docs", "document", "documents"):
            docs_service = build("docs", "v1", credentials=self.creds)
            doc = docs_service.documents().get(documentId=clean_id).execute()
            chunks: list[dict[str, Any]] = []
            full_text_parts: list[str] = []
            for elem in (doc.get("body") or {}).get("content", []):
                para = elem.get("paragraph")
                if not para:
                    continue
                txt = "".join(pe.get("textRun", {}).get("content", "") for pe in para.get("elements", []))
                if txt.strip():
                    full_text_parts.append(txt)
                    chunks.append({
                        "start_index": elem.get("startIndex"),
                        "end_index": elem.get("endIndex"),
                        "style": (para.get("paragraphStyle") or {}).get("namedStyleType"),
                        "text": txt.rstrip("\n"),
                    })
            return {
                "status": "SUCCESS",
                "service": "docs",
                "file_id": clean_id,
                "url": f"https://docs.google.com/document/d/{clean_id}/edit",
                "title": doc.get("title"),
                "revision_id": doc.get("revisionId"),
                "text": "".join(full_text_parts),
                "paragraphs": chunks[:80],
            }

        if svc_norm in ("slide", "slides", "presentation", "presentations"):
            slides_service = build("slides", "v1", credentials=self.creds)
            pres = slides_service.presentations().get(presentationId=clean_id).execute()
            slides_out: list[dict[str, Any]] = []
            for idx, sl in enumerate(pres.get("slides", []), start=1):
                el_summaries: list[dict[str, Any]] = []
                for pe in sl.get("pageElements", []):
                    shape = pe.get("shape") or {}
                    txt_elems = (shape.get("text") or {}).get("textElements", [])
                    txt = "".join((te.get("textRun") or {}).get("content", "") for te in txt_elems).strip()
                    el_summaries.append({
                        "object_id": pe.get("objectId"),
                        "type": "shape" if "shape" in pe else ("table" if "table" in pe else "element"),
                        "text": txt[:300],
                    })
                slides_out.append({
                    "slide_number": idx,
                    "object_id": sl.get("objectId"),
                    "elements": el_summaries,
                })
            return {
                "status": "SUCCESS",
                "service": "slides",
                "file_id": clean_id,
                "url": f"https://docs.google.com/presentation/d/{clean_id}/edit",
                "title": pres.get("title"),
                "slide_count": len(slides_out),
                "slides": slides_out,
            }

        raise ValueError(f"Unsupported Google Workspace service '{service}'. Use 'docs', 'slides', or 'sheets'.")
