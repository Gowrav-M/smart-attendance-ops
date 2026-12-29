"""
Google Sheets Historical & Shortage Attendance Exporter.
Exports deterministic historical attendance datasets, course-wise shortage rosters,
and full 64-student subject-wise percentage matrices into Google Spreadsheets (Sheets API v4)
with yellow (<85% / <75%) highlighting, direct read/edit helpers, and Drive sharing.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.services.hermes.google.drive_sharing import extract_drive_file_id, share_drive_file
from app.services.hermes.mcp_server import (
    _get_course_info,
    do_get_ia_attendance_report,
    do_get_peak_absence_analysis,
    do_get_student_shortage_analysis,
    do_get_subject_absence_analysis,
    do_query_historical_attendance,
)

logger = logging.getLogger("hermes.google.sheets")

HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
GOOGLE_TOKEN_PATH = HERMES_HOME / "google_token.json"

_OBSIDIAN_BG = {"red": 0.11, "green": 0.098, "blue": 0.09}
_CREAM_FG = {"red": 0.98, "green": 0.973, "blue": 0.961}
_DARK_FG = {"red": 0.11, "green": 0.098, "blue": 0.09}
_YELLOW_WARNING_BG = {"red": 0.996, "green": 0.941, "blue": 0.541}   # #FEF08A (75%-85% warning)
_YELLOW_CRITICAL_BG = {"red": 0.992, "green": 0.878, "blue": 0.278}  # #FDE047 (<75% critical shortage)

_NAMED_COLORS: dict[str, dict[str, float]] = {
    "yellow": _YELLOW_WARNING_BG,
    "light_yellow": {"red": 0.996, "green": 0.976, "blue": 0.765},
    "amber": _YELLOW_CRITICAL_BG,
    "orange": {"red": 0.996, "green": 0.843, "blue": 0.667},
    "red": {"red": 0.996, "green": 0.792, "blue": 0.792},        # Soft readable red (#FECACA)
    "light_red": {"red": 0.996, "green": 0.886, "blue": 0.886},  # #FEE2E2
    "dark_red": {"red": 0.937, "green": 0.267, "blue": 0.267},   # #EF4444
    "crimson": {"red": 0.973, "green": 0.443, "blue": 0.443},    # #F87171
    "green": {"red": 0.733, "green": 0.969, "blue": 0.816},      # #BBF7D0
    "light_green": {"red": 0.863, "green": 0.988, "blue": 0.906},
    "blue": {"red": 0.749, "green": 0.859, "blue": 0.996},       # #BFDBFE
    "light_blue": {"red": 0.859, "green": 0.918, "blue": 0.996},
    "purple": {"red": 0.914, "green": 0.835, "blue": 1.0},
    "gray": {"red": 0.902, "green": 0.906, "blue": 0.922},
    "grey": {"red": 0.902, "green": 0.906, "blue": 0.922},
    "white": {"red": 1.0, "green": 1.0, "blue": 1.0},
    "clear": {"red": 1.0, "green": 1.0, "blue": 1.0},
    "none": {"red": 1.0, "green": 1.0, "blue": 1.0},
    "black": _DARK_FG,
}


def parse_google_color(color_spec: str | dict[str, Any] | None, default: dict[str, float]) -> dict[str, float]:
    """Converts named colors, #RRGGBB hex strings, or RGB dicts into Google Sheets Color objects."""
    if color_spec is None:
        return dict(default)
    if isinstance(color_spec, dict):
        return {
            "red": float(color_spec.get("red", 0.0)),
            "green": float(color_spec.get("green", 0.0)),
            "blue": float(color_spec.get("blue", 0.0)),
        }
    raw = str(color_spec).strip().lower()
    if not raw:
        return dict(default)
    norm_key = raw.replace(" ", "_").replace("-", "_")
    if norm_key in _NAMED_COLORS:
        return dict(_NAMED_COLORS[norm_key])
    hex_str = raw.lstrip("#")
    if len(hex_str) == 3 and all(c in "0123456789abcdef" for c in hex_str):
        hex_str = "".join(c * 2 for c in hex_str)
    if len(hex_str) == 6 and all(c in "0123456789abcdef" for c in hex_str):
        return {
            "red": round(int(hex_str[0:2], 16) / 255.0, 4),
            "green": round(int(hex_str[2:4], 16) / 255.0, 4),
            "blue": round(int(hex_str[4:6], 16) / 255.0, 4),
        }
    return dict(default)


def _col_letters_to_index(col_str: str) -> int:
    idx = 0
    for ch in col_str.upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def parse_a1_grid_range(sheet_id: int, range_a1: str | None) -> dict[str, Any]:
    """Parses optional A1 notation (e.g. 'C2:H65' or 'Tab!A2:L65') into a Sheets GridRange."""
    grid: dict[str, Any] = {"sheetId": sheet_id}
    if not range_a1 or not str(range_a1).strip():
        return grid
    clean = str(range_a1).strip().split("!")[-1]
    m = re.fullmatch(r"([A-Za-z]+)(\d+)(?::([A-Za-z]+)(\d+))?", clean)
    if m:
        c1, r1, c2, r2 = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        grid["startColumnIndex"] = _col_letters_to_index(c1)
        grid["startRowIndex"] = max(0, r1 - 1)
        grid["endColumnIndex"] = (_col_letters_to_index(c2) + 1) if c2 else (grid["startColumnIndex"] + 1)
        grid["endRowIndex"] = int(r2) if r2 else r1
        return grid
    m_cols = re.fullmatch(r"([A-Za-z]+):([A-Za-z]+)", clean)
    if m_cols:
        grid["startColumnIndex"] = _col_letters_to_index(m_cols.group(1))
        grid["endColumnIndex"] = _col_letters_to_index(m_cols.group(2)) + 1
    return grid


def load_google_credentials() -> Credentials | None:
    from app.services.hermes.google.oauth_creds import load_google_credentials_for_caller

    return load_google_credentials_for_caller(GOOGLE_TOKEN_PATH)


def _build_tab_style_requests(
    sheet_id: int,
    *,
    header_row_index: int,
    col_count: int,
    yellow_rows: dict[int, bool] | None = None,
    yellow_cells: list[tuple[int, int, bool]] | None = None,
    warning_color: str | dict[str, Any] | None = None,
    critical_color: str | dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Builds Sheets batchUpdate formatting requests for a tab:
    - Freeze through header row, dark obsidian header fill with bold cream text
    - Configurable warning/critical highlight colors on shortage rows or individual cells
    - Auto-resize columns
    """
    warn_bg = parse_google_color(warning_color, _YELLOW_WARNING_BG)
    crit_bg = parse_google_color(critical_color or warning_color, _YELLOW_CRITICAL_BG)
    reqs: list[dict[str, Any]] = [
        {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet_id,
                    "gridProperties": {"frozenRowCount": header_row_index + 1},
                },
                "fields": "gridProperties.frozenRowCount",
            }
        },
        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": header_row_index,
                    "endRowIndex": header_row_index + 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": col_count,
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": _OBSIDIAN_BG,
                        "textFormat": {"foregroundColor": _CREAM_FG, "bold": True},
                        "verticalAlignment": "MIDDLE",
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,verticalAlignment)",
            }
        },
    ]

    for row_idx, is_critical in sorted((yellow_rows or {}).items()):
        reqs.append({
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": row_idx,
                    "endRowIndex": row_idx + 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": col_count,
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": crit_bg if is_critical else warn_bg,
                        "textFormat": {"foregroundColor": _DARK_FG, "bold": bool(is_critical)},
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat)",
            }
        })

    for row_idx, col_idx, is_critical in (yellow_cells or []):
        reqs.append({
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": row_idx,
                    "endRowIndex": row_idx + 1,
                    "startColumnIndex": col_idx,
                    "endColumnIndex": col_idx + 1,
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": crit_bg if is_critical else warn_bg,
                        "textFormat": {"foregroundColor": _DARK_FG, "bold": bool(is_critical)},
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat)",
            }
        })

    reqs.append({
        "autoResizeDimensions": {
            "dimensions": {
                "sheetId": sheet_id,
                "dimension": "COLUMNS",
                "startIndex": 0,
                "endIndex": col_count,
            }
        }
    })
    return reqs


def _build_ia_matrix_payload(
    data: dict[str, Any],
    *,
    institution: str,
    department: str,
    assessment_period: str,
    highlight_shortage: bool = True,
    highlight_scope: str = "cells",
) -> tuple[list[list[Any]], list[list[Any]], list[list[Any]], dict[int, bool], dict[int, bool], list[tuple[int, int, bool]], list[str]]:
    """Builds Executive_Summary, Shortage_Students_List, and Complete_Roster (all 64 students x all subjects)."""
    exec_rows: list[list[Any]] = [
        ["MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA"],
        [f"DEPARTMENT OF {department.upper()} — 5th SEMESTER SECTION A"],
        [f"OFFICIAL {assessment_period.upper()} SUBJECT-WISE ATTENDANCE & SHORTAGE MATRIX"],
        [],
        ["Total Enrolled Students", data["total_students"]],
        ["Total Conducted Lectures", data["total_classes_conducted"]],
        ["Students with Critical Shortage (<75%)", data["unique_students_in_critical_shortage"]],
        ["Students with Any Subject Below 85%", data["unique_students_in_any_shortage"]],
        [],
        ["Course Code", "Course Name", "Conducted", "Average %", "Critical (<75%)", "Warning (75-85%)", "Total Shortage"],
    ]
    for s in data["subject_summaries"]:
        exec_rows.append([
            s["original_subject_code"],
            s["subject_name"],
            s["classes_conducted"],
            f"{s['average_attendance_percentage']}%",
            s["critical_shortage_count"],
            s["warning_shortage_count"],
            s["total_shortage_count"],
        ])

    crit_rows: list[list[Any]] = [
        ["ATTENDANCE SHORTAGE LIST (<85% WARNING & <75% CRITICAL DETENTION RISK)"],
        ["VTU Clause 22OB4.3: Yellow highlight marks <85% shortage; brighter yellow bold marks <75% detention risk."],
        [],
        ["USN", "Student Name", "Subject Code", "Subject Name", "Attended", "Conducted", "Attendance %", "Status", "Classes Needed for 85%"],
    ]
    crit_yellow: dict[int, bool] = {}
    for s in data["subject_summaries"]:
        for st in s["critical_shortage_students"] + s["warning_shortage_students"]:
            deficit = max(0, int(((0.85 * st["conducted"]) - st["attended"]) / 0.15 + 0.9999))
            pct = float(st["percentage"])
            idx = len(crit_rows)
            crit_rows.append([
                st["usn"],
                st["name"],
                s["original_subject_code"],
                s["subject_name"],
                st["attended"],
                st["conducted"],
                f"{pct}%",
                "CRITICAL (<75%)" if pct < 75.0 else "WARNING (75-85%)",
                deficit,
            ])
            if highlight_shortage:
                crit_yellow[idx] = pct < 75.0

    headers = ["USN", "Student Name"]
    for s in data["subject_summaries"]:
        headers.append(f"{s['original_subject_code']} ({s['classes_conducted']})")
    headers.extend(["Total Conducted", "Total Attended", "Overall %", "VTU Status"])

    roster_rows: list[list[Any]] = [headers]
    roster_yellow_rows: dict[int, bool] = {}
    roster_yellow_cells: list[tuple[int, int, bool]] = []
    num_subj = len(data["subject_summaries"])

    for st in data["student_summaries"]:
        row: list[Any] = [st["usn"], st["name"]]
        row_idx = len(roster_rows)
        for s_idx, s in enumerate(data["subject_summaries"]):
            s_rec = st["subjects"].get(s["subject_code"], {})
            s_pct = float(s_rec.get("percentage", 0.0) or 0.0)
            row.append(f"{s_rec.get('attended', 0)}/{s_rec.get('conducted', s['classes_conducted'])} ({s_pct}%)")
            if highlight_shortage and s_pct < 85.0:
                roster_yellow_cells.append((row_idx, 2 + s_idx, s_pct < 75.0))

        elig = "ELIGIBLE (>=85%)"
        if st["has_critical_shortage"]:
            elig = "CRITICAL (<75%)"
        elif st["has_warning_shortage"]:
            elig = "WARNING (75-85%)"

        ov_pct = float(st.get("overall_percentage") or 0.0)
        row.extend([st["total_conducted"], st["total_attended"], f"{ov_pct}%", elig])
        roster_rows.append(row)

        if highlight_shortage and (st["has_critical_shortage"] or st["has_warning_shortage"] or ov_pct < 85.0):
            scope_norm = (highlight_scope or "cells").strip().lower()
            if scope_norm in ("rows", "both") and ov_pct < 85.0:
                roster_yellow_rows[row_idx] = ov_pct < 75.0
            if scope_norm in ("cells", "both"):
                if ov_pct < 85.0:
                    roster_yellow_cells.append((row_idx, 2 + num_subj + 2, ov_pct < 75.0))
                if st["has_critical_shortage"] or st["has_warning_shortage"] or ov_pct < 85.0:
                    roster_yellow_cells.append((row_idx, 2 + num_subj + 3, bool(st["has_critical_shortage"])))

    return exec_rows, crit_rows, roster_rows, crit_yellow, roster_yellow_rows, roster_yellow_cells, headers


class HistoricalSheetsExporter:
    """
    Creates, reads, updates, styles, and shares Google Sheets with deterministic attendance data,
    all-student subject-wise percentages, yellow <85% shortage highlights, and Drive link/user sharing.
    """

    def __init__(self, creds: Credentials | None = None) -> None:
        self.creds = creds or load_google_credentials()

    def _share_outputs(
        self,
        spreadsheet_id: str,
        *,
        share_anyone_role: str | None = None,
        share_with_email: str | None = None,
    ) -> dict[str, Any] | None:
        shared_records: list[dict[str, Any]] = []
        if share_with_email:
            for raw_addr in str(share_with_email).split(","):
                addr = raw_addr.strip()
                if "@" in addr:
                    shared_records.append(
                        share_drive_file(
                            self.creds,
                            spreadsheet_id,
                            role=share_anyone_role or "writer",
                            share_type="user",
                            email_address=addr,
                        )
                    )
        if share_anyone_role and not share_with_email:
            shared_records.append(
                share_drive_file(
                    self.creds,
                    spreadsheet_id,
                    role=share_anyone_role,
                    share_type="anyone",
                )
            )
        elif share_anyone_role and share_with_email:
            # Grant requested anyone-with-link access alongside explicit email share
            shared_records.append(
                share_drive_file(
                    self.creds,
                    spreadsheet_id,
                    role=share_anyone_role,
                    share_type="anyone",
                )
            )
        if not shared_records:
            return None
        primary = dict(shared_records[0])
        if len(shared_records) > 1:
            primary["all_permissions"] = shared_records
            primary["access_summary"] = "; ".join(r.get("access_summary", "") for r in shared_records)
        return primary

    def _apply_styling(self, sheets_service: Any, spreadsheet_id: str, requests: list[dict[str, Any]]) -> None:
        if not requests:
            return
        try:
            sheets_service.spreadsheets().batchUpdate(
                spreadsheetId=spreadsheet_id,
                body={"requests": requests},
            ).execute()
        except Exception as exc:
            logger.warning("Non-fatal Sheets formatting warning for %s: %s", spreadsheet_id, exc)

    def read_sheet_values(self, spreadsheet_id: str, range_a1: str = "A1:Z100") -> dict[str, Any]:
        """Reads metadata, tab names, and cell values from an existing Google Sheet."""
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Sheets read.")
        clean_id = extract_drive_file_id(spreadsheet_id)
        sheets_service = build("sheets", "v4", credentials=self.creds)
        meta = sheets_service.spreadsheets().get(spreadsheetId=clean_id).execute()
        sheet_titles = [s["properties"]["title"] for s in meta.get("sheets", [])]
        effective_range = range_a1 if "!" in range_a1 else (f"{sheet_titles[0]}!{range_a1}" if sheet_titles else range_a1)
        val_res = sheets_service.spreadsheets().values().get(
            spreadsheetId=clean_id,
            range=effective_range,
        ).execute()
        return {
            "status": "SUCCESS",
            "spreadsheet_id": clean_id,
            "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{clean_id}/edit",
            "title": (meta.get("properties") or {}).get("title"),
            "sheets": sheet_titles,
            "range": val_res.get("range", effective_range),
            "values": val_res.get("values", []),
        }

    def update_sheet_cells(
        self,
        spreadsheet_id: str,
        range_a1: str,
        values: list[list[Any]],
        *,
        highlight_yellow: bool = False,
    ) -> dict[str, Any]:
        """Directly updates values in an existing Google Sheet via Sheets API v4 (no browser login needed)."""
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Sheets update.")
        clean_id = extract_drive_file_id(spreadsheet_id)
        sheets_service = build("sheets", "v4", credentials=self.creds)
        upd = sheets_service.spreadsheets().values().update(
            spreadsheetId=clean_id,
            range=range_a1,
            valueInputOption="USER_ENTERED",
            body={"values": values},
        ).execute()

        return {
            "status": "SUCCESS",
            "spreadsheet_id": clean_id,
            "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{clean_id}/edit",
            "updated_range": upd.get("updatedRange"),
            "updated_rows": upd.get("updatedRows"),
            "updated_columns": upd.get("updatedColumns"),
            "updated_cells": upd.get("updatedCells"),
            "highlight_yellow": highlight_yellow,
        }

    def format_sheet(
        self,
        spreadsheet_id: str,
        *,
        sheet_name: str | None = None,
        range_a1: str | None = None,
        background_color: str | dict[str, Any] | None = None,
        text_color: str | dict[str, Any] | None = None,
        bold: bool | None = None,
        italic: bool | None = None,
        font_size: int | None = None,
        horizontal_alignment: str | None = None,
        clear_background: bool = False,
        freeze_rows: int | None = None,
        auto_resize_columns: bool = False,
        highlight_below_pct: float | None = None,
        critical_below_pct: float | None = None,
        warning_color: str | dict[str, Any] | None = "yellow",
        critical_color: str | dict[str, Any] | None = "red",
        highlight_scope: str = "cells",
        raw_requests: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """
        Applies arbitrary formatting, color fills, text styles, threshold highlighting
        (cell-only or row-level, in any named or hex color), or raw Sheets batchUpdate requests
        to any existing Google Sheet.
        """
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Sheets formatting.")
        clean_id = extract_drive_file_id(spreadsheet_id)
        sheets_service = build("sheets", "v4", credentials=self.creds)
        meta = sheets_service.spreadsheets().get(spreadsheetId=clean_id).execute()
        sheets_meta = meta.get("sheets", [])
        if not sheets_meta:
            raise ValueError(f"No tabs found in spreadsheet '{clean_id}'.")

        target_tab_name = sheet_name
        if not target_tab_name and range_a1 and "!" in range_a1:
            target_tab_name = range_a1.split("!", 1)[0].strip().strip("'")

        chosen_sheet = next(
            (s for s in sheets_meta if target_tab_name and s["properties"]["title"].lower() == target_tab_name.lower()),
            sheets_meta[0],
        )
        sid = int(chosen_sheet["properties"]["sheetId"])
        tab_title = str(chosen_sheet["properties"]["title"])

        reqs: list[dict[str, Any]] = []
        if clear_background:
            clear_grid = parse_a1_grid_range(sid, range_a1)
            if "startRowIndex" not in clear_grid and highlight_below_pct is not None:
                clear_grid["startRowIndex"] = 1  # Preserve header styling unless explicit range requested
            reqs.append({
                "repeatCell": {
                    "range": clear_grid,
                    "cell": {"userEnteredFormat": {"backgroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0}}},
                    "fields": "userEnteredFormat.backgroundColor",
                }
            })

        if any(x is not None for x in (background_color, text_color, bold, italic, font_size, horizontal_alignment)):
            fmt: dict[str, Any] = {}
            fields: list[str] = []
            if background_color is not None:
                fmt["backgroundColor"] = parse_google_color(background_color, {"red": 1.0, "green": 1.0, "blue": 1.0})
                fields.append("userEnteredFormat.backgroundColor")
            tf: dict[str, Any] = {}
            if text_color is not None:
                tf["foregroundColor"] = parse_google_color(text_color, _DARK_FG)
                fields.append("userEnteredFormat.textFormat.foregroundColor")
            if bold is not None:
                tf["bold"] = bool(bold)
                fields.append("userEnteredFormat.textFormat.bold")
            if italic is not None:
                tf["italic"] = bool(italic)
                fields.append("userEnteredFormat.textFormat.italic")
            if font_size is not None:
                tf["fontSize"] = int(font_size)
                fields.append("userEnteredFormat.textFormat.fontSize")
            if tf:
                fmt["textFormat"] = tf
            if horizontal_alignment is not None:
                fmt["horizontalAlignment"] = str(horizontal_alignment).strip().upper()
                fields.append("userEnteredFormat.horizontalAlignment")
            reqs.append({
                "repeatCell": {
                    "range": parse_a1_grid_range(sid, range_a1),
                    "cell": {"userEnteredFormat": fmt},
                    "fields": ",".join(fields),
                }
            })

        highlighted_cells = 0
        if highlight_below_pct is not None:
            warn_thresh = float(highlight_below_pct)
            crit_thresh = float(critical_below_pct) if critical_below_pct is not None else min(75.0, warn_thresh)
            warn_bg = parse_google_color(warning_color, _YELLOW_WARNING_BG)
            crit_bg = parse_google_color(critical_color or warning_color, _YELLOW_CRITICAL_BG)
            read_range = range_a1 if (range_a1 and "!" in range_a1) else f"'{tab_title}'!{range_a1 or 'A1:Z200'}"
            val_res = sheets_service.spreadsheets().values().get(
                spreadsheetId=clean_id,
                range=read_range,
            ).execute()
            rows_vals = val_res.get("values", [])
            base_grid = parse_a1_grid_range(sid, range_a1)
            row_offset = int(base_grid.get("startRowIndex", 0))
            col_offset = int(base_grid.get("startColumnIndex", 0))
            scope_norm = (highlight_scope or "cells").strip().lower()
            max_cols = max((len(r) for r in rows_vals), default=1) + col_offset

            for r_i, row_vals in enumerate(rows_vals):
                abs_row = row_offset + r_i
                if abs_row == 0 and "startRowIndex" not in base_grid:
                    continue
                row_crit = False
                row_warn = False
                for c_i, cell_val in enumerate(row_vals):
                    raw_s = str(cell_val or "").strip()
                    pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", raw_s)
                    if not pct_match:
                        continue
                    pct_num = float(pct_match.group(1))
                    if pct_num < warn_thresh:
                        is_crit = pct_num < crit_thresh
                        row_crit = row_crit or is_crit
                        row_warn = True
                        if scope_norm in ("cells", "both"):
                            highlighted_cells += 1
                            reqs.append({
                                "repeatCell": {
                                    "range": {
                                        "sheetId": sid,
                                        "startRowIndex": abs_row,
                                        "endRowIndex": abs_row + 1,
                                        "startColumnIndex": col_offset + c_i,
                                        "endColumnIndex": col_offset + c_i + 1,
                                    },
                                    "cell": {
                                        "userEnteredFormat": {
                                            "backgroundColor": crit_bg if is_crit else warn_bg,
                                            "textFormat": {"foregroundColor": _DARK_FG, "bold": bool(is_crit)},
                                        }
                                    },
                                    "fields": "userEnteredFormat(backgroundColor,textFormat)",
                                }
                            })
                if scope_norm in ("rows", "both") and row_warn:
                    reqs.append({
                        "repeatCell": {
                            "range": {
                                "sheetId": sid,
                                "startRowIndex": abs_row,
                                "endRowIndex": abs_row + 1,
                                "startColumnIndex": col_offset,
                                "endColumnIndex": max_cols,
                            },
                            "cell": {
                                "userEnteredFormat": {
                                    "backgroundColor": crit_bg if row_crit else warn_bg,
                                    "textFormat": {"foregroundColor": _DARK_FG, "bold": bool(row_crit)},
                                }
                            },
                            "fields": "userEnteredFormat(backgroundColor,textFormat)",
                        }
                    })

        if freeze_rows is not None:
            reqs.append({
                "updateSheetProperties": {
                    "properties": {"sheetId": sid, "gridProperties": {"frozenRowCount": int(freeze_rows)}},
                    "fields": "gridProperties.frozenRowCount",
                }
            })
        if auto_resize_columns:
            reqs.append({
                "autoResizeDimensions": {
                    "dimensions": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": 0, "endIndex": 20}
                }
            })
        if raw_requests:
            reqs.extend(raw_requests)

        if reqs:
            sheets_service.spreadsheets().batchUpdate(
                spreadsheetId=clean_id,
                body={"requests": reqs},
            ).execute()

        return {
            "status": "SUCCESS",
            "spreadsheet_id": clean_id,
            "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{clean_id}/edit",
            "sheet_name": tab_title,
            "sheet_id": sid,
            "requests_applied": len(reqs),
            "highlighted_cells": highlighted_cells,
        }

    def google_workspace_batch_update(
        self,
        service: str,
        file_id: str,
        requests: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Executes raw batchUpdate requests directly against Google Sheets, Docs, or Slides API."""
        if not self.creds:
            raise RuntimeError("Google OAuth token not found.")
        clean_id = extract_drive_file_id(file_id)
        svc_norm = (service or "").strip().lower()
        if svc_norm in ("sheet", "sheets", "spreadsheet", "spreadsheets"):
            api = build("sheets", "v4", credentials=self.creds)
            resp = api.spreadsheets().batchUpdate(spreadsheetId=clean_id, body={"requests": requests}).execute()
            url = f"https://docs.google.com/spreadsheets/d/{clean_id}/edit"
        elif svc_norm in ("doc", "docs", "document", "documents"):
            api = build("docs", "v1", credentials=self.creds)
            resp = api.documents().batchUpdate(documentId=clean_id, body={"requests": requests}).execute()
            url = f"https://docs.google.com/document/d/{clean_id}/edit"
        elif svc_norm in ("slide", "slides", "presentation", "presentations"):
            api = build("slides", "v1", credentials=self.creds)
            resp = api.presentations().batchUpdate(presentationId=clean_id, body={"requests": requests}).execute()
            url = f"https://docs.google.com/presentation/d/{clean_id}/edit"
        else:
            raise ValueError(f"Unsupported Google Workspace service '{service}'. Use 'sheets', 'docs', or 'slides'.")

        return {
            "status": "SUCCESS",
            "service": svc_norm,
            "file_id": clean_id,
            "file_url": url,
            "replies_count": len(resp.get("replies", [])),
        }

    def export_attendance_register(
        self,
        start_date: str = "2026-09-01",
        end_date: str | None = None,
        institution: str = "Maharaja Institute of Technology Thandavapura",
        department: str = "CSE (Artificial Intelligence & Machine Learning)",
        course_code: str | None = None,
        highlight_shortage: bool = True,
        highlight_scope: str = "cells",
        warning_color: str = "yellow",
        critical_color: str = "amber",
        share_anyone_role: str | None = None,
        share_with_email: str | None = None,
    ) -> dict[str, Any]:
        """
        Creates a comprehensive multi-tab Google Sheet containing:
        - Subject_Summary (with true distinct conducted_classes count and zero fixture courses)
        - Student_Subjectwise_Roster (all 64 students x all subjects, <85% highlighted yellow)
        - Shortage_Students_List (<85% warning & <75% critical highlighted yellow)
        - Peak_Absences
        """
        from app.services.hermes.attendance_query_service import get_current_ist_date
        end_date = end_date or get_current_ist_date().strftime("%Y-%m-%d")
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Sheets export.")

        if course_code:
            return self.export_course_shortage_sheet(
                course_code=course_code,
                threshold_percentage=85.0,
                include_all_students=True,
                highlight_shortage=highlight_shortage,
                share_anyone_role=share_anyone_role,
                share_with_email=share_with_email,
                institution=institution,
                department=department,
            )

        sheets_service = build("sheets", "v4", credentials=self.creds)
        title = f"{institution} - Attendance Register & Student Shortage Matrix ({start_date} to {end_date})"

        ia_data = do_get_ia_attendance_report("1st IA")
        has_ia_matrix = "error" not in ia_data and bool(ia_data.get("student_summaries"))

        sheet_defs = [
            {"properties": {"title": "Subject_Summary", "gridProperties": {"rowCount": 40, "columnCount": 10}}},
            {"properties": {"title": "Peak_Absences", "gridProperties": {"rowCount": 60, "columnCount": 8}}},
        ]
        if has_ia_matrix:
            sheet_defs.insert(0, {"properties": {"title": "Student_Subjectwise_Roster", "gridProperties": {"rowCount": 90, "columnCount": 16}}})
            sheet_defs.insert(1, {"properties": {"title": "Shortage_Students_List", "gridProperties": {"rowCount": 80, "columnCount": 10}}})

        spreadsheet = sheets_service.spreadsheets().create(body={"properties": {"title": title}, "sheets": sheet_defs}).execute()
        spreadsheet_id = spreadsheet["spreadsheetId"]
        spreadsheet_url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"
        sheet_ids = {s["properties"]["title"]: s["properties"]["sheetId"] for s in spreadsheet.get("sheets", [])}

        subj_res = do_get_subject_absence_analysis(start_date, end_date, subject_code=course_code)
        peak_res = do_get_peak_absence_analysis(start_date, end_date, subject_code=course_code)
        hist_res = do_query_historical_attendance(start_date, end_date, subject_code=course_code, limit=20)
        hist_summary = hist_res.get("summary") or {}
        overall_pct = hist_res.get("attendance_percentage", hist_summary.get("overall_compliance_percentage", 0.0))
        total_records = hist_res.get("total_records", hist_summary.get("total_attendance_records", 0))

        subj_rows: list[list[Any]] = [
            ["Institution", institution],
            ["Department", department],
            ["Date Range", f"{start_date} to {end_date}"],
            ["Overall Attendance Rate", f"{overall_pct}%"],
            ["Total Scanned Records", total_records],
            [],
            ["Course Code", "Course Name", "Faculty", "Conducted Classes", "Total Scans", "Present", "Excused", "Absent", "Attendance %", "VTU Status"],
        ]
        subj_yellow_rows: dict[int, bool] = {}
        for s in subj_res.get("subjects", []):
            code = str(s.get("subject_code") or "")
            c_info = _get_course_info(code)
            pct = float(s.get("compliance_pct") if s.get("compliance_pct") is not None else (s.get("attendance_percentage") or 0.0))
            cond = s.get("conducted_classes") or max(1, round((s.get("total_records") or 0) / 64))
            status_lbl = "ALERT (<75%)" if pct < 75.0 else ("WARNING (75-85%)" if pct < 85.0 else "COMPLIANT (>=85%)")
            row_idx = len(subj_rows)
            subj_rows.append([
                code,
                s.get("subject_name") or c_info.get("name", code),
                s.get("faculty") or c_info.get("faculty", "MIT Faculty"),
                cond,
                s.get("total_records", 0),
                s.get("present_count", 0),
                s.get("excused_count", 0),
                s.get("absent_count", 0),
                f"{pct}%",
                status_lbl,
            ])
            if highlight_shortage and pct < 85.0:
                subj_yellow_rows[row_idx] = pct < 75.0

        peak_rows: list[list[Any]] = [
            ["Peak Absenteeism & Outlier Investigation", f"{start_date} to {end_date}"],
            [],
            ["Date", "Day of Week", "Absent Students", "Present Students", "Total Scanned", "Attendance %", "Conducted Periods"],
        ]
        peak_yellow_rows: dict[int, bool] = {}
        for p in peak_res.get("top_peak_absence_dates", []):
            pct = float(p.get("attendance_percentage") or 0.0)
            row_idx = len(peak_rows)
            peak_rows.append([
                p.get("date"),
                p.get("day_name") or "",
                p.get("absent_count", 0),
                p.get("present_count", 0),
                p.get("total_scans", 0),
                f"{pct}%",
                p.get("conducted_periods", 0),
            ])
            if highlight_shortage and pct < 85.0:
                peak_yellow_rows[row_idx] = pct < 75.0

        val_data: list[dict[str, Any]] = [
            {"range": "Subject_Summary!A1", "values": subj_rows},
            {"range": "Peak_Absences!A1", "values": peak_rows},
        ]
        style_reqs: list[dict[str, Any]] = []

        if has_ia_matrix:
            _, crit_rows, roster_rows, crit_yellow, roster_yrows, roster_ycells, roster_headers = _build_ia_matrix_payload(
                ia_data,
                institution=institution,
                department=department,
                assessment_period="1st IA",
                highlight_shortage=highlight_shortage,
                highlight_scope=highlight_scope,
            )
            val_data.extend([
                {"range": "Student_Subjectwise_Roster!A1", "values": roster_rows},
                {"range": "Shortage_Students_List!A1", "values": crit_rows},
            ])
            style_reqs.extend(_build_tab_style_requests(
                sheet_ids["Student_Subjectwise_Roster"],
                header_row_index=0,
                col_count=len(roster_headers),
                yellow_rows=roster_yrows,
                yellow_cells=roster_ycells,
                warning_color=warning_color,
                critical_color=critical_color,
            ))
            style_reqs.extend(_build_tab_style_requests(
                sheet_ids["Shortage_Students_List"],
                header_row_index=3,
                col_count=9,
                yellow_rows=crit_yellow,
                warning_color=warning_color,
                critical_color=critical_color,
            ))

        sheets_service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"valueInputOption": "USER_ENTERED", "data": val_data},
        ).execute()

        if "Subject_Summary" in sheet_ids:
            style_reqs.extend(_build_tab_style_requests(
                sheet_ids["Subject_Summary"],
                header_row_index=6,
                col_count=10,
                yellow_rows=subj_yellow_rows,
            ))
        if "Peak_Absences" in sheet_ids:
            style_reqs.extend(_build_tab_style_requests(
                sheet_ids["Peak_Absences"],
                header_row_index=2,
                col_count=7,
                yellow_rows=peak_yellow_rows,
            ))
        self._apply_styling(sheets_service, spreadsheet_id, style_reqs)

        sharing = self._share_outputs(
            spreadsheet_id,
            share_anyone_role=share_anyone_role,
            share_with_email=share_with_email,
        )
        logger.info("Successfully generated historical attendance Google Sheet: %s", spreadsheet_url)
        res: dict[str, Any] = {
            "status": "SUCCESS",
            "spreadsheet_id": spreadsheet_id,
            "spreadsheet_url": spreadsheet_url,
            "title": title,
            "date_range": {"start": start_date, "end": end_date},
            "total_subjects": len(subj_res.get("subjects", [])),
            "total_students": ia_data.get("total_students", 64) if has_ia_matrix else None,
            "exported_at_utc": datetime.now(UTC).isoformat(),
        }
        if sharing:
            res["sharing"] = sharing
        return res

    def export_course_shortage_sheet(
        self,
        course_code: str | None = "BCS 501",
        threshold_percentage: float = 85.0,
        include_all_students: bool = True,
        highlight_shortage: bool = True,
        highlight_scope: str = "cells",
        warning_color: str = "yellow",
        critical_color: str = "amber",
        share_anyone_role: str | None = None,
        share_with_email: str | None = None,
        institution: str = "Maharaja Institute of Technology Thandavapura",
        department: str = "CSE (Artificial Intelligence & Machine Learning)",
    ) -> dict[str, Any]:
        """
        Exports a course-level or all-subject shortage Google Sheet with configurable shortage highlighting
        and optional Drive link/user sharing.
        """
        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Sheets export.")

        if not course_code:
            return self.export_ia1_shortage_sheet(
                assessment_period="1st IA",
                institution=institution,
                department=department,
                highlight_shortage=highlight_shortage,
                highlight_scope=highlight_scope,
                warning_color=warning_color,
                critical_color=critical_color,
                share_anyone_role=share_anyone_role,
                share_with_email=share_with_email,
            )

        sh = do_get_student_shortage_analysis(
            course_code=course_code,
            threshold_percentage=threshold_percentage,
        )
        c_code = sh.get("course_code", course_code)
        c_name = sh.get("course_name", course_code)
        faculty = sh.get("faculty", "MIT Faculty")
        shortage_students = sh.get("critical_detention_risk_students") or sh.get("shortage_students") or []
        all_students = sh.get("all_students") or shortage_students

        sheets_service = build("sheets", "v4", credentials=self.creds)
        title = f"{institution} - {c_code} Attendance & Shortage List"
        sheet_defs = [
            {"properties": {"title": "Shortage_List", "gridProperties": {"rowCount": max(30, len(shortage_students) + 15), "columnCount": 9}}},
        ]
        if include_all_students:
            sheet_defs.append(
                {"properties": {"title": "Course_Roster", "gridProperties": {"rowCount": max(80, len(all_students) + 15), "columnCount": 9}}}
            )

        spreadsheet = sheets_service.spreadsheets().create(
            body={"properties": {"title": title}, "sheets": sheet_defs}
        ).execute()
        spreadsheet_id = spreadsheet["spreadsheetId"]
        spreadsheet_url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"
        sheet_ids = {s["properties"]["title"]: s["properties"]["sheetId"] for s in spreadsheet.get("sheets", [])}

        headers = ["USN", "Student Name", "Attended", "Conducted", "Attendance %", "Classes Needed", "VTU Status", "Eligibility"]
        shortage_rows: list[list[Any]] = [
            [f"{institution} — {c_code} ({c_name})"],
            [f"Department: {department} | Faculty: {faculty} | Threshold: <{threshold_percentage}% (Shortage Highlighted Yellow)"],
            [f"Total Enrolled: {sh.get('total_enrolled', len(all_students))} | Compliant: {sh.get('compliant_count', 0)} | Shortage: {len(shortage_students)}"],
            [],
            headers,
        ]
        shortage_yellow: dict[int, bool] = {}
        if not shortage_students:
            shortage_rows.append(["No students below threshold", "", 0, 0, "100%", 0, "COMPLIANT", "ELIGIBLE"])
        else:
            for st in shortage_students:
                pct = float(st.get("current_percentage") or 0.0)
                idx = len(shortage_rows)
                shortage_rows.append([
                    st.get("student_id"),
                    st.get("student_name"),
                    st.get("attended", 0),
                    st.get("conducted", 0),
                    f"{pct}%",
                    st.get("consecutive_needed", 0),
                    st.get("status_label", "SHORTAGE"),
                    st.get("examination_eligibility", "SHORTAGE"),
                ])
                if highlight_shortage:
                    shortage_yellow[idx] = pct < 75.0

        val_data: list[dict[str, Any]] = [{"range": "Shortage_List!A1", "values": shortage_rows}]
        roster_yellow: dict[int, bool] = {}
        if include_all_students:
            roster_rows: list[list[Any]] = [
                [f"{institution} — Complete {c_code} ({c_name}) Roster"],
                [f"Faculty: {faculty} | Yellow = Below {threshold_percentage}% Shortage | Darker Yellow = Critical <75%"],
                [],
                headers,
            ]
            for st in all_students:
                pct = float(st.get("current_percentage") or 0.0)
                idx = len(roster_rows)
                roster_rows.append([
                    st.get("student_id"),
                    st.get("student_name"),
                    st.get("attended", 0),
                    st.get("conducted", 0),
                    f"{pct}%",
                    st.get("consecutive_needed", 0),
                    st.get("status_label", ""),
                    st.get("examination_eligibility", ""),
                ])
                if highlight_shortage and pct < threshold_percentage:
                    roster_yellow[idx] = pct < 75.0
            val_data.append({"range": "Course_Roster!A1", "values": roster_rows})

        sheets_service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"valueInputOption": "USER_ENTERED", "data": val_data},
        ).execute()

        style_reqs = _build_tab_style_requests(
            sheet_ids["Shortage_List"],
            header_row_index=4,
            col_count=len(headers),
            yellow_rows=shortage_yellow,
            warning_color=warning_color,
            critical_color=critical_color,
        )
        if include_all_students and "Course_Roster" in sheet_ids:
            style_reqs.extend(_build_tab_style_requests(
                sheet_ids["Course_Roster"],
                header_row_index=3,
                col_count=len(headers),
                yellow_rows=roster_yellow if highlight_scope != "cells" else None,
                yellow_cells=[(idx, 4, is_crit) for idx, is_crit in roster_yellow.items()] if highlight_scope == "cells" else None,
                warning_color=warning_color,
                critical_color=critical_color,
            ))
        self._apply_styling(sheets_service, spreadsheet_id, style_reqs)

        sharing = self._share_outputs(
            spreadsheet_id,
            share_anyone_role=share_anyone_role,
            share_with_email=share_with_email,
        )
        logger.info("Successfully exported course shortage Google Sheet (%s): %s", c_code, spreadsheet_url)
        res: dict[str, Any] = {
            "status": "SUCCESS",
            "spreadsheet_id": spreadsheet_id,
            "spreadsheet_url": spreadsheet_url,
            "title": title,
            "course_code": c_code,
            "course_name": c_name,
            "total_enrolled": sh.get("total_enrolled", len(all_students)),
            "shortage_count": len(shortage_students),
            "rows_exported": len(all_students) if include_all_students else len(shortage_students),
            "highlight_shortage": highlight_shortage,
            "exported_at_utc": datetime.now(UTC).isoformat(),
        }
        if sharing:
            res["sharing"] = sharing
        return res

    def export_ia1_shortage_sheet(
        self,
        assessment_period: str = "1st IA",
        institution: str = "Maharaja Institute of Technology Thandavapura",
        department: str = "CSE (Artificial Intelligence & Machine Learning)",
        highlight_shortage: bool = True,
        highlight_scope: str = "cells",
        warning_color: str = "yellow",
        critical_color: str = "amber",
        share_anyone_role: str | None = None,
        share_with_email: str | None = None,
    ) -> dict[str, Any]:
        """
        Creates a structured Google Sheet populated with all 64 students x all 6 subjects:
        - Tab 1: Complete_Roster (all 64 students x 6 subjects; configurable cell-only or row highlighting & colors)
        - Tab 2: Shortage_Students_List (<75% critical + 75-85% warning rows)
        - Tab 3: Executive_Summary
        """
        data = do_get_ia_attendance_report(assessment_period)
        if "error" in data:
            raise RuntimeError(f"Failed to fetch IA attendance report: {data}")

        if not self.creds:
            raise RuntimeError("Google OAuth token not found for Sheets export.")

        sheets_service = build("sheets", "v4", credentials=self.creds)
        title = f"{institution} - All Students Subject-Wise Attendance & Shortage (<85% Highlighted)"
        body = {
            "properties": {"title": title},
            "sheets": [
                {"properties": {"title": "Complete_Roster", "gridProperties": {"rowCount": 90, "columnCount": 25}}},
                {"properties": {"title": "Shortage_Students_List", "gridProperties": {"rowCount": 80, "columnCount": 10}}},
                {"properties": {"title": "Executive_Summary", "gridProperties": {"rowCount": 30, "columnCount": 10}}},
            ],
        }

        spreadsheet = sheets_service.spreadsheets().create(body=body).execute()
        spreadsheet_id = spreadsheet["spreadsheetId"]
        spreadsheet_url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"
        sheet_ids = {s["properties"]["title"]: s["properties"]["sheetId"] for s in spreadsheet.get("sheets", [])}

        exec_rows, crit_rows, roster_rows, crit_yellow, roster_yellow_rows, roster_yellow_cells, headers = _build_ia_matrix_payload(
            data,
            institution=institution,
            department=department,
            assessment_period=assessment_period,
            highlight_shortage=highlight_shortage,
            highlight_scope=highlight_scope,
        )

        val_data = [
            {"range": "Complete_Roster!A1", "values": roster_rows},
            {"range": "Shortage_Students_List!A1", "values": crit_rows},
            {"range": "Executive_Summary!A1", "values": exec_rows},
        ]
        sheets_service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"valueInputOption": "USER_ENTERED", "data": val_data},
        ).execute()

        style_reqs = (
            _build_tab_style_requests(
                sheet_ids["Complete_Roster"],
                header_row_index=0,
                col_count=len(headers),
                yellow_rows=roster_yellow_rows,
                yellow_cells=roster_yellow_cells,
                warning_color=warning_color,
                critical_color=critical_color,
            )
            + _build_tab_style_requests(
                sheet_ids["Shortage_Students_List"],
                header_row_index=3,
                col_count=9,
                yellow_rows=crit_yellow,
                warning_color=warning_color,
                critical_color=critical_color,
            )
            + _build_tab_style_requests(sheet_ids["Executive_Summary"], header_row_index=9, col_count=7)
        )
        self._apply_styling(sheets_service, spreadsheet_id, style_reqs)

        sharing = self._share_outputs(
            spreadsheet_id,
            share_anyone_role=share_anyone_role,
            share_with_email=share_with_email,
        )
        logger.info("Successfully exported all-student subject-wise Google Sheet: %s", spreadsheet_url)
        res: dict[str, Any] = {
            "status": "SUCCESS",
            "spreadsheet_id": spreadsheet_id,
            "spreadsheet_url": spreadsheet_url,
            "title": title,
            "total_students": data["total_students"],
            "total_subjects": data["total_subjects"],
            "unique_critical_shortage": data["unique_students_in_critical_shortage"],
            "unique_any_shortage": data["unique_students_in_any_shortage"],
            "rows_exported": data["total_students"],
            "shortage_rows_exported": max(0, len(crit_rows) - 4),
            "highlight_shortage": highlight_shortage,
            "exported_at_utc": datetime.now(UTC).isoformat(),
        }
        if sharing:
            res["sharing"] = sharing
        return res
