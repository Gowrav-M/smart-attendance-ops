"""
Shared Google Drive v3 sharing & permissions helper for Smart Attendance.
Used across Sheets, Docs, Slides, Forms, and the share_google_workspace_file MCP tool.
"""

from __future__ import annotations

import logging
from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

logger = logging.getLogger("hermes.google.drive_sharing")

_ROLE_ALIASES = {
    "edit": "writer",
    "editor": "writer",
    "write": "writer",
    "writer": "writer",
    "view": "reader",
    "viewer": "reader",
    "read": "reader",
    "reader": "reader",
    "comment": "commenter",
    "commenter": "commenter",
}


def normalize_drive_role(role: str | None, default: str = "writer") -> str:
    """Normalizes friendly role aliases ('edit', 'view', 'comment') to Drive API roles."""
    if not role:
        return default
    cleaned = role.strip().lower()
    if cleaned in _ROLE_ALIASES:
        return _ROLE_ALIASES[cleaned]
    raise ValueError(f"Unsupported Drive permission role '{role}'. Use 'writer' (edit), 'reader' (view), or 'commenter'.")


def extract_drive_file_id(file_id_or_url: str) -> str:
    """Extracts a Google Drive / Docs / Sheets / Slides file ID from a raw ID or full URL."""
    val = (file_id_or_url or "").strip()
    if "/d/" in val:
        part = val.split("/d/", 1)[1]
        return part.split("/", 1)[0].split("?", 1)[0]
    if "id=" in val:
        part = val.split("id=", 1)[1]
        return part.split("&", 1)[0]
    return val


def share_drive_file(
    creds: Credentials | None,
    file_id: str,
    *,
    role: str = "writer",
    share_type: str = "anyone",
    email_address: str | None = None,
    drive_service: Any | None = None,
) -> dict[str, Any]:
    """
    Grants Google Drive sharing permissions on an existing spreadsheet, doc, slide deck, or file.
    Supports `share_type='anyone'` ("anyone with the link can edit/view") and `share_type='user'`.
    """
    if not drive_service:
        if not creds:
            raise RuntimeError("Google OAuth token not found for Drive sharing.")
        drive_service = build("drive", "v3", credentials=creds)

    clean_file_id = extract_drive_file_id(file_id)
    if not clean_file_id:
        raise ValueError("A valid Google Drive file_id or URL is required.")

    norm_role = normalize_drive_role(role)
    norm_type = (share_type or "anyone").strip().lower()
    if norm_type not in ("anyone", "user", "group", "domain"):
        raise ValueError(f"Unsupported share_type '{share_type}'. Use 'anyone' or 'user'.")

    perm_body: dict[str, Any] = {
        "type": norm_type,
        "role": norm_role,
    }
    create_kwargs: dict[str, Any] = {
        "fileId": clean_file_id,
        "body": perm_body,
        "fields": "id,type,role",
    }

    if norm_type in ("user", "group"):
        if not email_address or "@" not in email_address:
            raise ValueError("email_address is required when share_type is 'user' or 'group'.")
        perm_body["emailAddress"] = email_address.strip()
        create_kwargs["sendNotificationEmail"] = False

    perm_res = drive_service.permissions().create(**create_kwargs).execute()
    meta_res = drive_service.files().get(
        fileId=clean_file_id,
        fields="id,name,mimeType,webViewLink",
    ).execute()

    human_role = {
        "writer": "can edit",
        "reader": "can view",
        "commenter": "can comment",
    }.get(norm_role, norm_role)
    audience = "Anyone with the link" if norm_type == "anyone" else (email_address or norm_type)

    return {
        "status": "SHARED",
        "file_id": clean_file_id,
        "file_name": meta_res.get("name"),
        "mime_type": meta_res.get("mimeType"),
        "web_view_link": meta_res.get("webViewLink"),
        "permission_id": perm_res.get("id"),
        "share_type": norm_type,
        "role": norm_role,
        "access_summary": f"{audience} {human_role}",
    }


def manage_drive_file(
    creds: Credentials | None,
    *,
    action: str,
    file_id: str | None = None,
    query: str | None = None,
    name: str | None = None,
    folder_id: str | None = None,
    parent_id: str | None = None,
    mime_type: str | None = None,
    max_results: int = 25,
    drive_service: Any | None = None,
) -> dict[str, Any]:
    """
    Full Google Drive v3 manager supporting search/list, folder creation, rename, move, copy, and trash.
    """
    if not drive_service:
        if not creds:
            raise RuntimeError("Google OAuth token not found for Drive operations.")
        drive_service = build("drive", "v3", credentials=creds)

    act = (action or "").strip().lower()
    if act in ("list", "search"):
        clauses = ["trashed = false"]
        if query and query.strip():
            esc_q = query.strip().replace("'", "\\'")
            clauses.append(f"name contains '{esc_q}'")
        if folder_id:
            clean_fid = extract_drive_file_id(folder_id)
            clauses.append(f"'{clean_fid}' in parents")
        if mime_type:
            esc_m = mime_type.strip().replace("'", "\\'")
            clauses.append(f"mimeType = '{esc_m}'")
        res = drive_service.files().list(
            q=" and ".join(clauses),
            pageSize=max(1, min(int(max_results or 25), 100)),
            fields="files(id,name,mimeType,webViewLink,modifiedTime,parents)",
            orderBy="modifiedTime desc",
        ).execute()
        files = res.get("files", [])
        return {
            "status": "SUCCESS",
            "action": "search",
            "count": len(files),
            "files": [
                {
                    "file_id": f.get("id"),
                    "name": f.get("name"),
                    "mime_type": f.get("mimeType"),
                    "url": f.get("webViewLink"),
                    "modified_time": f.get("modifiedTime"),
                    "parents": f.get("parents", []),
                }
                for f in files
            ],
        }

    if act == "create_folder":
        if not name or not name.strip():
            raise ValueError("Folder 'name' is required for create_folder.")
        body: dict[str, Any] = {
            "name": name.strip(),
            "mimeType": "application/vnd.google-apps.folder",
        }
        if parent_id or folder_id:
            body["parents"] = [extract_drive_file_id(parent_id or folder_id or "")]
        created = drive_service.files().create(
            body=body,
            fields="id,name,mimeType,webViewLink,parents",
        ).execute()
        return {
            "status": "SUCCESS",
            "action": "create_folder",
            "file_id": created.get("id"),
            "name": created.get("name"),
            "url": created.get("webViewLink"),
            "parents": created.get("parents", []),
        }

    clean_id = extract_drive_file_id(file_id or "")
    if not clean_id:
        raise ValueError(f"A valid file_id or URL is required for Drive action '{act}'.")

    if act == "rename":
        if not name or not name.strip():
            raise ValueError("A non-empty 'name' is required to rename a Drive file.")
        upd = drive_service.files().update(
            fileId=clean_id,
            body={"name": name.strip()},
            fields="id,name,mimeType,webViewLink",
        ).execute()
        return {"status": "SUCCESS", "action": "rename", "file_id": upd.get("id"), "name": upd.get("name"), "url": upd.get("webViewLink")}

    if act == "move":
        target_parent = extract_drive_file_id(folder_id or parent_id or "")
        if not target_parent:
            raise ValueError("Target folder_id is required to move a Drive file.")
        cur = drive_service.files().get(fileId=clean_id, fields="parents").execute()
        prev_parents = ",".join(cur.get("parents", []))
        upd = drive_service.files().update(
            fileId=clean_id,
            addParents=target_parent,
            removeParents=prev_parents,
            fields="id,name,parents,webViewLink",
        ).execute()
        return {"status": "SUCCESS", "action": "move", "file_id": upd.get("id"), "name": upd.get("name"), "parents": upd.get("parents", []), "url": upd.get("webViewLink")}

    if act == "copy":
        copy_body: dict[str, Any] = {}
        if name and name.strip():
            copy_body["name"] = name.strip()
        if folder_id or parent_id:
            copy_body["parents"] = [extract_drive_file_id(folder_id or parent_id or "")]
        copied = drive_service.files().copy(
            fileId=clean_id,
            body=copy_body,
            fields="id,name,mimeType,webViewLink,parents",
        ).execute()
        return {"status": "SUCCESS", "action": "copy", "file_id": copied.get("id"), "name": copied.get("name"), "url": copied.get("webViewLink")}

    if act in ("trash", "delete"):
        upd = drive_service.files().update(
            fileId=clean_id,
            body={"trashed": True},
            fields="id,name,trashed",
        ).execute()
        return {"status": "SUCCESS", "action": "trash", "file_id": upd.get("id"), "name": upd.get("name"), "trashed": upd.get("trashed", True)}

    raise ValueError(f"Unsupported Drive action '{action}'. Use search, create_folder, rename, move, copy, or trash.")
