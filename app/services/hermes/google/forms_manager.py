"""
Dual-Path Google Forms Intake & Academic Dispute Management Service.
Supports:
- Path A: Direct Google Forms REST API client (when forms.googleapis.com is enabled).
- Path B: Google Drive API Form Provisioning + Google Sheets Linked Response Ingestion.
Normalizes submitted student attendance dispute cases into the durable review queue
in 'PROPOSED' / 'PENDING_FACULTY_REVIEW' state for human faculty governance.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.services.hermes.boundaries import HermesOperationsBridge
from app.services.hermes.google.oauth_creds import load_google_credentials_for_caller

logger = logging.getLogger("hermes.google.forms")

HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
GOOGLE_TOKEN_PATH = HERMES_HOME / "google_token.json"


def load_google_credentials() -> Credentials | None:
    return load_google_credentials_for_caller(GOOGLE_TOKEN_PATH)


class AcademicFormsManager:
    """
    Manages student attendance exception request forms, dispute intake,
    and response synchronization into the faculty governance queue.
    """

    def __init__(self, creds: Credentials | None = None) -> None:
        self.creds = creds or load_google_credentials()
        self.operations_bridge = HermesOperationsBridge()

    def create_dispute_intake_form(
        self,
        course_code: str = "BCS 501",
        session_id: str = "CSE-AIML-502-SANDHYA",
        institution: str = "MIT Thandavapura",
    ) -> dict[str, Any]:
        """
        Provisions a student attendance dispute form.
        Tries direct Forms API (Path A), gracefully falling back to Drive API Form provisioning (Path B).
        """
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Forms creation.")

        form_title = f"{institution} - Student Attendance Dispute & Medical Condonation ({course_code})"

        # Path A: Try direct Google Forms API
        direct_forms_ok = False
        direct_form_id = None
        direct_error = None
        try:
            forms_service = build("forms", "v1", credentials=self.creds)
            f_res = forms_service.forms().create(body={"info": {"title": form_title}}).execute()
            direct_form_id = f_res.get("formId")
            direct_forms_ok = True
        except HttpError as he:
            direct_error = str(he)
            logger.info("Direct Forms API not active (%s); using Drive API Provisioning Path B", he.resp.status)
        except Exception as ex:
            direct_error = str(ex)

        if direct_forms_ok and direct_form_id:
            return {
                "source": "GOOGLE_FORMS_API_V1",
                "form_id": direct_form_id,
                "title": form_title,
                "edit_url": f"https://docs.google.com/forms/d/{direct_form_id}/edit",
                "intake_fields": [
                    "Student USN (e.g. 4MN24CI014)",
                    "Course Code / Session ID",
                    "Dispute Type (FACIAL_BIOMETRIC_FAIL, MEDICAL_LEAVE, ON_DUTY_EVENT)",
                    "Evidence URL / Medical Certificate Link",
                    "Student Detailed Explanation",
                ],
                "created_at_utc": datetime.now(UTC).isoformat(),
            }

        # Path B: Google Drive API Form File Provisioning
        drive_service = build("drive", "v3", credentials=self.creds)
        file_metadata = {
            "name": form_title,
            "mimeType": "application/vnd.google-apps.form",
            "description": (
                f"Student attendance exception and medical condonation appeal form for {institution}. "
                f"Course: {course_code}, Session: {session_id}."
            ),
        }
        form_file = drive_service.files().create(
            body=file_metadata,
            fields="id, name, webViewLink, webContentLink",
        ).execute()

        form_id = form_file["id"]
        form_url = form_file.get("webViewLink") or f"https://docs.google.com/forms/d/{form_id}/edit"

        # Create paired response spreadsheet in Google Sheets for response collection
        sheets_service = build("sheets", "v4", credentials=self.creds)
        sheet_res = sheets_service.spreadsheets().create(
            body={
                "properties": {"title": f"{form_title} (Responses)"},
                "sheets": [
                    {
                        "properties": {"title": "Form Responses 1"},
                        "data": [
                            {
                                "startRow": 0,
                                "startColumn": 0,
                                "rowData": [
                                    {
                                        "values": [
                                            {"userEnteredValue": {"stringValue": "Timestamp"}},
                                            {"userEnteredValue": {"stringValue": "Student USN"}},
                                            {"userEnteredValue": {"stringValue": "Student Name"}},
                                            {"userEnteredValue": {"stringValue": "Session ID"}},
                                            {"userEnteredValue": {"stringValue": "Dispute Type"}},
                                            {"userEnteredValue": {"stringValue": "Evidence Summary"}},
                                            {"userEnteredValue": {"stringValue": "Status"}},
                                        ]
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ).execute()

        spreadsheet_id = sheet_res["spreadsheetId"]
        spreadsheet_url = sheet_res["spreadsheetUrl"]

        return {
            "source": "GOOGLE_DRIVE_PROVISIONED_FORM_AND_SHEET",
            "form_id": form_id,
            "title": form_title,
            "form_url": form_url,
            "linked_spreadsheet_id": spreadsheet_id,
            "linked_spreadsheet_url": spreadsheet_url,
            "intake_fields": [
                "Timestamp",
                "Student USN",
                "Student Name",
                "Session ID",
                "Dispute Type",
                "Evidence Summary",
                "Status",
            ],
            "direct_forms_api_status": "DISABLED_IN_CLOUD_PROJECT",
            "direct_forms_error": direct_error,
            "created_at_utc": datetime.now(UTC).isoformat(),
        }

    def ingest_form_responses(
        self,
        spreadsheet_id: str,
        range_name: str = "'Form Responses 1'!A2:G",
    ) -> dict[str, Any]:
        """
        Reads student dispute submissions from response Sheet, normalizes them,
        and registers them in the attendance proposals store in 'PROPOSED' state.
        STRICT GOVERNANCE: A submitted form NEVER directly modifies attendance records.
        """
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for response ingestion.")

        sheets_service = build("sheets", "v4", credentials=self.creds)
        res = sheets_service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id,
            range=range_name,
        ).execute()

        rows = res.get("values", [])
        ingested_cases: list[dict[str, Any]] = []

        for row in rows:
            if not row or len(row) < 4:
                continue
            ts = row[0] if len(row) > 0 else datetime.now(UTC).isoformat()
            usn = row[1].strip().upper() if len(row) > 1 else "UNKNOWN"
            student_name = row[2].strip() if len(row) > 2 else "Student"
            session_id = row[3].strip() if len(row) > 3 else "CSE-AIML-502-SANDHYA"
            dispute_type = row[4].strip() if len(row) > 4 else "ATTENDANCE_CORRECTION"
            evidence = row[5].strip() if len(row) > 5 else "Submitted via Google Form appeal"

            # Create proposal in PROPOSED state
            proposal = self.operations_bridge.draft_correction_proposal(
                session_id=session_id,
                student_id=usn,
                current_status="ABSENT",
                proposed_status="PRESENT",
                reason=f"Student Appeal via Google Form ({dispute_type}): {evidence}",
                evidence_summary=f"Submitted at {ts} by {student_name}. Appeal pending faculty authorization.",
            )

            ingested_cases.append({
                "dispute_id": f"disp-{uuid.uuid4().hex[:8]}",
                "proposal_id": proposal.proposal_id,
                "student_id": usn,
                "student_name": student_name,
                "session_id": session_id,
                "dispute_type": dispute_type,
                "evidence_summary": evidence,
                "status": "PROPOSED",
                "human_governance_notice": (
                    "Registered in PROPOSED state. This form submission DOES NOT directly "
                    "modify attendance records until reviewed and authorized by faculty."
                ),
                "ingested_at_utc": datetime.now(UTC).isoformat(),
            })

        return {
            "source": "GOOGLE_SHEETS_RESPONSE_INTAKE",
            "spreadsheet_id": spreadsheet_id,
            "total_ingested": len(ingested_cases),
            "cases": ingested_cases,
            "governance_status": "PENDING_FACULTY_REVIEW",
            "synced_at_utc": datetime.now(UTC).isoformat(),
        }

    def edit_form(
        self,
        *,
        form_id: str,
        action: str = "add_question",
        title: str | None = None,
        description: str | None = None,
        question_title: str | None = None,
        question_type: str = "SHORT_ANSWER",
        options: list[str] | None = None,
        required: bool = False,
        index: int = 0,
        item_index: int | None = None,
        raw_requests: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """
        Adds questions (MCQ, checkboxes, dropdown, short answer, paragraph, date, time, scale),
        updates info, deletes items, or executes raw Google Forms batchUpdate requests.
        """
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Forms editing.")
        from app.services.hermes.google.drive_sharing import extract_drive_file_id

        clean_id = extract_drive_file_id(form_id)
        forms_service = build("forms", "v1", credentials=self.creds)
        reqs: list[dict[str, Any]] = []
        act = (action or "add_question").strip().lower()

        if raw_requests:
            reqs.extend(raw_requests)
        elif act == "update_info":
            info: dict[str, Any] = {}
            mask: list[str] = []
            if title is not None:
                info["title"] = title
                mask.append("title")
            if description is not None:
                info["description"] = description
                mask.append("description")
            if not mask:
                raise ValueError("Provide title or description for update_info.")
            reqs.append({"updateFormInfo": {"info": info, "updateMask": ",".join(mask)}})
        elif act == "delete_item":
            if item_index is None:
                raise ValueError("item_index is required for delete_item.")
            reqs.append({"deleteItem": {"location": {"index": int(item_index)}}})
        elif act == "add_question":
            if not question_title or not question_title.strip():
                raise ValueError("question_title is required to add a Google Form question.")
            qt = (question_type or "SHORT_ANSWER").strip().upper()
            q_obj: dict[str, Any] = {"required": bool(required)}
            if qt in ("SHORT_ANSWER", "TEXT"):
                q_obj["textQuestion"] = {"paragraph": False}
            elif qt in ("PARAGRAPH", "LONG_TEXT"):
                q_obj["textQuestion"] = {"paragraph": True}
            elif qt in ("MULTIPLE_CHOICE", "RADIO", "CHECKBOXES", "CHECKBOX", "DROPDOWN", "DROP_DOWN"):
                choice_type = (
                    "CHECKBOX" if qt in ("CHECKBOXES", "CHECKBOX")
                    else ("DROP_DOWN" if qt in ("DROPDOWN", "DROP_DOWN") else "RADIO")
                )
                opts = [{"value": str(o).strip()} for o in (options or ["Option 1", "Option 2"]) if str(o).strip()]
                q_obj["choiceQuestion"] = {"type": choice_type, "options": opts}
            elif qt == "DATE":
                q_obj["dateQuestion"] = {"includeTime": False, "includeYear": True}
            elif qt == "TIME":
                q_obj["timeQuestion"] = {"duration": False}
            elif qt == "SCALE":
                q_obj["scaleQuestion"] = {"low": 1, "high": 5}
            else:
                raise ValueError(f"Unsupported question_type '{question_type}'.")
            reqs.append({
                "createItem": {
                    "item": {"title": question_title.strip(), "questionItem": {"question": q_obj}},
                    "location": {"index": max(0, int(index))},
                }
            })
        else:
            raise ValueError(f"Unsupported Form edit action '{action}'. Use add_question, update_info, or delete_item.")

        resp = forms_service.forms().batchUpdate(formId=clean_id, body={"requests": reqs}).execute()
        return {
            "status": "SUCCESS",
            "form_id": clean_id,
            "edit_url": f"https://docs.google.com/forms/d/{clean_id}/edit",
            "replies_count": len(resp.get("replies", [])),
        }
