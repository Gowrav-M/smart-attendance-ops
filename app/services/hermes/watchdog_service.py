"""
Kiosk & Outbox Sync Watchdog Service.

Monitors CS-502 edge hardware heartbeats (Supabase device_registrations),
local SQLite offline queue (data/edge_outbox.db), Edge Gateway (:8000), and
Hermes Local Bridge (:8765), with optional Intelly HTML degradation alerts to
the designated institutional mailbox (ops@institution.example.edu).
"""

from __future__ import annotations

import logging
import os
import sqlite3
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.services.hermes.attendance_query_service import get_operational_client
from app.services.hermes.google.gmail_notifier import DEFAULT_DB_PATH, StudentGmailNotifier

logger = logging.getLogger("hermes.watchdog")
IST = ZoneInfo("Asia/Kolkata")
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTBOX_PATH = PROJECT_ROOT / "data" / "edge_outbox.db"
ALERT_RECIPIENT = os.environ.get("HERMES_ALERT_RECIPIENT", "alerts@institution.example.edu")


def _probe_http(url: str, timeout_s: float = 3.0) -> dict[str, Any]:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return {"reachable": resp.status == 200, "status_code": resp.status, "url": url}
    except urllib.error.HTTPError as exc:
        return {"reachable": False, "status_code": exc.code, "error": str(exc), "url": url}
    except Exception as exc:
        return {"reachable": False, "status_code": None, "error": str(exc), "url": url}


def _inspect_outbox(outbox_path: Path, stale_pending_minutes: int = 15) -> dict[str, Any]:
    if not outbox_path.exists():
        return {
            "exists": False,
            "total": 0,
            "pending": 0,
            "failed": 0,
            "synced": 0,
            "stale_pending": 0,
            "errors": [],
        }

    cutoff_iso = (datetime.now(UTC) - timedelta(minutes=stale_pending_minutes)).isoformat()
    with sqlite3.connect(outbox_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT client_event_id, sync_status, is_synced, retry_count, created_at_utc, last_error FROM edge_outbox"
        ).fetchall()

    pending = 0
    failed = 0
    synced = 0
    stale_pending = 0
    errors: list[dict[str, Any]] = []

    for r in rows:
        status_up = str(r["sync_status"] or "").upper()
        is_synced = bool(r["is_synced"])
        retries = int(r["retry_count"] or 0)
        created_at = str(r["created_at_utc"] or "")
        last_err = r["last_error"]

        if is_synced or status_up == "SYNCED":
            synced += 1
        elif status_up in ("FAILED", "ERROR") or retries >= 3 or last_err:
            failed += 1
            if len(errors) < 5:
                errors.append({
                    "client_event_id": r["client_event_id"],
                    "status": status_up,
                    "retry_count": retries,
                    "last_error": last_err,
                })
        else:
            pending += 1
            if created_at and created_at < cutoff_iso:
                stale_pending += 1

    return {
        "exists": True,
        "total": len(rows),
        "pending": pending,
        "failed": failed,
        "synced": synced,
        "stale_pending": stale_pending,
        "errors": errors,
    }


def _inspect_supabase_devices(mid_session_drop_minutes: int = 120) -> dict[str, Any]:
    client = get_operational_client()
    try:
        res = (
            client.client.table("device_registrations")
            .select("device_id,hardware_uuid,device_type,status,registered_classroom_id,last_heartbeat")
            .limit(20)
            .execute()
        )
        rows = res.data or []
    except Exception as exc:
        return {"connected": False, "devices": [], "dropped_devices": [], "error": str(exc)}

    now_utc = datetime.now(UTC)
    dropped: list[dict[str, Any]] = []
    normalized_devices: list[dict[str, Any]] = []

    for row in rows:
        hb_raw = row.get("last_heartbeat")
        hb_age_min: float | None = None
        if hb_raw:
            try:
                hb_dt = datetime.fromisoformat(str(hb_raw).replace("Z", "+00:00"))
                hb_age_min = round((now_utc - hb_dt).total_seconds() / 60.0, 1)
            except Exception:
                hb_age_min = None

        status_str = str(row.get("status") or "").upper()
        # Flag devices that were recently heartbeating today (>30m gap & <=180m) or suspended unexpectedly
        is_recent_drop = (
            status_str == "ACTIVE"
            and hb_age_min is not None
            and 30.0 < hb_age_min <= float(mid_session_drop_minutes)
        )
        if is_recent_drop or status_str == "SUSPENDED":
            dropped.append({
                "hardware_uuid": row.get("hardware_uuid"),
                "device_type": row.get("device_type"),
                "status": status_str,
                "heartbeat_age_minutes": hb_age_min,
            })

        normalized_devices.append({
            "hardware_uuid": row.get("hardware_uuid"),
            "device_type": row.get("device_type"),
            "status": status_str,
            "last_heartbeat": hb_raw,
            "heartbeat_age_minutes": hb_age_min,
        })

    return {
        "connected": True,
        "devices_count": len(normalized_devices),
        "devices": normalized_devices,
        "dropped_devices": dropped,
    }


def run_kiosk_sync_watchdog(
    send_alert_if_degraded: bool = False,
    alert_recipient: str = ALERT_RECIPIENT,
    db_path: Path = DEFAULT_DB_PATH,
    outbox_path: Path = DEFAULT_OUTBOX_PATH,
) -> dict[str, Any]:
    """
    Runs a live health & sync check across Edge Gateway (:8000), Hermes Bridge (:8765),
    SQLite edge_outbox.db, and Supabase device_registrations.
    """
    gateway_health = _probe_http(os.environ.get("EDGE_GATEWAY_HEALTH_URL", "http://127.0.0.1:8000/docs"))
    bridge_health = _probe_http(os.environ.get("HERMES_BRIDGE_HEALTH_URL", "http://127.0.0.1:8765/api/bridge/status"))
    outbox = _inspect_outbox(outbox_path)
    devices = _inspect_supabase_devices()

    issues: list[str] = []
    if not gateway_health["reachable"]:
        issues.append(f"Edge Gateway (:8000) unreachable ({gateway_health.get('error') or gateway_health.get('status_code')})")
    if not bridge_health["reachable"]:
        issues.append(f"Hermes Local Bridge (:8765) unreachable ({bridge_health.get('error') or bridge_health.get('status_code')})")
    if outbox["failed"] > 0:
        issues.append(f"{outbox['failed']} failed event(s) in data/edge_outbox.db")
    if outbox["stale_pending"] > 0:
        issues.append(f"{outbox['stale_pending']} stale unsynced event(s) waiting >15m in data/edge_outbox.db")
    if not devices["connected"]:
        issues.append(f"Supabase device_registrations unreachable ({devices.get('error')})")
    elif devices["dropped_devices"]:
        issues.append(f"{len(devices['dropped_devices'])} kiosk device heartbeat drop(s) / suspended status")

    overall_status = "DEGRADED" if issues else "HEALTHY"
    now_ist = datetime.now(IST).strftime("%Y-%m-%d %I:%M %p IST")

    alert_result: dict[str, Any] | None = None
    if send_alert_if_degraded and issues:
        notifier = StudentGmailNotifier(db_path=db_path)
        bullet_lines = "\n".join(f"- **{iss}**" for iss in issues)
        alert_body = (
            f"Automated Kiosk & Sync Watchdog check at **{now_ist}** detected system degradation:\n\n"
            f"### Active Issues\n"
            f"{bullet_lines}\n\n"
            f"### Telemetry Snapshot\n"
            f"- Edge Gateway (:8000): **{'ONLINE' if gateway_health['reachable'] else 'OFFLINE'}**\n"
            f"- Hermes Bridge (:8765): **{'ONLINE' if bridge_health['reachable'] else 'OFFLINE'}**\n"
            f"- Outbox Queue: **{outbox['pending']} pending / {outbox['failed']} failed / {outbox['synced']} synced**\n"
            f"- Registered Devices: **{devices.get('devices_count', 0)}**\n\n"
            f"Please inspect the Edge Gateway or Hermes Local Bridge console on the classroom host."
        )
        draft = notifier.prepare_notification_draft(
            student_usn="SYSTEM",
            student_name="Faculty & Operations Admin",
            subject=f"Kiosk & Sync Watchdog Alert ({now_ist})",
            body_content=alert_body,
            sender_faculty_id="system-watchdog",
            recipient_override=alert_recipient,
        )
        alert_result = notifier.approve_and_send_notification(
            draft_id=draft["draft_id"],
            approver_user_id="admin",
            approver_name="Automated Kiosk Watchdog",
            dry_run=False,
            approver_role="SYSTEM",
        )

    return {
        "overall_status": overall_status,
        "checked_at_ist": now_ist,
        "issues": issues,
        "services": {
            "edge_gateway": gateway_health,
            "hermes_bridge": bridge_health,
        },
        "outbox": outbox,
        "devices": devices,
        "alert_dispatched": alert_result,
    }
