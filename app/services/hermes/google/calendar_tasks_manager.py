"""
Google Calendar Academic Scheduling & Tasks Automation Manager.
Coordinates:
- Google Calendar (Active OAuth Scope: https://www.googleapis.com/auth/calendar):
  Proposes tentative academic recovery lecture sessions, checks timetable availability,
  and schedules makeup sessions with faculty review.
- Google Tasks (Pending OAuth Scope: https://www.googleapis.com/auth/tasks):
  Creates faculty follow-up tasks for attendance shortages, medical condonation reviews,
  and provides an internal queue fallback when tasks scope is pending.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.services.hermes.google.oauth_creds import load_google_credentials_for_caller

logger = logging.getLogger("hermes.google.calendar_tasks")

HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
GOOGLE_TOKEN_PATH = HERMES_HOME / "google_token.json"


def load_google_credentials() -> Credentials | None:
    return load_google_credentials_for_caller(GOOGLE_TOKEN_PATH)


class AcademicScheduleManager:
    """Manages academic recovery sessions and timetable calendar synchronization."""

    def __init__(self, creds: Credentials | None = None) -> None:
        self.creds = creds or load_google_credentials()

    def list_upcoming_events(self, max_results: int = 5) -> dict[str, Any]:
        """Lists events from primary calendar."""
        if not self.creds:
            return {"status": "UNAUTHENTICATED", "events": []}

        try:
            cal_service = build("calendar", "v3", credentials=self.creds)
            now_iso = datetime.now(UTC).isoformat()
            res = cal_service.events().list(
                calendarId="primary",
                timeMin=now_iso,
                maxResults=max_results,
                singleEvents=True,
                orderBy="startTime",
            ).execute()

            events = res.get("items", [])
            return {
                "status": "SUCCESS",
                "total_events": len(events),
                "events": [
                    {
                        "event_id": e.get("id"),
                        "summary": e.get("summary", "Untitled"),
                        "start": e.get("start", {}).get("dateTime") or e.get("start", {}).get("date"),
                        "end": e.get("end", {}).get("dateTime") or e.get("end", {}).get("date"),
                        "location": e.get("location", "N/A"),
                        "status": e.get("status"),
                    }
                    for e in events
                ],
            }
        except Exception as exc:
            return {"status": "ERROR", "error": str(exc), "events": []}

    def schedule_recovery_lecture(
        self,
        course_code: str = "BCS 501",
        topic: str = "Software Engineering Architecture & Testing Recovery",
        days_ahead: int = 2,
        classroom: str = "CSE(AI&ML) - 502",
        faculty_email: str = "sandhya.r@mitthandavapura.edu.in",
    ) -> dict[str, Any]:
        """
        Creates a tentative Google Calendar event proposing an academic recovery lecture.
        Event is marked status='tentative' so faculty can confirm before finalizing.
        """
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Calendar scheduling.")

        cal_service = build("calendar", "v3", credentials=self.creds)

        start_time = datetime.now(UTC) + timedelta(days=days_ahead)
        start_time = start_time.replace(hour=10, minute=30, second=0, microsecond=0)
        end_time = start_time + timedelta(hours=1)

        event_body = {
            "summary": f"[MIT Thandavapura] Academic Recovery Lecture: {course_code}",
            "location": f"Classroom {classroom}, Maharaja Institute of Technology Thandavapura",
            "description": (
                f"Proposed attendance recovery lecture for course {course_code} ({topic}).\n"
                f"Intended for students below 75% VTU condonation threshold to recover examination eligibility.\n"
                f"Faculty in charge: {faculty_email}\n"
                f"Coordinated via Smart Attendance Hermes Agent."
            ),
            "start": {"dateTime": start_time.isoformat()},
            "end": {"dateTime": end_time.isoformat()},
            "status": "tentative",
            "attendees": [{"email": faculty_email}],
        }

        created_event = cal_service.events().insert(
            calendarId="primary",
            body=event_body,
        ).execute()

        event_id = created_event["id"]
        event_link = created_event.get("htmlLink")

        logger.info("Created tentative recovery calendar event: %s", event_id)

        return {
            "status": "TENTATIVE_PROPOSED",
            "event_id": event_id,
            "event_link": event_link,
            "summary": created_event.get("summary"),
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "classroom": classroom,
            "course_code": course_code,
            "topic": topic,
            "human_governance_notice": (
                "Created with status='tentative'. This session does not lock academic records "
                "until faculty accepts the calendar invitation."
            ),
            "created_at_utc": datetime.now(UTC).isoformat(),
        }

    def manage_event(
        self,
        *,
        action: str,
        event_id: str | None = None,
        title: str | None = None,
        start_iso: str | None = None,
        end_iso: str | None = None,
        description: str | None = None,
        location: str | None = None,
        attendees: list[str] | None = None,
        add_google_meet: bool = False,
        time_min_iso: str | None = None,
        time_max_iso: str | None = None,
        max_results: int = 20,
        calendar_id: str = "primary",
    ) -> dict[str, Any]:
        """
        Full Google Calendar v3 CRUD + Free/Busy + optional Google Meet conference link support.
        """
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Calendar management.")
        cal_service = build("calendar", "v3", credentials=self.creds)
        act = (action or "").strip().lower()

        if act == "list":
            res = cal_service.events().list(
                calendarId=calendar_id,
                timeMin=time_min_iso or datetime.now(UTC).isoformat(),
                timeMax=time_max_iso,
                maxResults=max(1, min(int(max_results or 20), 100)),
                singleEvents=True,
                orderBy="startTime",
            ).execute()
            items = res.get("items", [])
            return {
                "status": "SUCCESS",
                "action": "list",
                "count": len(items),
                "events": [
                    {
                        "event_id": e.get("id"),
                        "summary": e.get("summary"),
                        "start": (e.get("start") or {}).get("dateTime") or (e.get("start") or {}).get("date"),
                        "end": (e.get("end") or {}).get("dateTime") or (e.get("end") or {}).get("date"),
                        "location": e.get("location"),
                        "meet_link": e.get("hangoutLink"),
                        "html_link": e.get("htmlLink"),
                        "status": e.get("status"),
                    }
                    for e in items
                ],
            }

        if act == "freebusy":
            t_min = time_min_iso or datetime.now(UTC).isoformat()
            t_max = time_max_iso or (datetime.now(UTC) + timedelta(days=7)).isoformat()
            fb = cal_service.freebusy().query(
                body={"timeMin": t_min, "timeMax": t_max, "items": [{"id": calendar_id}]}
            ).execute()
            return {
                "status": "SUCCESS",
                "action": "freebusy",
                "time_min": t_min,
                "time_max": t_max,
                "busy": ((fb.get("calendars") or {}).get(calendar_id) or {}).get("busy", []),
            }

        if act == "create":
            if not title or not start_iso or not end_iso:
                raise ValueError("Calendar create requires title, start_iso, and end_iso.")
            body: dict[str, Any] = {
                "summary": title.strip(),
                "start": {"dateTime": start_iso, "timeZone": "Asia/Kolkata"},
                "end": {"dateTime": end_iso, "timeZone": "Asia/Kolkata"},
            }
            if description is not None:
                body["description"] = description
            if location is not None:
                body["location"] = location
            if attendees:
                body["attendees"] = [{"email": str(a).strip()} for a in attendees if "@" in str(a)]
            kwargs: dict[str, Any] = {"calendarId": calendar_id, "body": body}
            if add_google_meet:
                body["conferenceData"] = {
                    "createRequest": {
                        "requestId": f"meet-{uuid.uuid4().hex[:10]}",
                        "conferenceSolutionKey": {"type": "hangoutsMeet"},
                    }
                }
                kwargs["conferenceDataVersion"] = 1
            created = cal_service.events().insert(**kwargs).execute()
            return {
                "status": "SUCCESS",
                "action": "create",
                "event_id": created.get("id"),
                "summary": created.get("summary"),
                "html_link": created.get("htmlLink"),
                "meet_link": created.get("hangoutLink"),
                "start": created.get("start"),
                "end": created.get("end"),
            }

        if act == "update":
            if not event_id:
                raise ValueError("event_id is required for Calendar update.")
            patch: dict[str, Any] = {}
            if title is not None:
                patch["summary"] = title
            if description is not None:
                patch["description"] = description
            if location is not None:
                patch["location"] = location
            if start_iso is not None:
                patch["start"] = {"dateTime": start_iso, "timeZone": "Asia/Kolkata"}
            if end_iso is not None:
                patch["end"] = {"dateTime": end_iso, "timeZone": "Asia/Kolkata"}
            if attendees is not None:
                patch["attendees"] = [{"email": str(a).strip()} for a in attendees if "@" in str(a)]
            updated = cal_service.events().patch(calendarId=calendar_id, eventId=event_id, body=patch).execute()
            return {
                "status": "SUCCESS",
                "action": "update",
                "event_id": updated.get("id"),
                "summary": updated.get("summary"),
                "html_link": updated.get("htmlLink"),
            }

        if act in ("delete", "cancel"):
            if not event_id:
                raise ValueError("event_id is required for Calendar delete.")
            cal_service.events().delete(calendarId=calendar_id, eventId=event_id).execute()
            return {"status": "SUCCESS", "action": "delete", "event_id": event_id}

        raise ValueError(f"Unsupported Calendar action '{action}'. Use create, update, delete, list, or freebusy.")


class AcademicTasksManager:
    """
    Manages faculty follow-up tasks for attendance exceptions and shortage warnings.
    Supports live Google Tasks API when scope is authorized, with local fallback queue.
    """

    LOCAL_TASKS_STORE: list[dict[str, Any]] = []

    def __init__(self, creds: Credentials | None = None) -> None:
        self.creds = creds or load_google_credentials()

    def create_faculty_followup_task(
        self,
        title: str,
        notes: str,
        due_date_iso: str | None = None,
        faculty_email: str = "sandhya.r@mitthandavapura.edu.in",
    ) -> dict[str, Any]:
        """Creates a follow-up task via Google Tasks API or local academic task queue."""
        # Try live Google Tasks API if scope granted
        has_tasks_scope = any("tasks" in s for s in (self.creds.scopes if self.creds else []))

        if has_tasks_scope and self.creds:
            try:
                tasks_service = build("tasks", "v1", credentials=self.creds)
                task_body = {
                    "title": title,
                    "notes": f"{notes}\nAssigned Faculty: {faculty_email}",
                    "due": due_date_iso,
                }
                res = tasks_service.tasks().insert(tasklist="@default", body=task_body).execute()
                return {
                    "source": "GOOGLE_TASKS_API",
                    "status": "CREATED",
                    "task_id": res.get("id"),
                    "title": res.get("title"),
                    "notes": res.get("notes"),
                    "created_at_utc": datetime.now(UTC).isoformat(),
                }
            except Exception as exc:
                logger.info("Google Tasks API call failed (%s); falling back to local task queue", exc)

        # Local Academic Task Queue
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        task_record = {
            "source": "MIT_ACADEMIC_TASK_QUEUE",
            "task_id": task_id,
            "title": title,
            "notes": notes,
            "assigned_to": faculty_email,
            "due_date": due_date_iso or (datetime.now(UTC) + timedelta(days=3)).strftime("%Y-%m-%d"),
            "status": "PENDING_FACULTY_ACTION",
            "required_scope_for_sync": "https://www.googleapis.com/auth/tasks",
            "created_at_utc": datetime.now(UTC).isoformat(),
        }

    def manage_event(
        self,
        *,
        action: str,
        event_id: str | None = None,
        title: str | None = None,
        start_iso: str | None = None,
        end_iso: str | None = None,
        description: str | None = None,
        location: str | None = None,
        attendees: list[str] | None = None,
        add_google_meet: bool = False,
        time_min_iso: str | None = None,
        time_max_iso: str | None = None,
        max_results: int = 20,
        calendar_id: str = "primary",
    ) -> dict[str, Any]:
        """
        Full Google Calendar v3 CRUD + Free/Busy + optional Google Meet conference link support.
        """
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Calendar management.")
        cal_service = build("calendar", "v3", credentials=self.creds)
        act = (action or "").strip().lower()

        if act == "list":
            res = cal_service.events().list(
                calendarId=calendar_id,
                timeMin=time_min_iso or datetime.now(UTC).isoformat(),
                timeMax=time_max_iso,
                maxResults=max(1, min(int(max_results or 20), 100)),
                singleEvents=True,
                orderBy="startTime",
            ).execute()
            items = res.get("items", [])
            return {
                "status": "SUCCESS",
                "action": "list",
                "count": len(items),
                "events": [
                    {
                        "event_id": e.get("id"),
                        "summary": e.get("summary"),
                        "start": (e.get("start") or {}).get("dateTime") or (e.get("start") or {}).get("date"),
                        "end": (e.get("end") or {}).get("dateTime") or (e.get("end") or {}).get("date"),
                        "location": e.get("location"),
                        "meet_link": e.get("hangoutLink"),
                        "html_link": e.get("htmlLink"),
                        "status": e.get("status"),
                    }
                    for e in items
                ],
            }

        if act == "freebusy":
            t_min = time_min_iso or datetime.now(UTC).isoformat()
            t_max = time_max_iso or (datetime.now(UTC) + timedelta(days=7)).isoformat()
            fb = cal_service.freebusy().query(
                body={"timeMin": t_min, "timeMax": t_max, "items": [{"id": calendar_id}]}
            ).execute()
            return {
                "status": "SUCCESS",
                "action": "freebusy",
                "time_min": t_min,
                "time_max": t_max,
                "busy": ((fb.get("calendars") or {}).get(calendar_id) or {}).get("busy", []),
            }

        if act == "create":
            if not title or not start_iso or not end_iso:
                raise ValueError("Calendar create requires title, start_iso, and end_iso.")
            body: dict[str, Any] = {
                "summary": title.strip(),
                "start": {"dateTime": start_iso, "timeZone": "Asia/Kolkata"},
                "end": {"dateTime": end_iso, "timeZone": "Asia/Kolkata"},
            }
            if description is not None:
                body["description"] = description
            if location is not None:
                body["location"] = location
            if attendees:
                body["attendees"] = [{"email": str(a).strip()} for a in attendees if "@" in str(a)]
            kwargs: dict[str, Any] = {"calendarId": calendar_id, "body": body}
            if add_google_meet:
                body["conferenceData"] = {
                    "createRequest": {
                        "requestId": f"meet-{uuid.uuid4().hex[:10]}",
                        "conferenceSolutionKey": {"type": "hangoutsMeet"},
                    }
                }
                kwargs["conferenceDataVersion"] = 1
            created = cal_service.events().insert(**kwargs).execute()
            return {
                "status": "SUCCESS",
                "action": "create",
                "event_id": created.get("id"),
                "summary": created.get("summary"),
                "html_link": created.get("htmlLink"),
                "meet_link": created.get("hangoutLink"),
                "start": created.get("start"),
                "end": created.get("end"),
            }

        if act == "update":
            if not event_id:
                raise ValueError("event_id is required for Calendar update.")
            patch: dict[str, Any] = {}
            if title is not None:
                patch["summary"] = title
            if description is not None:
                patch["description"] = description
            if location is not None:
                patch["location"] = location
            if start_iso is not None:
                patch["start"] = {"dateTime": start_iso, "timeZone": "Asia/Kolkata"}
            if end_iso is not None:
                patch["end"] = {"dateTime": end_iso, "timeZone": "Asia/Kolkata"}
            if attendees is not None:
                patch["attendees"] = [{"email": str(a).strip()} for a in attendees if "@" in str(a)]
            updated = cal_service.events().patch(calendarId=calendar_id, eventId=event_id, body=patch).execute()
            return {
                "status": "SUCCESS",
                "action": "update",
                "event_id": updated.get("id"),
                "summary": updated.get("summary"),
                "html_link": updated.get("htmlLink"),
            }

        if act in ("delete", "cancel"):
            if not event_id:
                raise ValueError("event_id is required for Calendar delete.")
            cal_service.events().delete(calendarId=calendar_id, eventId=event_id).execute()
            return {"status": "SUCCESS", "action": "delete", "event_id": event_id}

        raise ValueError(f"Unsupported Calendar action '{action}'. Use create, update, delete, list, or freebusy.")
        self.LOCAL_TASKS_STORE.append(task_record)

        return task_record
