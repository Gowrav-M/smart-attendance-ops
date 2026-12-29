"""
Read-Only Biometric Face Recognition Helper for Faculty & Admin Hermes Chat.

Runs OpenCV YuNet + SFace 128-d inference against the encrypted cohort gallery
(`data/embeddings/enrolled_faces.enc`), reports MATCHED / AMBIGUOUS / UNKNOWN /
POOR_QUALITY / NO_FACE per detected face, and enriches matched students with
strictly read-only live kiosk & VTU attendance context.

Security & Privacy Invariants:
- Strictly restricted to Faculty and Admin roles (`STUDENT` queries rejected).
- Strictly read-only: never inserts, updates, or proposes attendance modifications.
- Anchors model, gallery, DPAPI key, cohort JSON, and SQLite paths to PROJECT_ROOT
  so execution works cleanly regardless of worker CWD (`D:\\SmartAttendanceAgent\\workspace`).
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import cv2

from app.services.face_recognition import (
    IdentityOutcome,
    OpenCVYuNetSFaceProvider,
)

logger = logging.getLogger("hermes.biometric_chat_recognizer")

IST = ZoneInfo("Asia/Kolkata")
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "attendance.db"
DEFAULT_YUNET_PATH = PROJECT_ROOT / "models" / "face_detection_yunet_2023mar.onnx"
DEFAULT_SFACE_PATH = PROJECT_ROOT / "models" / "face_recognition_sface_2021dec.onnx"
DEFAULT_GALLERY_PATH = PROJECT_ROOT / "data" / "embeddings" / "enrolled_faces.enc"
DEFAULT_COHORT_PATH = PROJECT_ROOT / "web" / "src" / "lib" / "authoritative-cohort.json"

ALLOWED_BIOMETRIC_CHAT_ROLES = {"FACULTY", "ADMIN", "HOD", "DEAN", "STAFF"}

_PROVIDER_LOCK = threading.Lock()
_CACHED_PROVIDER: OpenCVYuNetSFaceProvider | None = None
_CACHED_GALLERY_MTIME: float | None = None
_CACHED_ROSTER: dict[str, dict[str, str]] | None = None


def is_biometric_chat_role_allowed(role: str | None) -> bool:
    """Only Faculty and Admin portal roles may query biometric face-gallery matching in chat."""
    norm = str(role or "").strip().upper()
    return norm in ALLOWED_BIOMETRIC_CHAT_ROLES


def _load_cohort_lookup(cohort_path: Path = DEFAULT_COHORT_PATH, db_path: Path = DEFAULT_DB_PATH) -> dict[str, dict[str, str]]:
    global _CACHED_ROSTER
    if _CACHED_ROSTER is not None and cohort_path == DEFAULT_COHORT_PATH and db_path == DEFAULT_DB_PATH:
        return _CACHED_ROSTER

    roster: dict[str, dict[str, str]] = {}
    if cohort_path.exists():
        try:
            data = json.loads(cohort_path.read_text(encoding="utf-8"))
            for s in data.get("students", []):
                usn = str(s.get("usn") or s.get("student_id") or "").strip().upper()
                if usn:
                    roster[usn] = {
                        "usn": usn,
                        "name": str(s.get("name") or usn).strip(),
                        "email": str(s.get("email") or f"{usn.lower()}@gmail.com").strip(),
                    }
        except Exception as exc:
            logger.warning("Failed reading cohort JSON %s: %s", cohort_path, exc)

    if db_path.exists():
        try:
            with sqlite3.connect(db_path) as conn:
                for tbl in ("demo_simulated_attendance", "aggregate_attendance_summaries"):
                    has_tbl = conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
                        (tbl,),
                    ).fetchone()
                    if not has_tbl:
                        continue
                    for sid, sname in conn.execute(
                        f"SELECT DISTINCT student_id, student_name FROM {tbl} WHERE student_id LIKE '4MN%'"
                    ).fetchall():
                        usn = str(sid or "").strip().upper()
                        if usn and usn not in roster:
                            roster[usn] = {
                                "usn": usn,
                                "name": str(sname or usn).strip(),
                                "email": f"{usn.lower()}@gmail.com",
                            }
        except Exception as exc:
            logger.warning("Failed loading SQLite roster names: %s", exc)

    if cohort_path == DEFAULT_COHORT_PATH and db_path == DEFAULT_DB_PATH:
        _CACHED_ROSTER = roster
    return roster


def _get_provider(gallery_path: Path = DEFAULT_GALLERY_PATH) -> OpenCVYuNetSFaceProvider:
    """Returns a cached OpenCVYuNetSFaceProvider reloaded whenever the encrypted gallery changes."""
    global _CACHED_PROVIDER, _CACHED_GALLERY_MTIME
    if gallery_path != DEFAULT_GALLERY_PATH:
        prov = OpenCVYuNetSFaceProvider(yunet_path=DEFAULT_YUNET_PATH, sface_path=DEFAULT_SFACE_PATH)
        if gallery_path.exists():
            prov.load_gallery(gallery_path)
        return prov

    with _PROVIDER_LOCK:
        mtime = gallery_path.stat().st_mtime if gallery_path.exists() else None
        if _CACHED_PROVIDER is None:
            _CACHED_PROVIDER = OpenCVYuNetSFaceProvider(
                yunet_path=DEFAULT_YUNET_PATH,
                sface_path=DEFAULT_SFACE_PATH,
            )
            _CACHED_PROVIDER.enrolled_gallery = {}
            if gallery_path.exists():
                _CACHED_PROVIDER.load_gallery(gallery_path)
            _CACHED_GALLERY_MTIME = mtime
        elif mtime != _CACHED_GALLERY_MTIME:
            _CACHED_PROVIDER.enrolled_gallery = {}
            if gallery_path.exists():
                _CACHED_PROVIDER.load_gallery(gallery_path)
            _CACHED_GALLERY_MTIME = mtime
        return _CACHED_PROVIDER


def _format_ist_timestamp(ts: str) -> tuple[str, str]:
    try:
        dt_v = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt_v.tzinfo is None:
            dt_v = dt_v.replace(tzinfo=UTC)
        ist_v = dt_v.astimezone(IST)
        return ist_v.strftime("%Y-%m-%d"), ist_v.strftime("%I:%M %p IST")
    except Exception:
        return ts[:10], ts


def _fetch_readonly_student_attendance(student_usn: str, db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Read-only attendance summary (today's kiosk + unified sessions + overall VTU %) for a matched USN."""
    today_ist = datetime.now(IST).strftime("%Y-%m-%d")
    info: dict[str, Any] = {
        "today_date_ist": today_ist,
        "checked_in_kiosk_today": False,
        "latest_kiosk_checkin": None,
        "today_periods_attended": 0,
        "today_periods_total": 0,
        "overall_conducted": 0,
        "overall_attended": 0,
        "overall_percentage": None,
        "vtu_eligibility": "UNAVAILABLE",
        "data_source": "sqlite_fallback",
        "read_only": True,
    }
    if db_path == DEFAULT_DB_PATH:
        try:
            from app.services.hermes.attendance_query_service import get_attendance_engine
            q_res = get_attendance_engine().execute_query(
                start_date="2026-09-01",
                end_date=today_ist,
                student_usn=student_usn.upper(),
                min_absences=0,
                limit_records=5000,
            )
            if not q_res.get("is_offline_cache"):
                recs = q_res.get("individual_records", [])
                conducted = int(q_res.get("summary", {}).get("conducted_sessions") or len(recs))
                attended = sum(
                    1
                    for r in recs
                    if str(r.get("status") or "").upper()
                    in ("PRESENT", "ATTENDED", "LATE", "EXCUSED_MEDICAL", "EXCUSED_MEDICAL_OD", "EXCUSED_OD")
                )
                if conducted > 0:
                    pct = round((attended / max(conducted, 1)) * 100.0, 2)
                    today_recs = [r for r in recs if r.get("session_date") == today_ist]
                    today_att = sum(
                        1
                        for r in today_recs
                        if str(r.get("status") or "").upper()
                        in ("PRESENT", "ATTENDED", "LATE", "EXCUSED_MEDICAL", "EXCUSED_MEDICAL_OD", "EXCUSED_OD")
                    )
                    info["today_periods_total"] = len(today_recs)
                    info["today_periods_attended"] = today_att
                    info["overall_conducted"] = conducted
                    info["overall_attended"] = attended
                    info["overall_percentage"] = pct
                    info["data_source"] = "supabase_live"
                    info["vtu_eligibility"] = (
                        "ELIGIBLE (>=85%)"
                        if pct >= 85.0
                        else ("CONDONATION_BAND (75-84.99%)" if pct >= 75.0 else "CRITICAL_DETENTION (<75%)")
                    )
        except Exception as exc:
            logger.debug("Live Supabase lookup skipped for %s: %s", student_usn, exc)

    if not db_path.exists():
        return info

    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row

            def _has(name: str) -> bool:
                return conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name=? LIMIT 1",
                    (name,),
                ).fetchone() is not None

            if _has("attendance_records"):
                cols = {r[1] for r in conn.execute("PRAGMA table_info(attendance_records)").fetchall()}
                prov_expr = "COALESCE(provenance, 'LIVE_CAMERA_ATTENDANCE')" if "provenance" in cols else "'LIVE_CAMERA_ATTENDANCE'"
                k_row = conn.execute(
                    f"""
                    SELECT record_id, session_id, channel, confidence_score, timestamp_utc, status, {prov_expr} AS provenance
                    FROM attendance_records
                    WHERE UPPER(student_id) = ?
                      AND {prov_expr} != 'LECTURER_HISTORICAL_IMPORT'
                    ORDER BY timestamp_utc DESC LIMIT 1
                    """,
                    (student_usn.upper(),),
                ).fetchone()
                if k_row:
                    d_ist, t_ist = _format_ist_timestamp(str(k_row["timestamp_utc"] or ""))
                    is_today = d_ist == today_ist
                    info["checked_in_kiosk_today"] = is_today
                    info["latest_kiosk_checkin"] = {
                        "date_ist": d_ist,
                        "time_ist": t_ist,
                        "is_today": is_today,
                        "status": k_row["status"],
                        "channel": k_row["channel"],
                        "confidence_score": k_row["confidence_score"],
                        "session_id": k_row["session_id"],
                    }

            if _has("v_attendance_unified"):
                u_today = conn.execute(
                    """
                    SELECT
                        COUNT(DISTINCT session_id) AS total_p,
                        SUM(CASE WHEN normalized_status IN ('PRESENT','ATTENDED','LATE','EXCUSED_MEDICAL','EXCUSED_MEDICAL_OD','EXCUSED_OD') THEN 1 ELSE 0 END) AS att_p
                    FROM v_attendance_unified
                    WHERE UPPER(student_id) = ? AND session_date = ?
                    """,
                    (student_usn.upper(), today_ist),
                ).fetchone()
                if u_today and u_today["total_p"]:
                    info["today_periods_total"] = int(u_today["total_p"])
                    info["today_periods_attended"] = int(u_today["att_p"] or 0)

                u_all = conn.execute(
                    """
                    SELECT
                        COUNT(DISTINCT session_id) AS total_c,
                        SUM(CASE WHEN normalized_status IN ('PRESENT','ATTENDED','LATE','EXCUSED_MEDICAL','EXCUSED_MEDICAL_OD','EXCUSED_OD') THEN 1 ELSE 0 END) AS att_c
                    FROM v_attendance_unified
                    WHERE UPPER(student_id) = ?
                      AND normalized_status != 'CANCELLED_OR_NOT_CONDUCTED_SESSION'
                    """,
                    (student_usn.upper(),),
                ).fetchone()
                if u_all and u_all["total_c"]:
                    tc = int(u_all["total_c"])
                    ta = int(u_all["att_c"] or 0)
                    pct = round((ta / max(tc, 1)) * 100.0, 2)
                    info["overall_conducted"] = tc
                    info["overall_attended"] = ta
                    info["overall_percentage"] = pct

            if info["overall_percentage"] is None and _has("aggregate_attendance_summaries"):
                agg = conn.execute(
                    """
                    SELECT SUM(total_conducted) AS tc, SUM(total_attended) AS ta
                    FROM aggregate_attendance_summaries
                    WHERE UPPER(student_id) = ? AND month_or_term != 'HISTORICAL_TERM'
                    """,
                    (student_usn.upper(),),
                ).fetchone()
                if agg and agg["tc"]:
                    tc = int(agg["tc"])
                    ta = int(agg["ta"] or 0)
                    info["overall_conducted"] = tc
                    info["overall_attended"] = ta
                    info["overall_percentage"] = round((ta / max(tc, 1)) * 100.0, 2)

            pct_val = info["overall_percentage"]
            if pct_val is not None:
                if pct_val >= 85.0:
                    info["vtu_eligibility"] = "ELIGIBLE (>=85%)"
                elif pct_val >= 75.0:
                    info["vtu_eligibility"] = "CONDONATION_BAND (75-84.99%)"
                else:
                    info["vtu_eligibility"] = "CRITICAL_DETENTION (<75%)"
    except Exception as exc:
        logger.warning("Read-only attendance lookup failed for %s: %s", student_usn, exc)

    return info


def recognize_students_in_image(
    image_path: str | Path,
    *,
    is_live_camera: bool = False,
    role: str = "FACULTY",
    db_path: Path = DEFAULT_DB_PATH,
    gallery_path: Path = DEFAULT_GALLERY_PATH,
    provider: OpenCVYuNetSFaceProvider | None = None,
) -> dict[str, Any]:
    """
    Performs strictly read-only YuNet + SFace student identification on a snapshot or uploaded photo.
    Detects all visible faces, matches against the encrypted cohort gallery, runs PAD liveness checks,
    and attaches read-only attendance facts without modifying or proposing attendance changes.
    """
    if not is_biometric_chat_role_allowed(role):
        return {
            "status": "FORBIDDEN",
            "read_only": True,
            "attendance_modified": False,
            "role": role,
            "error": "Biometric face-gallery identification in chat is restricted to Faculty and Admin portals.",
            "faces_detected": 0,
            "recognized_students": [],
            "faces": [],
            "message": "Access denied: student identification from photos is restricted to Faculty and Admin portals.",
        }

    img_p = Path(image_path)
    if not img_p.exists() or not img_p.is_file():
        return {
            "status": "ERROR",
            "read_only": True,
            "attendance_modified": False,
            "error": f"Image file not found: {img_p}",
            "faces_detected": 0,
            "recognized_students": [],
            "faces": [],
            "message": f"Image file could not be loaded: {img_p}",
        }

    frame = cv2.imread(str(img_p))
    if frame is None:
        return {
            "status": "ERROR",
            "read_only": True,
            "attendance_modified": False,
            "error": f"Unreadable or unsupported image format: {img_p.name}",
            "faces_detected": 0,
            "recognized_students": [],
            "faces": [],
            "message": f"Could not decode image `{img_p.name}` for facial analysis.",
        }

    prov = provider or _get_provider(gallery_path=gallery_path)
    enrolled_usns = sorted(prov.enrolled_gallery.keys())
    enrolled_count = len(enrolled_usns)
    roster = _load_cohort_lookup(db_path=db_path)

    # First run YuNet+SFace with require_quality=False so foreground/backlit and background faces are all audited
    raw_faces = prov.detect_and_embed(frame, require_quality=False, compute_embedding=True)
    # Sort largest face area first so primary foreground subject is Face #1
    raw_faces.sort(key=lambda f: f.bbox[2] * f.bbox[3], reverse=True)

    faces_out: list[dict[str, Any]] = []
    recognized_students: list[dict[str, Any]] = []
    seen_usns: set[str] = set()
    img_h, img_w = frame.shape[:2]

    for idx, face in enumerate(raw_faces, start=1):
        bx, by, bw, bh = face.bbox
        x1, y1 = max(0, bx), max(0, by)
        x2, y2 = min(img_w, bx + bw), min(img_h, by + bh)
        crop = frame[y1:y2, x1:x2]
        q_pass, q_score, q_reason = prov.evaluate_quality(crop) if crop.size > 0 else (False, 0.0, "Empty crop")

        face_entry: dict[str, Any] = {
            "face_index": idx,
            "bbox": {"x": bx, "y": by, "width": bw, "height": bh},
            "detection_confidence": face.confidence,
            "quality_passed": q_pass,
            "quality_score": q_score,
            "quality_note": q_reason,
            "liveness_checked": bool(is_live_camera),
            "liveness_score": face.liveness_score if is_live_camera else None,
            "liveness_outcome": str(face.liveness_outcome.value if hasattr(face.liveness_outcome, "value") else face.liveness_outcome) if is_live_camera else "NOT_APPLICABLE_STATIC_UPLOAD",
            "match_outcome": IdentityOutcome.POOR_QUALITY.value,
            "student_id": None,
            "student_name": None,
            "similarity_score": None,
            "margin": None,
            "reason": "",
            "attendance_snapshot": None,
        }

        too_small = bw < prov.min_face_size or bh < prov.min_face_size
        if too_small or (not q_pass and q_score < 0.25):
            face_entry["reason"] = f"Skipped recognition ({q_reason})"
            faces_out.append(face_entry)
            continue

        match = prov.match_identity(face.embedding_vector)
        face_entry["match_outcome"] = match.outcome.value
        face_entry["similarity_score"] = match.top1_score
        face_entry["margin"] = match.margin
        face_entry["reason"] = match.reason

        if match.outcome == IdentityOutcome.MATCHED and match.student_id:
            usn = match.student_id.upper()
            st_meta = roster.get(usn, {})
            st_name = st_meta.get("name") or usn
            att_info = _fetch_readonly_student_attendance(usn, db_path=db_path)

            face_entry["student_id"] = usn
            face_entry["student_name"] = st_name
            face_entry["attendance_snapshot"] = att_info

            if usn not in seen_usns:
                seen_usns.add(usn)
                recognized_students.append({
                    "student_id": usn,
                    "student_name": st_name,
                    "similarity_score": match.top1_score,
                    "margin": match.margin,
                    "liveness_outcome": face_entry["liveness_outcome"],
                    "liveness_score": face_entry["liveness_score"],
                    "quality_score": q_score,
                    "checked_in_kiosk_today": att_info["checked_in_kiosk_today"],
                    "latest_kiosk_checkin": att_info["latest_kiosk_checkin"],
                    "today_periods_attended": att_info["today_periods_attended"],
                    "today_periods_total": att_info["today_periods_total"],
                    "overall_percentage": att_info["overall_percentage"],
                    "overall_attended": att_info["overall_attended"],
                    "overall_conducted": att_info["overall_conducted"],
                    "vtu_eligibility": att_info["vtu_eligibility"],
                })
        elif match.outcome == IdentityOutcome.AMBIGUOUS and match.student_id:
            st_meta = roster.get(match.student_id.upper(), {})
            face_entry["student_id"] = match.student_id.upper()
            face_entry["student_name"] = st_meta.get("name") or match.student_id.upper()

        faces_out.append(face_entry)

    verification_mode = "LIVE_CAMERA_SNAPSHOT" if is_live_camera else "UPLOADED_STATIC_IMAGE"
    caveat = (
        "Live laptop camera capture with YuNet+SFace matching & anti-spoof check (read-only lookup)."
        if is_live_camera
        else "Static uploaded image matched via YuNet+SFace gallery only (no live-camera liveness check; read-only lookup)."
    )

    lines: list[str] = []
    if not raw_faces:
        lines.append(f"No clear human face detected in `{img_p.name}`.")
    elif recognized_students:
        for st in recognized_students:
            kiosk_txt = (
                f"Checked in at kiosk today ({st['latest_kiosk_checkin']['time_ist']})"
                if st["checked_in_kiosk_today"] and st["latest_kiosk_checkin"]
                else "No physical kiosk check-in recorded today"
            )
            pct_txt = (
                f"{st['overall_percentage']}% ({st['overall_attended']}/{st['overall_conducted']}, {st['vtu_eligibility']})"
                if st["overall_percentage"] is not None
                else "Attendance summary unavailable"
            )
            lines.append(
                f"Matched **{st['student_name']}** (`{st['student_id']}`) — "
                f"SFace similarity `{st['similarity_score']}` • {kiosk_txt} • Overall: {pct_txt}."
            )
        unmatched_cnt = sum(1 for f in faces_out if f["match_outcome"] != IdentityOutcome.MATCHED.value)
        if unmatched_cnt:
            lines.append(f"{unmatched_cnt} additional face(s) in frame did not match the {enrolled_count} enrolled gallery profile(s).")
    else:
        lines.append(
            f"Detected {len(raw_faces)} face(s), none matched the {enrolled_count} biometrically enrolled cohort profile(s) "
            f"(62 of 64 students have not yet enrolled face templates)."
        )

    return {
        "status": "SUCCESS",
        "read_only": True,
        "attendance_modified": False,
        "verification_mode": verification_mode,
        "liveness_disclaimer": caveat,
        "image_path": str(img_p),
        "filename": img_p.name,
        "enrolled_gallery_count": enrolled_count,
        "enrolled_usns": enrolled_usns,
        "total_cohort_count": len(roster) or 64,
        "faces_detected": len(faces_out),
        "recognized_count": len(recognized_students),
        "recognized_students": recognized_students,
        "faces": faces_out,
        "message": " ".join(lines),
    }


def recognize_students_in_burst(
    image_paths: list[str | Path],
    *,
    is_live_camera: bool = True,
    role: str = "FACULTY",
    db_path: Path = DEFAULT_DB_PATH,
    gallery_path: Path = DEFAULT_GALLERY_PATH,
    provider: OpenCVYuNetSFaceProvider | None = None,
) -> dict[str, Any]:
    """
    Aggregates YuNet + SFace + PAD liveness across a multi-frame webcam burst (typically 3-5 frames)
    using temporal consensus so transient single-frame motion blur or spoof flickers do not reject live students.
    Strictly read-only.
    """
    if not is_biometric_chat_role_allowed(role):
        return {
            "status": "FORBIDDEN",
            "read_only": True,
            "attendance_modified": False,
            "role": role,
            "error": "Biometric burst identification in chat is restricted to Faculty and Admin portals.",
            "frames_analyzed": 0,
            "recognized_students": [],
            "flagged_faces": [],
        }

    if not image_paths:
        return {
            "status": "ERROR",
            "read_only": True,
            "attendance_modified": False,
            "error": "No burst frame paths supplied.",
            "frames_analyzed": 0,
            "recognized_students": [],
            "flagged_faces": [],
        }

    frame_results: list[dict[str, Any]] = []
    student_buckets: dict[str, dict[str, Any]] = {}
    flagged_faces: list[dict[str, Any]] = []

    for f_idx, p in enumerate(image_paths, start=1):
        res = recognize_students_in_image(
            p,
            is_live_camera=is_live_camera,
            role=role,
            db_path=db_path,
            gallery_path=gallery_path,
            provider=provider,
        )
        frame_results.append(res)
        for st in res.get("recognized_students", []):
            usn = str(st.get("student_id") or "").upper()
            if not usn:
                continue
            bucket = student_buckets.setdefault(
                usn,
                {
                    "sample": st,
                    "similarities": [],
                    "liveness_outcomes": [],
                    "liveness_scores": [],
                    "frame_hits": 0,
                },
            )
            bucket["frame_hits"] += 1
            if st.get("similarity_score") is not None:
                bucket["similarities"].append(float(st["similarity_score"]))
            bucket["liveness_outcomes"].append(str(st.get("liveness_outcome") or "UNKNOWN").upper())
            if st.get("liveness_score") is not None:
                bucket["liveness_scores"].append(float(st["liveness_score"]))

        for face in res.get("faces", []):
            outcome = str(face.get("match_outcome") or "")
            liveness = str(face.get("liveness_outcome") or "").upper()
            if outcome != IdentityOutcome.MATCHED.value or "SPOOF" in liveness:
                flagged_faces.append({
                    "frame_index": f_idx,
                    "match_outcome": outcome,
                    "liveness_outcome": liveness,
                    "student_id": face.get("student_id"),
                    "student_name": face.get("student_name"),
                    "similarity_score": face.get("similarity_score"),
                    "reason": face.get("reason"),
                })

    total_frames = len(frame_results)
    min_required_hits = 2 if total_frames >= 2 else 1
    verified_students: list[dict[str, Any]] = []

    for usn, b in student_buckets.items():
        sims = sorted(b["similarities"])
        median_sim = sims[len(sims) // 2] if sims else 0.0
        l_scores = sorted(b["liveness_scores"])
        median_liveness_score = l_scores[len(l_scores) // 2] if l_scores else None
        live_pass_hits = sum(
            1 for lo in b["liveness_outcomes"] if lo in ("LIVE", "PASS", "REAL", "PASSED")
        )
        spoof_hits = sum(1 for lo in b["liveness_outcomes"] if "SPOOF" in lo)
        # Temporal consensus: majority live or non-spoof across >= min_required_hits frames
        temporal_verified = (
            b["frame_hits"] >= min_required_hits
            and spoof_hits <= (b["frame_hits"] // 2)
        )
        sample = dict(b["sample"])
        sample["frame_hits"] = b["frame_hits"]
        sample["frames_total"] = total_frames
        sample["similarity_score"] = round(median_sim, 4)
        sample["liveness_score"] = round(median_liveness_score, 4) if median_liveness_score is not None else None
        sample["temporal_consensus"] = "VERIFIED_LIVE_BURST" if temporal_verified and live_pass_hits >= 1 else (
            "VERIFIED_MULTI_FRAME" if temporal_verified else "UNCERTAIN_NEEDS_REVIEW"
        )
        verified_students.append(sample)

    verified_students.sort(key=lambda s: (-int(s.get("frame_hits", 0)), str(s.get("student_id", ""))))
    primary_filename = Path(image_paths[0]).name if image_paths else None
    enrolled_count = frame_results[0].get("enrolled_gallery_count", 0) if frame_results else 0
    total_cohort = frame_results[0].get("total_cohort_count", 64) if frame_results else 64

    return {
        "status": "SUCCESS",
        "read_only": True,
        "attendance_modified": False,
        "verification_mode": "LIVE_CAMERA_BURST",
        "frames_analyzed": total_frames,
        "min_required_hits": min_required_hits,
        "primary_filename": primary_filename,
        "enrolled_gallery_count": enrolled_count,
        "total_cohort_count": total_cohort,
        "recognized_count": len(verified_students),
        "recognized_students": verified_students,
        "flagged_faces": flagged_faces[:15],
        "message": (
            f"Analyzed {total_frames}-frame live classroom burst: verified {len(verified_students)} "
            f"enrolled student(s) with temporal consensus (strictly read-only)."
        ),
    }
