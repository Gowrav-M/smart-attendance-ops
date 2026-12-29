"""Unit tests for Hermes CLI resolution and local bridge session/error handling."""

from pathlib import Path

from app.services.hermes.runtime_bridge import resolve_hermes_cli_exe
from app.services.hermes_local_bridge import _build_hermes_chat_cmd, _clean_cli_error


def test_resolve_hermes_cli_exe_prefers_pm_bin(tmp_path: Path):
    """PM-managed bin/hermes.exe must take precedence over legacy venv/Scripts/hermes.exe."""
    legacy_exe = tmp_path / "hermes-agent" / "venv" / "Scripts" / "hermes.exe"
    legacy_exe.parent.mkdir(parents=True)
    legacy_exe.write_text("", encoding="utf-8")

    assert resolve_hermes_cli_exe(tmp_path) == legacy_exe.resolve()

    pm_exe = tmp_path / "bin" / "hermes.exe"
    pm_exe.parent.mkdir(parents=True)
    pm_exe.write_text("", encoding="utf-8")

    assert resolve_hermes_cli_exe(tmp_path) == pm_exe.resolve()


def test_build_hermes_chat_cmd_session_flag_selection(tmp_path: Path):
    """Synthetic fallback session IDs must not emit -c gateway flags."""
    cmd_synthetic = _build_hermes_chat_cmd("hello", tmp_path, session_id="session-1795710480115")
    assert "-c" not in cmd_synthetic
    assert "--resume" not in cmd_synthetic

    cmd_local = _build_hermes_chat_cmd("hello", tmp_path, session_id="local-abc123")
    assert "--resume" in cmd_local
    assert "local-abc123" in cmd_local

    cmd_conv = _build_hermes_chat_cmd("hello", tmp_path, session_id="conv-abc123")
    assert "-c" in cmd_conv
    assert "conv-abc123" in cmd_conv
    assert "--create-if-missing" in cmd_conv


def test_clean_cli_error_strips_trailing_session_marker():
    """Structured error wins and trailing blank session_id: labels are stripped."""
    assert (
        _clean_cli_error(
            "Error: Gateway connection/read failed; no local fallback\n\nsession_id: ",
            1,
        )
        == "Error: Gateway connection/read failed; no local fallback"
    )
    assert (
        _clean_cli_error(
            "raw stderr\nsession_id:",
            1,
            structured_error="Gateway connection/read failed; no local fallback",
        )
        == "Gateway connection/read failed; no local fallback"
    )
