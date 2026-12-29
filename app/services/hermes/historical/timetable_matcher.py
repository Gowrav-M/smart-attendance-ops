"""
Timetable Matcher & Academic Schedule Validation Service.
Aligns historical attendance records with MIT Thandavapura 5th Semester CSE-AIML
official academic timetable (data/seeds/mit_5th_sem_timetable.json).
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_TIMETABLE_PATH = Path("data/seeds/mit_5th_sem_timetable.json")

# Standard Karnataka / VTU Academic Holidays for Odd Semester 2026 (Sep-Oct)
DEFAULT_ACADEMIC_HOLIDAYS_2026 = {
    "2026-09-05": "Teachers Day (Special Observance / Non-standard schedule)",
    "2026-09-16": "Eid Milad",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-19": "Mahanavami / Ayudha Pooja",
    "2026-10-20": "Vijayadashami",
    "2026-10-29": "Valmiki Jayanti",
}


class TimetableMatcher:
    """
    Reconciles historical student attendance dates and periods with the
    institutional academic timetable. Validates conducted lectures and
    flags off-timetable or anomalous sessions into quarantine.
    """

    def __init__(self, timetable_path: Path = DEFAULT_TIMETABLE_PATH):
        self.timetable_path = timetable_path
        self.timetable_data: dict[str, Any] = {}
        self.subjects_by_code: dict[str, dict[str, Any]] = {}
        self.alias_to_code: dict[str, str] = {}
        self._load_timetable()

    def _load_timetable(self) -> None:
        """Loads and indexes subjects and schedules from timetable JSON."""
        if not self.timetable_path.exists():
            return

        with open(self.timetable_path, "r", encoding="utf-8") as f:
            self.timetable_data = json.load(f)

        for subj in self.timetable_data.get("subjects", []):
            code = subj["code"].strip()
            self.subjects_by_code[code] = subj

            # Register standard aliases
            self.alias_to_code[code.upper()] = code
            if "name" in subj:
                self.alias_to_code[subj["name"].upper().strip()] = code
            if "initials" in subj:
                self.alias_to_code[subj["initials"].upper().strip()] = code

        # Extra common aliases for MIT 5th Sem
        extra_aliases = {
            "SE": "BCS 501",
            "SE&PM": "BCS 501",
            "BCS501": "BCS 501",
            "BCS 501": "BCS 501",
            "SE / BCS501": "BCS 501",
            "SE/BCS501": "BCS 501",
            "SOFTWARE ENGINEERING": "BCS 501",
            "CN": "BCS502",
            "BCS502": "BCS502",
            "BCS 502": "BCS502",
            "21CS52": "BCS502",
            "BCS 503-CN": "BCS502",
            "CN / BCS502": "BCS502",
            "CN/BCS502": "BCS502",
            "NETWORKS": "BCS502",
            "COMPUTER NETWORKS": "BCS502",
            "TOC": "BCS503",
            "BCS503": "BCS503",
            "BCS 503": "BCS503",
            "21CS51": "BCS503",
            "BCS 503-ToC": "BCS503",
            "TOC / BCS503": "BCS503",
            "TOC/BCS503": "BCS503",
            "THEORY OF COMPUTATION": "BCS503",
            "FLAT": "BCS503",
            "USP": "BAI515A",
            "BAI515A": "BAI515A",
            "UNIX": "BAI515A",
            "UNIX / BAI515A": "BAI515A",
            "UNIX/BAI515A": "BAI515A",
            "UNIX SYSTEM PROGRAMMING": "BAI515A",
            "RM": "BRMK557",
            "BRMK557": "BRMK557",
            "RM&IPR": "BRMK557",
            "RM&IPR / BRMK557": "BRMK557",
            "RM&IPR/BRMK557": "BRMK557",
            "RESEARCH METHODOLOGY": "BRMK557",
            "EV": "BCS508",
            "BCS508": "BCS508",
            "EVS": "BCS508",
            "EVS / BCS508": "BCS508",
            "EVS/BCS508": "BCS508",
            "ENVIRONMENTAL STUDIES": "BCS508",
            "DV": "BAIL 504",
            "DATA VISUALIZATION": "BAIL 504",
            "MINI PROJECT": "BAI586",
            "MP": "BAI586",
            "PTT": "PTT",
            "PLACEMENT": "PTT",
            "MUSIC": "BPEK559",
        }
        for alias, code in extra_aliases.items():
            if code in self.subjects_by_code:
                self.alias_to_code[alias.upper()] = code

    def normalize_subject_code(self, subject_raw: str) -> str | None:
        """Normalizes any raw subject alias, name, or abbreviation to canonical course code."""
        cleaned = subject_raw.strip().upper()
        if cleaned in self.alias_to_code:
            return self.alias_to_code[cleaned]

        # Normalized spacing (replacing newlines and slashes)
        normalized_str = " ".join(cleaned.replace("/", " ").replace("\n", " ").split())
        if normalized_str in self.alias_to_code:
            return self.alias_to_code[normalized_str]

        # Check for specific components
        for part in normalized_str.split():
            if part in self.alias_to_code:
                return self.alias_to_code[part]

        # Partial matching
        for alias, code in self.alias_to_code.items():
            if alias in cleaned or cleaned in alias or alias in normalized_str:
                return code

        return None

    def get_period_time(self, period_idx: int) -> dict[str, str]:
        """Returns start and end times for period 1-7."""
        for p in self.timetable_data.get("periods", []):
            if p.get("index") == period_idx:
                return {"start": p.get("start", "08:30"), "end": p.get("end", "09:30")}
        return {"start": "08:30", "end": "09:30"}

    def validate_session(
        self,
        date_str: str,
        subject_raw: str,
        period_idx: int | None = None,
    ) -> dict[str, Any]:
        """
        Validates whether a historical attendance record matches scheduled timetable.
        Returns detailed classification:
        - CONDUCTED_TIMETABLE_MATCH
        - RESCHEDULED_OR_EXTRA_LECTURE
        - COLLEGE_HOLIDAY
        - OFF_TIMETABLE_UNMATCHED
        """
        norm_code = self.normalize_subject_code(subject_raw)
        subj_info = self.subjects_by_code.get(norm_code) if norm_code else None

        # 1. Parse date and day of week
        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            try:
                dt = datetime.strptime(date_str, "%d-%m-%Y")
                date_str = dt.strftime("%Y-%m-%d")
            except ValueError:
                dt = datetime.strptime(date_str, "%d/%m/%Y")
                date_str = dt.strftime("%Y-%m-%d")

        day_name = dt.strftime("%A")  # e.g. "Monday"

        # 2. Check for College Holiday
        is_holiday = date_str in DEFAULT_ACADEMIC_HOLIDAYS_2026
        holiday_desc = DEFAULT_ACADEMIC_HOLIDAYS_2026.get(date_str)

        if dt.weekday() >= 5:  # Saturday (5) or Sunday (6)
            return {
                "date": date_str,
                "day_name": day_name,
                "period": period_idx,
                "subject_code": norm_code or subject_raw,
                "subject_name": subj_info["name"] if subj_info else subject_raw,
                "faculty": subj_info["faculty"] if subj_info else "Department Faculty",
                "match_status": "WEEKEND_OR_EXTRA_SESSION",
                "is_conducted": True,
                "is_holiday": False,
                "notes": f"Session conducted on {day_name} outside standard weekday schedule.",
            }

        if is_holiday:
            return {
                "date": date_str,
                "day_name": day_name,
                "period": period_idx,
                "subject_code": norm_code or subject_raw,
                "subject_name": subj_info["name"] if subj_info else subject_raw,
                "faculty": subj_info["faculty"] if subj_info else "Department Faculty",
                "match_status": "COLLEGE_HOLIDAY",
                "is_conducted": False,
                "is_holiday": True,
                "notes": f"Institutional Holiday: {holiday_desc}",
            }

        # 3. Check Weekday Schedule
        day_schedule = self.timetable_data.get("schedule", {}).get(day_name, [])

        # If period_idx is provided, check exact slot
        matched_slot: dict[str, Any] | None = None
        if period_idx is not None:
            for slot in day_schedule:
                slot_p = slot.get("period")
                # Handle single period or range e.g. "5-7"
                if slot_p == period_idx:
                    matched_slot = slot
                    break
                elif isinstance(slot_p, str) and "-" in slot_p:
                    try:
                        p_start, p_end = map(int, slot_p.split("-"))
                        if p_start <= period_idx <= p_end:
                            matched_slot = slot
                            break
                    except Exception:
                        pass

        # Check if subject matches the scheduled slot
        if matched_slot:
            scheduled_subj = matched_slot.get("subject", "")
            scheduled_code = self.normalize_subject_code(scheduled_subj)

            if norm_code and scheduled_code == norm_code:
                period_times = self.get_period_time(period_idx) if period_idx else {"start": "08:30", "end": "09:30"}
                return {
                    "date": date_str,
                    "day_name": day_name,
                    "period": period_idx,
                    "subject_code": norm_code,
                    "subject_name": subj_info["name"] if subj_info else scheduled_subj,
                    "faculty": subj_info["faculty"] if subj_info else matched_slot.get("faculty"),
                    "scheduled_start": period_times["start"],
                    "scheduled_end": period_times["end"],
                    "match_status": "CONDUCTED_TIMETABLE_MATCH",
                    "is_conducted": True,
                    "is_holiday": False,
                    "notes": f"Conducted timetable match for Period {period_idx} ({day_name}).",
                }

        # 4. If period is None or mismatched, check if subject is scheduled ANYWHERE on that day
        any_day_match = False
        for slot in day_schedule:
            scheduled_code = self.normalize_subject_code(slot.get("subject", ""))
            if norm_code and scheduled_code == norm_code:
                any_day_match = True
                break

        if any_day_match:
            return {
                "date": date_str,
                "day_name": day_name,
                "period": period_idx,
                "subject_code": norm_code or subject_raw,
                "subject_name": subj_info["name"] if subj_info else subject_raw,
                "faculty": subj_info["faculty"] if subj_info else "Department Faculty",
                "match_status": "CONDUCTED_TIMETABLE_MATCH",
                "is_conducted": True,
                "is_holiday": False,
                "notes": f"Subject scheduled on {day_name}; period swapped or rescheduled.",
            }

        # 5. If subject belongs to department but not on this weekday:
        if norm_code:
            return {
                "date": date_str,
                "day_name": day_name,
                "period": period_idx,
                "subject_code": norm_code,
                "subject_name": subj_info["name"] if subj_info else subject_raw,
                "faculty": subj_info["faculty"] if subj_info else "Department Faculty",
                "match_status": "RESCHEDULED_OR_EXTRA_LECTURE",
                "is_conducted": True,
                "is_holiday": False,
                "notes": f"Extra or compensated lecture conducted on {day_name}.",
            }

        # 6. Completely unmatched subject
        return {
            "date": date_str,
            "day_name": day_name,
            "period": period_idx,
            "subject_code": subject_raw,
            "subject_name": subject_raw,
            "faculty": "Unknown",
            "match_status": "OFF_TIMETABLE_UNMATCHED",
            "is_conducted": True,
            "is_holiday": False,
            "notes": "Subject or slot not recognized in 5th Semester CSE-AIML timetable.",
        }

    def get_all_canonical_subjects(self) -> list[dict[str, Any]]:
        """Returns all registered academic courses."""
        return list(self.subjects_by_code.values())
