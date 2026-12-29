"""
Classroom & Academic Biometric Face Enrollment REST API.
Provides endpoints for:
- Authoritative Section 5A cohort roster discovery & search
- Pre-enrollment identity verification (USN, email, name)
- Live frame quality & liveness evaluation
- Multi-pose template enrollment with collision detection and DPAPI AES-256-GCM encryption
- Biometric audit logging and compliance reporting
"""

from __future__ import annotations

import base64
import json
from typing import Any, Optional

import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.core.admin_auth import AuthenticatedAdmin, require_authenticated_admin
from app.core.logging import logger
from app.services.biometric_enrollment_service import (
    BiometricEnrollmentService,
    EnrollmentErrorCode,
)

router = APIRouter(prefix="/api/v1/biometrics", tags=["Biometric Face Enrollment"])

_enrollment_service: BiometricEnrollmentService | None = None


def get_enrollment_service() -> BiometricEnrollmentService:
    global _enrollment_service
    if _enrollment_service is None:
        _enrollment_service = BiometricEnrollmentService()
    return _enrollment_service


def set_enrollment_service(service: BiometricEnrollmentService) -> None:
    global _enrollment_service
    _enrollment_service = service


# ============================================================================
# Schemas
# ============================================================================
class IdentityValidationRequest(BaseModel):
    usn: str = Field(..., description="Student USN (e.g. 4MN24CI013)")
    email: str = Field(..., description="Student verified institutional/personal email")
    name: str = Field(..., description="Student full name")
    allow_reenroll: bool = Field(False, description="Whether to allow re-enrollment of already enrolled student")


class EvaluateSampleRequest(BaseModel):
    frame_base64: str = Field(..., description="Base64-encoded JPEG/PNG frame")
    pose_index: int = Field(0, description="Index of requested pose in guidance sequence")
    operator_role: Optional[str] = Field(None, description="Client role hint (ignored, derived from verified token)")


class FaceEnrollmentRequest(BaseModel):
    usn: str = Field(..., description="Student USN (e.g. 4MN24CI013)")
    email: str = Field(..., description="Verified student email")
    name: str = Field(..., description="Student full name")
    frames_base64: list[str] = Field(default_factory=list, description="List of base64-encoded image frames")
    embeddings: list[list[float]] = Field(default_factory=list, description="Pre-computed 128-d SFace embeddings if available")
    operator_id: Optional[str] = Field(None, description="Client operator hint (ignored, derived from verified token)")
    operator_role: Optional[str] = Field(None, description="Client role hint (ignored, derived from verified token)")
    allow_reenroll: bool = Field(False, description="Whether to allow authorized profile replacement")


# ============================================================================
# Helper Functions
# ============================================================================
def _decode_base64_image(b64_str: str) -> np.ndarray | None:
    """Safely decodes base64 string to OpenCV BGR image."""
    try:
        # Strip data URL header if present
        if "," in b64_str:
            b64_str = b64_str.split(",", 1)[1]
        img_bytes = base64.b64decode(b64_str)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        return img
    except Exception as exc:
        logger.warning("Failed to decode base64 image: %s", exc)
        return None


# ============================================================================
# Endpoints
# ============================================================================
def _extract_caller_jwt(request: Request) -> str | None:
    """Extracts Supabase JWT from Authorization Bearer header or sb-access-token cookie."""
    auth_hdr = request.headers.get("Authorization", "")
    if auth_hdr.startswith("Bearer "):
        token = auth_hdr[7:].strip()
        return token or None
    cookie_token = request.cookies.get("sb-access-token")
    return cookie_token.strip() if isinstance(cookie_token, str) and cookie_token.strip() else None


def _notify_live_kiosk_reload() -> None:
    """Immediately refreshes in-memory face gallery and registry on active kiosk stream if running."""
    try:
        from app.api import kiosk as kiosk_api
        from app.services.camera_stream_manager import STUDENT_REGISTRY, _merge_enrolled_metadata

        _merge_enrolled_metadata(STUDENT_REGISTRY)
        mgr = getattr(kiosk_api, "_stream_manager", None)
        if mgr is not None and getattr(mgr, "orchestrator", None) is not None:
            mgr.orchestrator.face_provider.reload_if_changed()
            mgr._last_gallery_check_mono = 0.0
    except Exception as exc:
        logger.debug("Skipped immediate live kiosk gallery reload: %s", exc)


@router.get("/roster")
def get_cohort_roster() -> dict[str, Any]:
    """
    Returns the authoritative 64-student Section 5A cohort with current
    biometric enrollment status for each student.
    """
    service = get_enrollment_service()
    status_summary = service.get_enrollment_status_summary()
    roster = service.get_authoritative_roster()

    student_list = []
    for usn, s in sorted(roster.items(), key=lambda x: x[0]):
        is_enrolled = usn in service.face_provider.enrolled_gallery
        poses_count = len(service.face_provider.enrolled_gallery[usn]) if is_enrolled else 0
        student_list.append({
            "student_id": s.student_id,
            "usn": s.usn,
            "name": s.name,
            "email": s.email,
            "department": s.department,
            "section": s.section,
            "semester": s.semester,
            "biometric_enrolled": is_enrolled,
            "enrolled_poses_count": poses_count,
            "is_gowrav": (usn == "4MN24CI014"),
        })

    return {
        "status": "SUCCESS",
        "total_cohort_count": len(roster),
        "enrolled_count": status_summary["enrolled_count"],
        "pending_count": status_summary["pending_count"],
        "gowrav_enrolled": status_summary["gowrav_enrolled"],
        "students": student_list,
    }


@router.get("/roster/search")
def search_student_by_usn(
    request: Request,
    usn: str = Query(..., description="Student USN to look up"),
) -> dict[str, Any]:
    """
    Looks up student details from live Supabase records or authoritative Section 5A cohort by USN.
    Strictly excludes legacy fixture USNs (1MS21CS...).
    """
    service = get_enrollment_service()
    clean_usn = usn.strip().upper()

    if clean_usn.startswith("1MS21CS"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"USN '{clean_usn}' is a legacy fixture record. Excluded from active cohort enrollment.",
        )

    student = service.lookup_student(clean_usn, operator_jwt=_extract_caller_jwt(request))
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Student USN '{clean_usn}' not found in active cohort or live database.",
        )

    service.face_provider.load_gallery(service.gallery_path)
    is_enrolled = clean_usn in service.face_provider.enrolled_gallery
    poses_count = len(service.face_provider.enrolled_gallery[clean_usn]) if is_enrolled else 0

    return {
        "status": "SUCCESS",
        "student": {
            "student_id": student.student_id,
            "usn": student.usn,
            "name": student.name,
            "email": student.email,
            "department": student.department,
            "section": student.section,
            "semester": student.semester,
            "biometric_enrolled": is_enrolled,
            "enrolled_poses_count": poses_count,
            "is_gowrav": (clean_usn == "4MN24CI014"),
        },
    }


@router.post("/validate-identity")
def validate_student_identity(
    req: IdentityValidationRequest,
    request: Request,
) -> dict[str, Any]:
    """
    Performs pre-enrollment identity verification against live Supabase / authoritative roster:
    1. Exact USN match.
    2. Verified email match.
    3. Name consistency check (flags for review if mismatched).
    4. Enrollment duplicate check.
    """
    service = get_enrollment_service()
    res = service.verify_student_identity(
        usn=req.usn,
        email=req.email,
        name=req.name,
        allow_reenroll=req.allow_reenroll,
        operator_jwt=_extract_caller_jwt(request),
    )

    return {
        "status": res.status,
        "is_valid": res.is_valid,
        "message": res.message,
        "requires_manual_review": res.requires_manual_review,
        "is_already_enrolled": res.is_already_enrolled,
        "enrolled_poses_count": res.enrolled_poses_count,
        "student": {
            "student_id": res.student.student_id,
            "usn": res.student.usn,
            "name": res.student.name,
            "email": res.student.email,
            "department": res.student.department,
            "section": res.student.section,
            "semester": res.student.semester,
        } if res.student else None,
    }


@router.post("/evaluate-sample")
async def evaluate_face_sample(
    req: EvaluateSampleRequest,
    admin: AuthenticatedAdmin = Depends(require_authenticated_admin),
) -> dict[str, Any]:
    """
    Evaluates a single camera frame for quality, blur, illumination, and liveness.
    Returns real-time telemetry for frontend camera HUD. Does not save anything.
    Strictly restricted to verified ADMIN operators with active Supabase session.
    """
    service = get_enrollment_service()
    img = _decode_base64_image(req.frame_base64)
    if img is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 image data.",
        )

    eval_res = service.evaluate_face_sample(img, pose_index=req.pose_index)
    return {
        "pose_index": eval_res.pose_index,
        "is_acceptable": eval_res.is_acceptable,
        "quality_score": eval_res.quality_score,
        "sharpness": eval_res.sharpness,
        "illumination": eval_res.illumination,
        "liveness_score": eval_res.liveness_score,
        "reason": eval_res.reason,
        "has_embedding": eval_res.embedding is not None,
    }


@router.post("/enroll")
async def enroll_student_face(
    req: FaceEnrollmentRequest,
    request: Request,
    admin: AuthenticatedAdmin = Depends(require_authenticated_admin),
) -> dict[str, Any]:
    """
    Authoritative student face biometric enrollment endpoint.
    Strictly restricted to verified ADMIN operators with active Supabase session.
    Derives operator identity strictly from verified token and database record.
    Extracts embeddings, performs duplicate face collision detection,
    and commits multi-pose templates to DPAPI AES-256-GCM storage.
    """
    service = get_enrollment_service()

    # Operator identity derived strictly from verified token (client body values ignored)
    verified_operator_id = admin.email
    verified_operator_role = "ADMIN"

    # Gather embeddings from frames or pre-computed embeddings
    all_embeddings: list[list[float]] = []

    if req.embeddings:
        all_embeddings.extend(req.embeddings)

    if req.frames_base64:
        for idx, b64 in enumerate(req.frames_base64):
            img = _decode_base64_image(b64)
            if img is None:
                continue
            eval_res = service.evaluate_face_sample(img, pose_index=idx)
            if eval_res.is_acceptable and eval_res.embedding is not None:
                all_embeddings.append(eval_res.embedding)

    if not all_embeddings:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid face samples or embeddings provided for enrollment.",
        )

    caller_jwt = _extract_caller_jwt(request)

    commit_res = service.commit_enrollment(
        usn=req.usn,
        email=req.email,
        name=req.name,
        embeddings=all_embeddings,
        operator_id=verified_operator_id,
        operator_role=verified_operator_role,
        allow_reenroll=req.allow_reenroll,
        operator_jwt=caller_jwt,
    )

    if not commit_res.success:
        err_status = (
            status.HTTP_403_FORBIDDEN
            if commit_res.error_code == EnrollmentErrorCode.UNAUTHORIZED_OPERATOR
            else status.HTTP_409_CONFLICT
            if commit_res.error_code in (EnrollmentErrorCode.DUPLICATE_FACE_COLLISION, EnrollmentErrorCode.ALREADY_ENROLLED)
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(
            status_code=err_status,
            detail={
                "error_code": commit_res.error_code,
                "message": commit_res.message,
                "collision_details": commit_res.collision_details,
            },
        )

    _notify_live_kiosk_reload()

    return {
        "status": "SUCCESS",
        "student_id": commit_res.student_id,
        "student_name": commit_res.student_name,
        "student_email": commit_res.student_email,
        "templates_count": commit_res.templates_count,
        "enrolled_at_utc": commit_res.enrolled_at_utc,
        "operator_id": commit_res.operator_id,
        "operator_role": commit_res.operator_role,
        "model_version": commit_res.model_version,
        "message": commit_res.message,
    }


@router.get("/audit-log")
async def get_enrollment_audit_log(
    limit: int = Query(50, ge=1, le=200),
    admin: AuthenticatedAdmin = Depends(require_authenticated_admin),
) -> dict[str, Any]:
    """
    Retrieves immutable biometric enrollment audit history for compliance verification.
    Strictly restricted to verified ADMIN operators with active Supabase session.
    """
    service = get_enrollment_service()
    events: list[dict[str, Any]] = []
    if service.audit_log_path.exists():
        try:
            with open(service.audit_log_path, "r", encoding="utf-8") as f:
                events = json.load(f)
        except Exception as e:
            logger.error("Failed to read audit log: %s", e)

    return {
        "status": "SUCCESS",
        "total_events": len(events),
        "events": events[-limit:],
    }
