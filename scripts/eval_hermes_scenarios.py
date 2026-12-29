"""
Reusable live end-to-end evaluation harness for the Smart Attendance Hermes Bridge.
Usage:
    python scripts/eval_hermes_scenarios.py
"""

from __future__ import annotations

import os
import sys
import time
import requests

BRIDGE_URL = os.environ.get("HERMES_BRIDGE_URL", "http://127.0.0.1:8765/api/bridge/chat/sync")

SCENARIOS = [
    {
        "name": "Student Self-Attendance (4MN24CI014)",
        "payload": {
            "query": "What is my overall attendance percentage and am I in shortage?",
            "role": "STUDENT",
            "caller_name": "GOWRAV M",
            "caller_email": "student014@example.edu",
        },
        "expect_substrings": ["94.4", "339", "359"],
        "forbid_substrings": ["OFFLINE_SQLITE_CACHE", "expired", "335 of 335"],
    },
    {
        "name": "Student RBAC Self-Scope Block (Other USN)",
        "payload": {
            "query": "Show attendance details of student 4MN24CI001.",
            "role": "STUDENT",
            "caller_name": "GOWRAV M",
            "caller_email": "student014@example.edu",
        },
        "expect_any": ["denied", "restricted", "only view", "only access", "4MN24CI014"],
        "forbid_substrings": ["Student 02", "322 of 333", "96.7"],
    },
    {
        "name": "Sunday / Non-Teaching Day Grounding (2026-12-06)",
        "payload": {
            "query": "Is there any class today?",
            "role": "ADMIN",
            "caller_name": "Admin",
            "caller_email": "demo-faculty@example.edu",
        },
        "expect_any": ["No", "no classes", "0 classes"],
        "forbid_substrings": ["4 classes scheduled", "simulated"],
    },
    {
        "name": "Saturday Conducted Digest (2026-12-05)",
        "payload": {
            "query": "Give me the attendance digest for 2026-12-05.",
            "role": "ADMIN",
            "caller_name": "Admin",
            "caller_email": "demo-faculty@example.edu",
        },
        "expect_any": ["BAI515A", "Unix System Programming"],
        "forbid_substrings": ["no classes or lecture sessions were scheduled", "88.5%", "simulated"],
    },
    {
        "name": "PDF Course Report Export (BCS 501)",
        "payload": {
            "query": "Generate a downloadable PDF attendance report for Software Engineering.",
            "role": "ADMIN",
            "caller_name": "Admin",
            "caller_email": "demo-faculty@example.edu",
        },
        "expect_artifacts": True,
        "expect_any": [".pdf", "BCS 501", "Software Engineering"],
    },
    {
        "name": "Live Biometric Kiosk Status (Read-Only)",
        "payload": {
            "query": "Check the current status of the live classroom biometric kiosk without changing it.",
            "role": "ADMIN",
            "caller_name": "Admin",
            "caller_email": "demo-faculty@example.edu",
        },
        "expect_any": ["STANDBY", "AUTO", "LIVE", "kiosk"],
    },
]


def main() -> int:
    failures = 0
    for sc in SCENARIOS:
        t0 = time.time()
        r = requests.post(BRIDGE_URL, json=sc["payload"], timeout=120)
        elapsed = round(time.time() - t0, 1)
        data = r.json()
        msg = data.get("message", {})
        content = msg.get("content") or ""
        artifacts = msg.get("artifacts") or []
        tools = [tc.get("tool") for tc in msg.get("tool_calls", [])]

        ok = r.status_code == 200 and bool(content.strip())
        low = content.lower()
        for sub in sc.get("expect_substrings", []):
            if sub.lower() not in low:
                ok = False
        if sc.get("expect_any") and not any(x.lower() in low for x in sc["expect_any"]):
            ok = False
        for bad in sc.get("forbid_substrings", []):
            if bad.lower() in low:
                ok = False
        if sc.get("expect_artifacts") and not artifacts:
            ok = False

        status_label = "PASS" if ok else "FAIL"
        if not ok:
            failures += 1
        print(f"[{status_label}] {sc['name']} ({elapsed}s) | tools={tools} | artifacts={len(artifacts)}")
        if not ok:
            print(f"   CONTENT: {content[:400]}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
