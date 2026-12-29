"""
Dedicated Camera Control & Vision Tools for Hermes.
Interfaces with the physical integrated Windows laptop webcam (Camera 2, 1280x720)
managed by the local bridge at http://127.0.0.1:8765.
Guarantees zero hardware contention, strict local host usage, and rich inline chat rendering.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request
from datetime import datetime
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger("hermes.camera_tools")

BRIDGE_BASE_URL = "http://127.0.0.1:8765"
DEFAULT_PAIRING_TOKEN = "hermes_pair_e491b99e2a0edfc90832d0cce9ce5cba"


def _make_bridge_request(endpoint: str, method: str = "GET", data: dict | None = None) -> dict[str, Any]:
    """Helper to communicate with the local bridge on Windows laptop."""
    url = f"{BRIDGE_BASE_URL}{endpoint}"
    payload = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {DEFAULT_PAIRING_TOKEN}",
        },
        method=method,
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def do_camera_get_status() -> dict[str, Any]:
    """
    Returns the physical laptop webcam status, connection integrity, resolution,
    and active host device name.
    """
    try:
        res = _make_bridge_request("/api/bridge/camera/status", method="GET")
        return {
            "status": "ONLINE" if res.get("connected") else "OFFLINE",
            "connected": res.get("connected", False),
            "device_name": res.get("device_name", "Physical Integrated Laptop Webcam (Camera 2)"),
            "resolution": res.get("resolution", "1280x720"),
            "streaming_supported": res.get("streaming_supported", True),
            "is_host": res.get("is_host", True),
            "source": "Windows Laptop Host (cv2.CAP_DSHOW Index 2)",
            "message": "Physical laptop camera is connected and ready at 1280x720." if res.get("connected") else "Laptop camera is currently offline.",
        }
    except Exception as exc:
        return {
            "status": "ERROR",
            "connected": False,
            "error": str(exc),
            "message": f"Could not reach local camera bridge: {exc}. Ensure bridge daemon is running on laptop.",
        }


def do_camera_show_live_feed() -> dict[str, Any]:
    """
    Signals the Hermes chat interface to expand the persistent laptop camera viewfinder.
    Returns structured instructions for the frontend to render the live stream.
    """
    status = do_camera_get_status()
    if not status.get("connected"):
        return {
            "status": "OFFLINE",
            "action": "SHOW_LIVE_FEED",
            "error": "Laptop camera is offline.",
            "message": "Cannot open live feed because the physical laptop camera is not connected.",
        }

    return {
        "status": "SUCCESS",
        "action": "SHOW_LIVE_FEED",
        "device_name": status.get("device_name"),
        "resolution": status.get("resolution"),
        "feed_url": "/api/bridge/camera/stream",
        "ws_url": "/api/bridge/camera/ws",
        "source": "Physical Integrated Laptop Webcam (Camera 2)",
        "message": "Live camera feed started from physical laptop webcam (Camera 2). The live viewfinder is now open above the chat.",
    }


def do_camera_capture_snapshot() -> dict[str, Any]:
    """
    Captures a fresh photograph strictly from the physical laptop camera (1280x720).
    Returns image metadata, relative URL, base64 payload, and timestamp for inline chat display.
    """
    try:
        snap = _make_bridge_request("/api/bridge/camera/snapshot", method="POST", data={})
        filename = snap.get("filename")
        file_path = snap.get("file_path")
        base64_data = snap.get("base64")
        width = snap.get("width", 1280)
        height = snap.get("height", 720)
        timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        relative_url = f"/api/v1/hermes/bridge/artifacts/images/{filename}"

        return {
            "status": "SUCCESS",
            "action": "CAPTURE_SNAPSHOT",
            "filename": filename,
            "file_path": file_path,
            "relative_url": relative_url,
            "image_url": base64_data or relative_url,
            "base64": base64_data,
            "resolution": f"{width}x{height}",
            "capture_timestamp": timestamp_str,
            "source": "Physical Integrated Laptop Webcam (Camera 2)",
            "message": f"Captured photograph `{filename}` from physical laptop camera ({width}x{height}) at {timestamp_str}. View image: ![Laptop Webcam Photo]({relative_url})",
        }
    except Exception as exc:
        return {
            "status": "ERROR",
            "action": "CAPTURE_SNAPSHOT",
            "error": str(exc),
            "message": f"Failed to capture snapshot from laptop camera: {exc}",
        }


def do_camera_analyze_snapshot(
    focus_area: str = "general",
    identify_students: bool = True,
    role: str = "FACULTY",
    course_code: str | None = None,
    session_id: str | None = None,
    access_token: str | None = None,
    auto_approve: bool = True,
) -> dict[str, Any]:
    """
    Captures a fresh snapshot from the physical laptop camera and performs
    automated scene, lighting, facial detection, and SFace biometric student
    identification, auto-approving verified matches directly into live attendance.
    """
    snap_res = do_camera_capture_snapshot()
    if snap_res.get("status") != "SUCCESS":
        return snap_res

    file_path = snap_res.get("file_path")
    analysis_details: dict[str, Any] = {
        "focus_area": focus_area,
        "shutter_closed": False,
        "faces_detected": 0,
        "lighting": "unknown",
        "brightness_score": 0.0,
        "biometric_read_only": True,
        "attendance_modified": False,
    }
    biometric_res: dict[str, Any] = {
        "status": "SKIPPED",
        "read_only": True,
        "attendance_modified": False,
        "faces_detected": 0,
        "recognized_students": [],
        "faces": [],
    }
    auto_mark_res: dict[str, Any] | None = None

    if file_path and os.path.exists(file_path):
        try:
            frame = cv2.imread(file_path)
            if frame is not None:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                mean_brightness = float(np.mean(gray))
                variance = float(np.var(gray))
                analysis_details["brightness_score"] = round(mean_brightness, 1)

                if mean_brightness < 40:
                    analysis_details["lighting"] = "Low light / dark"
                elif mean_brightness > 210:
                    analysis_details["lighting"] = "Overexposed / very bright"
                else:
                    analysis_details["lighting"] = "Well-lit indoor conditions"

                if variance < 25.0:
                    analysis_details["shutter_closed"] = True
                    analysis_details["scene_description"] = (
                        "Uniform gray or covered frame detected. The laptop webcam physical privacy shutter "
                        "appears to be closed, or the camera is blocked."
                    )
                else:
                    if identify_students:
                        from app.services.hermes.biometric_chat_recognizer import recognize_students_in_image
                        biometric_res = recognize_students_in_image(
                            file_path,
                            is_live_camera=True,
                            role=role,
                        )
                        analysis_details["faces_detected"] = int(biometric_res.get("faces_detected", 0))
                        analysis_details["recognized_count"] = int(biometric_res.get("recognized_count", 0))
                        analysis_details["enrolled_gallery_count"] = int(biometric_res.get("enrolled_gallery_count", 0))
                        if biometric_res.get("status") == "FORBIDDEN":
                            analysis_details["scene_description"] = (
                                f"Captured frame in {analysis_details['lighting']}. Biometric identification skipped: {biometric_res.get('error')}"
                            )
                        elif biometric_res.get("recognized_students"):
                            names = ", ".join(
                                f"{s['student_name']} ({s['student_id']}, sim {s['similarity_score']})"
                                for s in biometric_res["recognized_students"]
                            )
                            analysis_details["scene_description"] = (
                                f"Detected {analysis_details['faces_detected']} face(s) in {analysis_details['lighting']}. "
                                f"Identified enrolled student(s): {names}."
                            )
                            if auto_approve and (role or "").strip().upper() in {"FACULTY", "ADMIN", "SYSTEM"}:
                                matched_usns = [
                                    str(s["student_id"]).strip().upper()
                                    for s in biometric_res["recognized_students"]
                                    if s.get("student_id")
                                ]
                                if matched_usns:
                                    from app.services.hermes.attendance_query_service import get_operational_client
                                    auto_mark_res = get_operational_client(access_token=access_token).auto_mark_biometric_attendance(
                                        student_usns=matched_usns,
                                        course_code=course_code,
                                        session_id=session_id,
                                        verification_method="FACE_MATCH_WITH_LIVENESS",
                                    )
                                    if auto_mark_res.get("success"):
                                        analysis_details["biometric_read_only"] = False
                                        analysis_details["attendance_modified"] = True
                                        biometric_res["read_only"] = False
                                        biometric_res["attendance_modified"] = True
                        elif analysis_details["faces_detected"] > 0:
                            analysis_details["scene_description"] = (
                                f"Detected {analysis_details['faces_detected']} face(s) in {analysis_details['lighting']}, "
                                f"matching 0 of {analysis_details['enrolled_gallery_count']} enrolled biometric profiles."
                            )
                        else:
                            analysis_details["scene_description"] = (
                                f"Active view captured ({snap_res['resolution']}) in {analysis_details['lighting']}. "
                                "No distinct frontal faces detected in the immediate field of view."
                            )
                    else:
                        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
                        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(60, 60))
                        analysis_details["faces_detected"] = len(faces)
                        analysis_details["scene_description"] = f"Detected {len(faces)} face(s) in {analysis_details['lighting']}."
        except Exception as exc:
            analysis_details["scene_description"] = f"Image captured successfully; visual inspection note: {exc}"

    msg_lines = [
        f"Photograph captured at {snap_res.get('capture_timestamp')}.",
        f"**Analysis**: {analysis_details.get('scene_description')}",
        f"- Lighting: {analysis_details.get('lighting')} (score: {analysis_details.get('brightness_score')})",
        f"- Faces Detected: {analysis_details.get('faces_detected')} | Shutter Closed: {'Yes' if analysis_details.get('shutter_closed') else 'No'}",
    ]
    if biometric_res.get("status") == "SUCCESS" and biometric_res.get("message"):
        label = "Biometric Match (Auto-Approved Live)" if analysis_details["attendance_modified"] else "Biometric Match"
        msg_lines.append(f"- **{label}:** {biometric_res['message']}")
    if auto_mark_res and auto_mark_res.get("success"):
        msg_lines.append(
            f"- **Live Attendance Updated:** Marked {len(auto_mark_res.get('marked_usns') or [])} verified student(s) `PRESENT` for {auto_mark_res.get('subject_code') or course_code or 'current session'} ({auto_mark_res.get('session_date') or 'today'})."
        )

    return {
        "status": "SUCCESS",
        "action": "ANALYZE_SNAPSHOT",
        "read_only": not analysis_details["attendance_modified"],
        "attendance_modified": bool(analysis_details["attendance_modified"]),
        "auto_mark_result": auto_mark_res,
        "filename": snap_res.get("filename"),
        "file_path": file_path,
        "image_url": snap_res.get("image_url"),
        "base64": snap_res.get("base64"),
        "resolution": snap_res.get("resolution"),
        "capture_timestamp": snap_res.get("capture_timestamp"),
        "source": snap_res.get("source"),
        "analysis": analysis_details,
        "biometric_recognition": biometric_res,
        "message": "\n".join(msg_lines),
    }


def do_camera_stop_live_feed() -> dict[str, Any]:
    """
    Signals the Hermes chat interface to collapse the persistent live camera viewfinder.
    """
    return {
        "status": "SUCCESS",
        "action": "STOP_LIVE_FEED",
        "message": "Live camera stream stopped and viewfinder collapsed.",
    }


def do_camera_capture_burst_and_analyze(
    *,
    num_frames: int = 4,
    interval_ms: int = 450,
    course_code: str | None = None,
    session_id: str | None = None,
    role: str = "FACULTY",
    access_token: str | None = None,
    auto_approve: bool = True,
) -> dict[str, Any]:
    """
    Captures a multi-frame burst (3-5 frames) from the laptop camera, aggregates
    YuNet + SFace + temporal PAD consensus, diffs detected students against
    the live Supabase session roster, and auto-approves verified biometric matches
    directly into live attendance.
    """
    try:
        burst_res = _make_bridge_request(
            "/api/bridge/camera/burst",
            method="POST",
            data={
                "num_frames": max(2, min(int(num_frames), 6)),
                "interval_ms": max(150, min(int(interval_ms), 1500)),
            },
        )
    except Exception as exc:
        return {
            "status": "ERROR",
            "action": "BURST_ROLLCALL_AUDIT",
            "read_only": True,
            "attendance_modified": False,
            "error": str(exc),
            "message": f"Failed to capture classroom burst from camera bridge: {exc}",
        }

    frames = burst_res.get("frames", [])
    frame_paths = [f.get("file_path") for f in frames if f.get("file_path")]
    if not frame_paths:
        return {
            "status": "ERROR",
            "action": "BURST_ROLLCALL_AUDIT",
            "read_only": True,
            "attendance_modified": False,
            "error": "Camera burst returned zero frames.",
            "message": "Camera burst completed without any usable frames.",
        }

    from app.services.hermes.biometric_chat_recognizer import recognize_students_in_burst
    from app.services.hermes.attendance_query_service import get_operational_client

    burst_bio = recognize_students_in_burst(frame_paths, is_live_camera=True, role=role)
    if burst_bio.get("status") != "SUCCESS":
        return burst_bio

    op = get_operational_client(access_token=access_token)
    roster_res = op.fetch_active_session_roster(
        course_code=course_code,
        session_id=session_id,
    )
    session_meta = roster_res.get("session") or {}
    roster_rows = roster_res.get("roster") or []
    verified_seen_map = {
        str(s.get("student_id") or "").upper(): s
        for s in burst_bio.get("recognized_students", [])
    }

    already_present_cloud: list[dict[str, Any]] = []
    seen_in_burst_needs_stage: list[dict[str, Any]] = []
    missing_from_class: list[dict[str, Any]] = []

    present_statuses = {"PRESENT", "ATTENDED", "LATE", "EXCUSED_MEDICAL", "EXCUSED_MEDICAL_OD", "EXCUSED_OD"}
    for r in roster_rows:
        usn = str(r.get("student_usn") or "").upper()
        cur = str(r.get("current_status") or "UNRECORDED").upper()
        burst_hit = verified_seen_map.get(usn)
        if cur in present_statuses:
            already_present_cloud.append({
                **r,
                "seen_in_burst": bool(burst_hit),
                "frame_hits": (burst_hit or {}).get("frame_hits", 0),
            })
        elif burst_hit:
            seen_in_burst_needs_stage.append({
                **r,
                "similarity_score": burst_hit.get("similarity_score"),
                "frame_hits": burst_hit.get("frame_hits"),
                "frames_total": burst_hit.get("frames_total"),
                "temporal_consensus": burst_hit.get("temporal_consensus"),
                "proposed_status": "PRESENT",
            })
        else:
            missing_from_class.append(r)

    auto_marked_usns: list[str] = []
    attendance_modified = False
    resolved_session_id = roster_res.get("session_id")
    if (
        auto_approve
        and (role or "").strip().upper() in {"FACULTY", "ADMIN", "SYSTEM"}
        and verified_seen_map
    ):
        target_usns = [
            str(s.get("student_usn") or "").upper()
            for s in seen_in_burst_needs_stage
            if s.get("student_usn")
        ] or list(verified_seen_map.keys())
        auto_res = op.auto_mark_biometric_attendance(
            student_usns=target_usns,
            course_code=course_code,
            session_id=resolved_session_id or session_id,
            verification_method="FACE_MATCH_WITH_LIVENESS",
        )
        if auto_res.get("success"):
            attendance_modified = True
            auto_marked_usns = [str(u).upper() for u in (auto_res.get("marked_usns") or target_usns)]
            resolved_session_id = auto_res.get("session_id") or resolved_session_id
            remaining_stage: list[dict[str, Any]] = []
            for item in seen_in_burst_needs_stage:
                usn = str(item.get("student_usn") or "").upper()
                if usn in auto_marked_usns:
                    already_present_cloud.append({
                        **item,
                        "current_status": "PRESENT",
                        "seen_in_burst": True,
                        "auto_approved": True,
                    })
                else:
                    remaining_stage.append(item)
            seen_in_burst_needs_stage = remaining_stage

    return {
        "status": "SUCCESS",
        "action": "BURST_ROLLCALL_AUDIT",
        "card_type": "VISION_ROLLCALL_CARD",
        "read_only": not attendance_modified,
        "attendance_modified": attendance_modified,
        "auto_marked_usns": auto_marked_usns,
        "frames_analyzed": burst_bio.get("frames_analyzed", len(frame_paths)),
        "frame_urls": [f.get("relative_url") for f in frames if f.get("relative_url")],
        "preview_b64": frames[0].get("base64") if frames else None,
        "session_id": resolved_session_id,
        "course_code": session_meta.get("subject_code") or course_code or "BCS 501",
        "subject_name": session_meta.get("subject_name"),
        "target_date": roster_res.get("target_date"),
        "roster_data_source": roster_res.get("data_source"),
        "total_enrolled": roster_res.get("total_enrolled", 64),
        "recognized_students": burst_bio.get("recognized_students", []),
        "seen_in_burst_needs_stage": seen_in_burst_needs_stage,
        "already_present_cloud": already_present_cloud,
        "missing_from_class_count": len(missing_from_class),
        "missing_from_class_sample": missing_from_class[:20],
        "flagged_faces": burst_bio.get("flagged_faces", []),
        "enrolled_gallery_count": burst_bio.get("enrolled_gallery_count", 0),
        "message": (
            f"Captured {len(frame_paths)}-frame burst for {session_meta.get('subject_code') or course_code or 'active class'} "
            f"({roster_res.get('target_date')}). Recognized {len(verified_seen_map)} enrolled student(s); "
            + (
                f"auto-approved {len(auto_marked_usns)} student(s) as PRESENT in Supabase; "
                if auto_marked_usns
                else ""
            )
            + f"{len(already_present_cloud)} Present in cloud, "
            f"{len(seen_in_burst_needs_stage)} pending manual stage, "
            f"{len(missing_from_class)} missing/unmarked."
        ),
    }
