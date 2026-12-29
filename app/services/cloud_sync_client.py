"""
Production Outbound Cloud Synchronization Client for Smart Attendance Edge Gateway.
Handles outbound HTTPS event synchronization from the local Lenovo LOQ edge kiosk
to the dedicated Supabase cloud platform (smart-attendance-platform).

Key Architectural Guarantees:
1. Replay Protection: Unique cryptographic nonces and ISO UTC timestamps.
2. Device Integrity: HMAC-SHA256 device authentication signatures.
3. Strict Non-Destructive Conflict Quarantine: Conflicting edge-vs-cloud records
   are quarantined as CONFLICT_REVIEW and recorded in attendance_conflicts for human review.
   No last-write-wins data loss.
4. Biometric Privacy: Asserts that payloads NEVER contain face embeddings or biometric vectors.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import settings
from app.core.dpapi import load_gateway_secret_dpapi
from app.core.logging import logger


class BiometricPrivacyViolationError(ValueError):
    """Raised if an outbound telemetry payload contains biometric vectors or raw images."""


def build_canonical_attendance_event_v1(
    device_id: str,
    timestamp_str: str,
    nonce: str,
    client_event_id: str,
    session_id: str,
    student_usn: str,
    status: str,
    verification_channel: str,
    payload_str: str,
) -> str:
    """
    Constructs the version 1 canonical attendance event message.
    Format:
        v1
        <byte_len>:<device_id>
        <byte_len>:<timestamp_str>
        <byte_len>:<nonce>
        <byte_len>:<client_event_id>
        <byte_len>:<session_id>
        <byte_len>:<student_usn>
        <byte_len>:<status>
        <byte_len>:<verification_channel>
        <byte_len>:<payload_str>
    Lengths are UTF-8 byte lengths. Delimited by newline (\n). No trailing newline.
    """
    fields = [
        device_id,
        timestamp_str,
        nonce,
        client_event_id,
        str(session_id).lower(),
        student_usn,
        status,
        verification_channel,
        payload_str,
    ]
    lines = ["v1"]
    for f in fields:
        b_len = len(f.encode("utf-8"))
        lines.append(f"{b_len}:{f}")
    return "\n".join(lines)


def generate_attendance_signature_v1(
    secret: str,
    device_id: str,
    timestamp_str: str,
    nonce: str,
    client_event_id: str,
    session_id: str,
    student_usn: str,
    status: str,
    verification_channel: str,
    payload_str: str,
) -> str:
    """Computes HMAC-SHA256 signature over canonical v1 attendance event."""
    canonical = build_canonical_attendance_event_v1(
        device_id=device_id,
        timestamp_str=timestamp_str,
        nonce=nonce,
        client_event_id=client_event_id,
        session_id=session_id,
        student_usn=student_usn,
        status=status,
        verification_channel=verification_channel,
        payload_str=payload_str,
    )
    return hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest().lower()


class CloudSupabaseClient:
    """
    HTTP/PostgREST client implementing UpstreamSyncClient for synchronization
    with dedicated Supabase instance (smart-attendance-platform).
    """

    def __init__(
        self,
        supabase_url: str | None = None,
        supabase_key: str | None = None,
        device_uuid: str | None = None,
        device_secret: str | None = None,
        timeout_seconds: float = 8.0,
    ):
        self.supabase_url = (
            supabase_url
            or getattr(settings, "SUPABASE_URL", "")
            or getattr(settings, "NEXT_PUBLIC_SUPABASE_URL", "")
            or os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "")
        ).rstrip("/")
        self.supabase_key = (
            supabase_key
            or getattr(settings, "SUPABASE_KEY", "")
            or getattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "")
            or getattr(settings, "NEXT_PUBLIC_SUPABASE_ANON_KEY", "")
            or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY", "")
        )
        self.device_uuid = device_uuid or settings.MOCK_GATEWAY_DEVICE_UUID
        # Load rotated gateway secret securely: parameter -> env var -> Windows DPAPI store
        self.device_secret = (
            device_secret
            or os.environ.get("EDGE_DEVICE_SECRET")
            or getattr(settings, "EDGE_DEVICE_SECRET", None)
            or load_gateway_secret_dpapi()
            or ""
        )
        self.timeout_seconds = timeout_seconds
        self._http_client: httpx.AsyncClient | None = None
        self._session_uuid_cache: dict[tuple[str, str], str] = {}

    def _get_http_client(self) -> httpx.AsyncClient:
        """Returns a shared pooled AsyncClient, recreating cleanly if closed or loop changed."""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=self.timeout_seconds,
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        return self._http_client

    async def aclose(self) -> None:
        """Closes the underlying HTTP connection pool gracefully."""
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    def _headers(self, additional_headers: dict[str, str] | None = None) -> dict[str, str]:
        base = {
            "apikey": self.supabase_key,
            "Authorization": f"Bearer {self.supabase_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        if additional_headers:
            base.update(additional_headers)
        return base

    def generate_device_signature(
        self,
        payload_str: str,
        nonce: str,
        timestamp_str: str,
        client_event_id: str = "default-event",
        session_id: str = "00000000-0000-0000-0000-000000000000",
        student_usn: str = "4MN24CI014",
        status: str = "PRESENT",
        verification_channel: str = "EDGE_KIOSK_AUTOMATED",
    ) -> str:
        """Computes HMAC-SHA256 signature over version 1 canonical attendance event."""
        return generate_attendance_signature_v1(
            secret=self.device_secret,
            device_id=self.device_uuid,
            timestamp_str=timestamp_str,
            nonce=nonce,
            client_event_id=client_event_id,
            session_id=session_id,
            student_usn=student_usn,
            status=status,
            verification_channel=verification_channel,
            payload_str=payload_str,
        )

    def assert_biometric_privacy(self, payload: dict[str, Any]) -> None:
        """
        Enforces strict compliance with data privacy standards:
        Biometric templates, raw images, or embedding vectors must NEVER leave the edge.
        """
        forbidden_keys = {
            "embedding",
            "embedding_vector",
            "template",
            "feature_vector",
            "raw_frame",
            "image_base64",
            "jpeg_bytes",
            "face_crop",
        }
        payload_keys = set(payload.keys())
        intersection = payload_keys.intersection(forbidden_keys)
        if intersection:
            raise BiometricPrivacyViolationError(
                f"Biometric data leak detected in payload! Forbidden keys: {intersection}"
            )

        # Check inside nested payload_json if present
        if "payload_json" in payload and isinstance(payload["payload_json"], str):
            try:
                nested = json.loads(payload["payload_json"])
                if isinstance(nested, dict):
                    self.assert_biometric_privacy(nested)
            except json.JSONDecodeError:
                pass

    async def is_reachable(self) -> bool:
        """Pings Supabase health endpoint using pooled HTTP client with short timeout."""
        try:
            client = self._get_http_client()
            resp = await client.get(
                f"{self.supabase_url}/rest/v1/",
                headers=self._headers(),
                timeout=3.0,
            )
            return resp.status_code in (200, 401, 403, 404)
        except (httpx.RequestError, OSError):
            return False

    @staticmethod
    def _is_canonical_uuid(value: Any) -> bool:
        return bool(
            isinstance(value, str)
            and re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value.strip().lower())
        )

    @staticmethod
    def _resolve_verification_channel(event_record: dict[str, Any], payload_data: dict[str, Any]) -> str:
        meta = payload_data.get("metadata") if isinstance(payload_data.get("metadata"), dict) else {}
        raw = (
            event_record.get("verification_method")
            or payload_data.get("verification_method")
            or meta.get("verification_method")
            or payload_data.get("channel")
            or event_record.get("channel")
            or "EDGE_KIOSK_AUTOMATED"
        )
        upper = str(raw).upper()
        if upper in ("FACE_MATCH_WITH_LIVENESS", "FACE_BIOMETRIC"):
            return "FACE_MATCH_WITH_LIVENESS"
        if upper in ("BARCODE_FAILOVER", "BARCODE"):
            return "BARCODE_FAILOVER"
        if upper == "EDGE_KIOSK_AUTOMATED":
            return "EDGE_KIOSK_AUTOMATED"
        return "EDGE_KIOSK_AUTOMATED"

    async def ensure_cloud_session_uuid(
        self,
        client: httpx.AsyncClient,
        lecture_date: str | None,
        subject_code: str | None,
        start_time: str | None = None,
        end_time: str | None = None,
    ) -> str | None:
        """Resolves or provisions an IN_PROGRESS Supabase lecture_sessions UUID with per-(date, subject) caching."""
        eff_date = lecture_date or datetime.now(UTC).strftime("%Y-%m-%d")
        eff_subj = str(subject_code or "BCS502").strip().upper()
        cache_key = (eff_date, eff_subj)
        cached = self._session_uuid_cache.get(cache_key)
        if cached:
            return cached

        ts_utc = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        nonce = uuid.uuid4().hex
        zero_uuid = "00000000-0000-0000-0000-000000000000"
        payload_dict = {
            "lecture_date": eff_date,
            "subject_code": subject_code or "BCS502",
            "start_time": start_time or "09:00:00",
            "end_time": end_time or "10:00:00",
        }
        payload_str = json.dumps(payload_dict, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
        sig = self.generate_device_signature(
            payload_str=payload_str,
            nonce=nonce,
            timestamp_str=ts_utc,
            client_event_id="provision-session",
            session_id=zero_uuid,
            student_usn="KIOSK",
            status="PRESENT",
            verification_channel="EDGE_KIOSK_AUTOMATED",
        )
        rpc_url = f"{self.supabase_url}/rest/v1/rpc/provision_kiosk_lecture_session"
        rpc_resp = await client.post(
            rpc_url,
            json={
                "p_device_uuid": self.device_uuid,
                "p_timestamp_raw": ts_utc,
                "p_nonce": nonce,
                "p_signature": sig,
                "p_client_event_id": "provision-session",
                "p_session_id": zero_uuid,
                "p_student_usn": "KIOSK",
                "p_status": "PRESENT",
                "p_verification_method": "EDGE_KIOSK_AUTOMATED",
                "p_payload_raw": payload_str,
            },
            headers=self._headers(),
        )
        if rpc_resp.status_code == 200:
            body = rpc_resp.json()
            if isinstance(body, dict) and body.get("success") and body.get("session_id"):
                resolved = str(body["session_id"]).lower()
                self._session_uuid_cache[cache_key] = resolved
                return resolved
            logger.warning("provision_kiosk_lecture_session rejected: %s", body)
        else:
            logger.warning("provision_kiosk_lecture_session HTTP %d: %s", rpc_resp.status_code, rpc_resp.text[:200])
        return None

    async def push_attendance_event(self, event_record: dict[str, Any]) -> dict[str, Any]:
        """
        Pushes an attendance event from the edge outbox to Supabase.
        Ensures:
          1. Biometric privacy check.
          2. Replay protection with nonce and timestamp.
          3. Idempotent check on client_event_id.
          4. Non-destructive conflict quarantine (CONFLICT_REVIEW) if existing record differs.
        """
        try:
            self.assert_biometric_privacy(event_record)
        except BiometricPrivacyViolationError as e:
            logger.error("Privacy violation: %s", e)
            return {
                "success": False,
                "ack_id": None,
                "conflict": False,
                "error": f"Privacy violation: {e}",
            }

        client_event_id = event_record.get("client_event_id") or str(uuid.uuid4())
        session_id = event_record.get("session_id")
        # Phase 5.2.2.4: 6-digit microsecond UTC precision required
        timestamp_utc = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        nonce = uuid.uuid4().hex

        # Parse nested event data if stored as JSON string
        payload_data: dict[str, Any] = {}
        if isinstance(event_record.get("payload_json"), str):
            try:
                payload_data = json.loads(event_record["payload_json"])
            except json.JSONDecodeError:
                pass
        else:
            payload_data = {
                k: v
                for k, v in event_record.items()
                if k not in ("client_event_id", "session_id", "student_usn", "student_id", "status")
            }

        student_usn = (
            event_record.get("student_usn")
            or event_record.get("student_id")
            or payload_data.get("student_usn")
            or payload_data.get("student_id")
        )
        is_movement_event = (
            event_record.get("payload_type") == "BarcodeMovementEvent"
            or bool(payload_data.get("movement_action"))
        )
        # Phase 5.2.2.4 Decision 3: Initial attendance submission is PRESENT; movement RPC handles PRESENT/ABSENT transitions.
        incoming_status = (
            str(payload_data.get("status") or "PRESENT").upper()
            if is_movement_event
            else "PRESENT"
        )

        # Phase 5.2.2.4 Section 2: Verification channel validation
        verification_method = self._resolve_verification_channel(event_record, payload_data)

        if not session_id or not student_usn:
            # Cannot link record without session_id and student_usn
            return {
                "success": False,
                "ack_id": None,
                "conflict": False,
                "error": "Missing session_id or student identifier",
            }

        # Preserve original capture timestamp inside payload while using live UTC wire timestamp for HMAC window
        captured_at = (
            event_record.get("source_timestamp_utc")
            or payload_data.get("source_timestamp_utc")
            or payload_data.get("verified_at_utc")
        )
        if captured_at and not payload_data.get("captured_at"):
            payload_data["captured_at"] = str(captured_at)

        # Canonical raw payload string
        payload_str = json.dumps(payload_data, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
        meta = payload_data.get("metadata") if isinstance(payload_data.get("metadata"), dict) else {}

        client = self._get_http_client()
        if True:
            try:
                target_session_id = str(session_id).lower()
                if not self._is_canonical_uuid(target_session_id) and (
                    meta.get("lecture_date") or meta.get("subject_code")
                ):
                    resolved_uuid = await self.ensure_cloud_session_uuid(
                        client,
                        lecture_date=meta.get("lecture_date"),
                        subject_code=meta.get("subject_code"),
                        start_time=meta.get("scheduled_start"),
                        end_time=meta.get("scheduled_end"),
                    )
                    if not resolved_uuid:
                        return {
                            "success": False,
                            "ack_id": None,
                            "conflict": False,
                            "error": f"Unable to provision Supabase lecture_session UUID for '{session_id}'",
                        }
                    target_session_id = resolved_uuid

                signature = self.generate_device_signature(
                    payload_str=payload_str,
                    nonce=nonce,
                    timestamp_str=timestamp_utc,
                    client_event_id=client_event_id,
                    session_id=target_session_id,
                    student_usn=student_usn,
                    status=incoming_status,
                    verification_channel=verification_method,
                )

                device_headers = {
                    "X-Device-UUID": self.device_uuid,
                    "X-Timestamp": timestamp_utc,
                    "X-Nonce": nonce,
                    "X-Signature": signature,
                }

                if is_movement_event:
                    checkout_rpc_url = f"{self.supabase_url}/rest/v1/rpc/ingest_edge_checkout_event"
                    checkout_payload = {
                        "p_device_uuid": self.device_uuid,
                        "p_timestamp_raw": timestamp_utc,
                        "p_nonce": nonce,
                        "p_signature": signature,
                        "p_client_event_id": client_event_id,
                        "p_session_id": target_session_id,
                        "p_student_usn": student_usn,
                        "p_status": incoming_status,
                        "p_verification_method": verification_method,
                        "p_payload_raw": payload_str,
                    }
                    chk_resp = await client.post(
                        checkout_rpc_url,
                        json=checkout_payload,
                        headers=self._headers(device_headers),
                    )
                    if chk_resp.status_code == 200:
                        chk_result = chk_resp.json()
                        if isinstance(chk_result, dict):
                            return {
                                "success": chk_result.get("success", False),
                                "ack_id": chk_result.get("ack_id"),
                                "conflict": chk_result.get("conflict", False),
                                "conflict_reason": chk_result.get("conflict_reason"),
                                "error": chk_result.get("error"),
                                "status": chk_result.get("status"),
                            }
                    return {
                        "success": False,
                        "ack_id": None,
                        "conflict": False,
                        "error": f"Checkout RPC HTTP {chk_resp.status_code}: {chk_resp.text[:200]}",
                    }

                # 1. Primary Path: Dedicated Edge Function Receiver (Custom Authenticated via Device HMAC)
                edge_fn_url = f"{self.supabase_url}/functions/v1/edge-attendance-receiver"
                edge_payload = {
                    "device_uuid": self.device_uuid,
                    "timestamp": timestamp_utc,
                    "nonce": nonce,
                    "signature": signature,
                    "client_event_id": client_event_id,
                    "session_id": target_session_id,
                    "student_usn": student_usn,
                    "status": incoming_status,
                    "verification_method": verification_method,
                    "payload_raw": payload_str,
                }
                edge_resp = await client.post(
                    edge_fn_url,
                    json=edge_payload,
                    headers=self._headers(device_headers),
                )
                if edge_resp.status_code in (200, 401, 409, 422):
                    edge_result = edge_resp.json()
                    if isinstance(edge_result, dict):
                        return {
                            "success": edge_result.get("success", False),
                            "ack_id": edge_result.get("ack_id"),
                            "conflict": edge_result.get("conflict", False),
                            "conflict_reason": edge_result.get("conflict_reason"),
                            "error": edge_result.get("error"),
                            "status": edge_result.get("status"),
                        }

                # 2. Direct RPC Path (for server-side internal callers or local mock tests)
                rpc_url = f"{self.supabase_url}/rest/v1/rpc/ingest_edge_attendance_record"
                rpc_payload = {
                    "p_device_uuid": self.device_uuid,
                    "p_timestamp_raw": timestamp_utc,
                    "p_nonce": nonce,
                    "p_signature": signature,
                    "p_client_event_id": client_event_id,
                    "p_session_id": target_session_id,
                    "p_student_usn": student_usn,
                    "p_status": incoming_status,
                    "p_verification_method": verification_method,
                    "p_payload_raw": payload_str,
                }
                rpc_resp = await client.post(
                    rpc_url,
                    json=rpc_payload,
                    headers=self._headers(device_headers),
                )
                if rpc_resp.status_code == 200:
                    rpc_result = rpc_resp.json()
                    if isinstance(rpc_result, dict):
                        return {
                            "success": rpc_result.get("success", False),
                            "ack_id": rpc_result.get("ack_id"),
                            "conflict": rpc_result.get("conflict", False),
                            "conflict_reason": rpc_result.get("conflict_reason"),
                            "error": rpc_result.get("error"),
                            "status": rpc_result.get("status"),
                        }

                # Fallback path if RPC not available (HTTP 404 or non-RPC endpoint)
                # 1. Resolve student UUID from USN or ID
                student_uuid = None
                stu_resp = await client.get(
                    f"{self.supabase_url}/rest/v1/students?select=student_id,usn&or=(usn.eq.{student_usn},student_id.eq.{student_usn})",
                    headers=self._headers(),
                )
                if stu_resp.status_code == 200 and stu_resp.json():
                    student_uuid = stu_resp.json()[0]["student_id"]
                else:
                    # If student not yet registered in cloud DB, return error for outbox retry/dispute
                    return {
                        "success": False,
                        "ack_id": None,
                        "conflict": False,
                        "error": f"Student '{student_usn}' not found in cloud database",
                    }

                # 2. Check if an attendance record already exists for (session_id, student_id)
                check_url = (
                    f"{self.supabase_url}/rest/v1/final_attendance_records"
                    f"?session_id=eq.{target_session_id}&student_id=eq.{student_uuid}&select=record_id,status,client_event_id"
                )
                existing_resp = await client.get(check_url, headers=self._headers())

                if existing_resp.status_code == 200 and existing_resp.json():
                    existing_records = existing_resp.json()
                    existing_record = existing_records[0]
                    existing_status = existing_record.get("status")
                    existing_event_id = existing_record.get("client_event_id")

                    # Idempotent match: already recorded with same client_event_id
                    if existing_event_id == client_event_id:
                        return {
                            "success": True,
                            "ack_id": f"cloud-ack-idempotent-{existing_record['record_id']}",
                            "conflict": False,
                            "error": None,
                        }

                    # If status differs -> CONFLICT QUARANTINE!
                    if existing_status != incoming_status:
                        logger.warning(
                            "Conflict detected for student %s in session %s. Existing: %s, Incoming: %s. Quarantining.",
                            student_uuid,
                            session_id,
                            existing_status,
                            incoming_status,
                        )

                        # Flag existing record with CONFLICT_REVIEW
                        patch_url = f"{self.supabase_url}/rest/v1/final_attendance_records?record_id=eq.{existing_record['record_id']}"
                        patch_payload = {
                            "status": "CONFLICT_REVIEW",
                            "conflict_flag": True,
                            "conflict_details": {
                                "conflicting_event_id": client_event_id,
                                "conflicting_incoming_status": incoming_status,
                                "quarantined_at": timestamp_utc,
                                "reason": f"Edge sync reported {incoming_status} but cloud record had {existing_status}",
                            },
                        }
                        await client.patch(patch_url, json=patch_payload, headers=self._headers())

                        # Insert into attendance_conflicts quarantine table
                        conflict_insert_url = f"{self.supabase_url}/rest/v1/attendance_conflicts"
                        conflict_payload = {
                            "session_id": target_session_id,
                            "student_id": student_uuid,
                            "existing_record_id": existing_record["record_id"],
                            "incoming_event_id": client_event_id,
                            "incoming_payload": payload_data,
                            "conflict_reason": (
                                f"Authoritative cloud state ({existing_status}) conflicted with "
                                f"offline edge report ({incoming_status})."
                            ),
                            "resolution_status": "PENDING_HUMAN_REVIEW",
                        }
                        await client.post(
                            conflict_insert_url, json=conflict_payload, headers=self._headers()
                        )

                        return {
                            "success": False,
                            "ack_id": None,
                            "conflict": True,
                            "conflict_reason": "State collision quarantined as CONFLICT_REVIEW for faculty/admin review",
                            "error": "Conflict with authoritative server state",
                        }

                    # Same status: acknowledge idempotent duplicate
                    return {
                        "success": True,
                        "ack_id": f"cloud-ack-dup-{existing_record['record_id']}",
                        "conflict": False,
                        "error": None,
                    }

                # 3. No existing record -> Clean insert
                insert_url = f"{self.supabase_url}/rest/v1/final_attendance_records"
                insert_payload = {
                    "session_id": target_session_id,
                    "student_id": student_uuid,
                    "status": incoming_status,
                    "verification_method": verification_method,
                    "verified_at": payload_data.get("verified_at_utc") or timestamp_utc,
                    "captured_at": captured_at or payload_data.get("verified_at_utc") or timestamp_utc,
                    "finalized_by": student_uuid,  # Self or system identifier
                    "client_event_id": client_event_id,
                    "sync_status": "SYNCED",
                    "conflict_flag": False,
                }

                ins_resp = await client.post(
                    insert_url,
                    json=insert_payload,
                    headers=self._headers(device_headers),
                )

                if ins_resp.status_code in (200, 201):
                    rec = ins_resp.json()
                    rec_id = rec[0]["record_id"] if isinstance(rec, list) and rec else "new"
                    return {
                        "success": True,
                        "ack_id": f"cloud-ack-{rec_id}",
                        "conflict": False,
                        "error": None,
                    }
                else:
                    logger.error("Insert failed: HTTP %d: %s", ins_resp.status_code, ins_resp.text)
                    return {
                        "success": False,
                        "ack_id": None,
                        "conflict": False,
                        "error": f"Supabase insert failed with HTTP {ins_resp.status_code}: {ins_resp.text}",
                    }

            except (httpx.RequestError, OSError) as e:
                logger.error("Network error during push_attendance_event: %s", e)
                return {
                    "success": False,
                    "ack_id": None,
                    "conflict": False,
                    "error": str(e),
                }
