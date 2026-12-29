"""
Unit tests for Academic Operations MCP Server tools.
Verifies all 6 MCP tool functions with isolated test SQLite databases and synthetic fixtures.
"""

import sqlite3
from pathlib import Path

import pytest

from app.services.hermes.boundaries import HermesOperationsBridge, UnauthorizedAgentActionError
from app.services.hermes.mcp_server import (
    do_draft_attendance_correction,
    do_get_daily_attendance_digest,
    do_get_student_shortage_analysis,
    do_investigate_attendance_anomaly,
    do_list_unresolved_exceptions,
    do_summarize_class_attendance,
)


@pytest.fixture
def isolated_dbs(tmp_path: Path):
    """Creates isolated test SQLite databases for attendance and edge outbox."""
    db_path = tmp_path / "test_attendance.db"
    outbox_path = tmp_path / "test_outbox.db"

    # Init attendance.db
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE attendance_records (
                record_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                student_id TEXT NOT NULL,
                student_name TEXT NOT NULL,
                channel TEXT NOT NULL,
                confidence_score REAL NOT NULL,
                snapshot_path TEXT,
                timestamp_utc TEXT NOT NULL,
                status TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE correction_proposals (
                proposal_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                student_id TEXT NOT NULL,
                current_status TEXT NOT NULL,
                proposed_status TEXT NOT NULL,
                reason TEXT NOT NULL,
                evidence_summary TEXT,
                proposer_agent_id TEXT NOT NULL DEFAULT 'hermes-agent',
                status TEXT NOT NULL DEFAULT 'PROPOSED',
                created_at_utc TEXT NOT NULL,
                reviewed_by TEXT,
                reviewed_at_utc TEXT
            );
        """)
        conn.commit()

    # Init outbox.db
    with sqlite3.connect(outbox_path) as conn:
        conn.execute("""
            CREATE TABLE edge_outbox (
                client_event_id TEXT PRIMARY KEY,
                device_hardware_uuid TEXT,
                session_id TEXT,
                payload_type TEXT,
                payload_json TEXT,
                source_timestamp_utc TEXT,
                created_at_utc TEXT,
                is_synced INTEGER,
                sync_status TEXT,
                idempotency_key TEXT,
                dispute_reason TEXT,
                synced_at_utc TEXT,
                server_ack_id TEXT,
                retry_count INTEGER,
                last_error TEXT
            );
        """)
        conn.commit()

    return db_path, outbox_path


def test_investigate_attendance_anomaly_normal(isolated_dbs):
    db_path, outbox_path = isolated_dbs
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO attendance_records VALUES (
                'rec-001', 'BCS501-SES-1', '4MN24CI014', 'Gowrav M', 'FACIAL', 0.95,
                'scans/test.jpg', '2026-11-04T09:05:00Z', 'PRESENT'
            )
            """
        )
        conn.commit()

    res = do_investigate_attendance_anomaly("BCS501-SES-1", "4MN24CI014", db_path, outbox_path)
    assert res["anomaly_detected"] is False
    assert res["student_id"] == "4MN24CI014"
    assert res["records_count"] == 1
    assert "No action required" in res["suggested_action"]


def test_investigate_attendance_anomaly_low_confidence(isolated_dbs):
    db_path, outbox_path = isolated_dbs
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO attendance_records VALUES (
                'rec-002', 'BCS501-SES-1', '4MN24CI014', 'Gowrav M', 'FACIAL', 0.54,
                'scans/test.jpg', '2026-11-04T09:05:00Z', 'PRESENT'
            )
            """
        )
        conn.commit()

    res = do_investigate_attendance_anomaly("BCS501-SES-1", "4MN24CI014", db_path, outbox_path)
    assert res["anomaly_detected"] is True
    assert "LOW_CONFIDENCE_BIOMETRIC_MATCH" in res["anomaly_types"]


def test_investigate_attendance_anomaly_missing_record(isolated_dbs):
    db_path, outbox_path = isolated_dbs
    res = do_investigate_attendance_anomaly("BCS501-SES-1", "4MN24CI999", db_path, outbox_path)
    assert res["anomaly_detected"] is True
    assert "NO_ATTENDANCE_RECORD_FOUND" in res["anomaly_types"]


def test_shortage_analysis_individual(isolated_dbs):
    db_path, _ = isolated_dbs
    res = do_get_student_shortage_analysis("BCS 501", student_id="4MN24CI004", threshold_percentage=75.0, db_path=db_path)
    assert res["analysis_type"] == "INDIVIDUAL_STUDENT"
    summary = res["student_summary"]
    assert summary["student_id"] == "4MN24CI004"
    # 22/42 = 52.38% < 75%
    assert summary["is_compliant"] is False
    assert summary["consecutive_needed_to_reach_target"] > 0
    assert summary["status_label"] == "SHORTAGE_CRITICAL"
    assert "consecutive lecture periods" in res["recommendation"]


def test_shortage_analysis_roster(isolated_dbs):
    db_path, _ = isolated_dbs
    res = do_get_student_shortage_analysis("BCS 501", student_id=None, threshold_percentage=75.0, db_path=db_path)
    assert res["analysis_type"] == "COURSE_ROSTER_SUMMARY"
    assert res["total_enrolled"] >= 7
    assert res["shortage_count"] > 0
    assert len(res["critical_detention_risk_students"]) > 0


def test_summarize_class_attendance(isolated_dbs):
    db_path, _ = isolated_dbs
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO attendance_records VALUES (
                'rec-01', 'BCS501-SES-1', '4MN24CI014', 'Gowrav M', 'FACIAL', 0.96,
                'scans/test.jpg', '2026-11-04T09:02:00Z', 'PRESENT'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO attendance_records VALUES (
                'rec-02', 'BCS501-SES-1', '4MN24CI001', 'Aditi Rao', 'BARCODE', 1.0,
                'scans/test2.jpg', '2026-11-04T09:03:00Z', 'PRESENT'
            )
            """
        )
        conn.commit()

    res = do_summarize_class_attendance("BCS501-SES-1", db_path=db_path)
    assert res["present_count"] == 2
    assert res["absent_count"] == 58  # 60 capacity - 2 present
    assert res["channel_breakdown"]["FACIAL"] == 1
    assert res["channel_breakdown"]["BARCODE"] == 1
    assert res["first_scan_utc"] == "2026-11-04T09:02:00Z"
    assert res["last_scan_utc"] == "2026-11-04T09:03:00Z"


def test_draft_attendance_correction_governance(isolated_dbs):
    db_path, _ = isolated_dbs
    bridge = HermesOperationsBridge(db_path=db_path)

    res = do_draft_attendance_correction(
        session_id="BCS501-SES-1",
        student_id="4MN24CI014",
        proposed_status="PRESENT",
        reason="Camera frame was occluded; verified physically by faculty",
        evidence_summary="Student was seated in row 2, classroom 502",
        bridge=bridge,
    )

    assert res["status"] == "PROPOSED"
    assert res["proposer_agent_id"] == "hermes-agent"
    assert "human_governance_notice" in res
    assert "MUST be reviewed and authorized" in res["human_governance_notice"]

    # Invariant: Hermes cannot self-approve
    with pytest.raises(UnauthorizedAgentActionError):
        bridge.review_and_approve_proposal(
            proposal_id=res["proposal_id"],
            reviewer_user_id="hermes-agent",
            approved=True,
        )

    # Faculty can approve
    approved = bridge.review_and_approve_proposal(
        proposal_id=res["proposal_id"],
        reviewer_user_id="faculty-sandhya-r",
        approved=True,
    )
    assert approved.status.value == "FACULTY_APPROVED"
    assert approved.reviewed_by == "faculty-sandhya-r"


def test_daily_attendance_digest(isolated_dbs):
    db_path, _ = isolated_dbs
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO attendance_records VALUES (
                'rec-03', 'BCS501-SES-1', '4MN24CI014', 'Gowrav M', 'FACIAL', 0.95,
                'scans/test.jpg', '2026-11-04T09:02:00Z', 'PRESENT'
            )
            """
        )
        conn.commit()

    res = do_get_daily_attendance_digest("2026-11-04", db_path=db_path)
    assert res["target_date"] == "2026-11-04"
    assert res["total_active_sessions"] >= 1


def test_list_unresolved_exceptions(isolated_dbs):
    db_path, outbox_path = isolated_dbs
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO attendance_records VALUES (
                'rec-exp-1', 'BCS501-SES-1', '4MN24CI009', 'Low Conf Student', 'FACIAL', 0.42,
                'scans/test.jpg', '2026-11-04T09:05:00Z', 'PRESENT'
            )
            """
        )
        conn.commit()

    with sqlite3.connect(outbox_path) as conn:
        conn.execute(
            """
            INSERT INTO edge_outbox VALUES (
                'ev-999', 'hw-uuid-1', 'BCS501-SES-1', 'ATTENDANCE_ATTEMPT',
                '{"student_id": "4MN24CI010", "student_name": "Disputed Student"}',
                '2026-11-04T09:06:00Z', '2026-11-04T09:06:00Z', 0, 'DISPUTED',
                'idem-key', 'Replay signature mismatch', NULL, NULL, 0, NULL
            )
            """
        )
        conn.commit()

    res = do_list_unresolved_exceptions("BCS501-SES-1", db_path=db_path, outbox_path=outbox_path)
    assert res["total_exceptions"] == 2
    assert res["resolution_state"] == "PENDING_FACULTY_REVIEW"
