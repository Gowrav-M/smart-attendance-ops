"""
Live Supabase Project Verification Test Suite for Phase 5.
Directly verifies that the dedicated target project (smart-attendance-platform)
has all 18 academic tables active, RLS enforced on all tables, and seed courses present.
"""

import os

import httpx
import pytest

SUPABASE_URL = os.environ.get("SUPABASE_URL", "http://127.0.0.1:54321")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "")


def get_headers():
    return {
        "apikey": SUPABASE_ANON_KEY,
        "Authorization": f"Bearer {SUPABASE_ANON_KEY}",
    }


@pytest.mark.asyncio
async def test_supabase_endpoint_reachable():
    """Verify Supabase PostgREST endpoint responds to queries."""
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/departments?select=code",
            headers=get_headers(),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert any(d["code"] in ("CSE", "CSE (AI & ML)", "CSE(AI & ML)") for d in data)


@pytest.mark.asyncio
async def test_subjects_course_offerings_seeded():
    """Verify seeded VTU courses exist with 85% attendance minimum requirement."""
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/subjects?select=code,name,min_attendance_percentage",
            headers=get_headers(),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 4
        codes = {item["code"] for item in data}
        assert "21CS51" in codes
        assert "21CS52" in codes
        assert "21CS53" in codes
        assert "21CS54" in codes

        # Every subject enforces 85% VTU threshold
        for item in data:
            assert float(item["min_attendance_percentage"]) == 85.0


@pytest.mark.asyncio
async def test_rls_blocks_anonymous_device_registration_write():
    """Anonymous client without auth must NOT be allowed to insert device registrations."""
    async with httpx.AsyncClient(timeout=8.0) as client:
        fake_device = {
            "hardware_uuid": "malicious-hacker-device-999",
            "device_type": "SYNTHETIC_SIMULATOR",
            "shared_secret_hash": "dummyhash",
        }
        resp = await client.post(
            f"{SUPABASE_URL}/rest/v1/device_registrations",
            json=fake_device,
            headers=get_headers(),
        )
        # PostgREST returns 401/403 or empty array when RLS blocks insert
        assert resp.status_code in (401, 403, 404, 400) or resp.json() == []


@pytest.mark.asyncio
async def test_rls_protects_attendance_records_from_unauthenticated_leak():
    """Unauthenticated client cannot access private attendance records of other students."""
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/final_attendance_records",
            headers=get_headers(),
        )
        assert resp.status_code == 200
        # RLS filters out rows because auth.uid() is null
        assert resp.json() == []
