"""
VTU Attendance Intelligence Module.
Implements exact integer-safe calculations for academic attendance compliance
under Visvesvaraya Technological University (VTU) and statutory guidelines.

Statutory Attendance Model:
1. Raw Attendance Calculation:
   raw_percentage = (ATTENDED / CONDUCTED) * 100
   When total conducted sessions == 0:
   Displays "N/A — Not yet conducted" (never 100%).

2. Separate Status Tracking:
   - ATTENDED
   - ABSENT
   - EXCUSED_PENDING_APPROVAL
   - EXCUSED_APPROVED
   - CONDONATION_PENDING
   - CONDONED_APPROVED
   - CONFLICT_REVIEW

3. Examination Eligibility:
   - Standard VTU Compliance Threshold: >= 85.0% ("ELIGIBLE")
   - Medical / Institutional Condonation Window: 75.0% - 84.99% ("CONDONATION_REQUIRED")
   - Critical Shortage / Detention Risk: < 75.0% ("CRITICAL_SHORTAGE")
   - Not Yet Conducted: ("NOT_YET_CONDUCTED")

4. Actionable Recovery Math:
   - Consecutive classes required to attain/restore >= P:
     x = max(0, ceil((P * T - A) / (1 - P)))
   - Maximum upcoming classes that can be safely missed while maintaining >= P:
     m = max(0, floor(A / P - T))
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AttendanceMetrics:
    total_conducted: int
    attended: int
    absent: int
    current_percentage: float | None
    target_percentage: float
    is_compliant: bool | None
    consecutive_needed_to_reach_target: int
    maximum_missable_classes: int
    status_label: str  # "COMPLIANT", "BORDERLINE", "SHORTAGE_CRITICAL", "NOT_CONDUCTED"
    examination_eligibility: str  # "ELIGIBLE", "CONDONATION_REQUIRED", "CRITICAL_SHORTAGE", "NOT_YET_CONDUCTED"
    excused_pending_approval: int = 0
    excused_approved: int = 0
    condonation_pending: int = 0
    condoned_approved: int = 0
    conflict_review: int = 0

    @property
    def percentage_display(self) -> str:
        """Formatted string representation for UI rendering."""
        if self.current_percentage is None:
            return "N/A — Not yet conducted"
        return f"{self.current_percentage:.1f}%"


def compute_vtu_attendance(
    total_conducted: int,
    attended: int,
    target_threshold: float = 0.85,
    excused_pending_approval: int = 0,
    excused_approved: int = 0,
    condonation_pending: int = 0,
    condoned_approved: int = 0,
    conflict_review: int = 0,
) -> AttendanceMetrics:
    """
    Computes precise statutory attendance metrics and actionable guidance.

    Args:
        total_conducted: Total number of classes held so far (T >= 0).
        attended: Number of classes attended (0 <= A <= T).
        target_threshold: Target compliance ratio (default 0.85 = 85%).
        excused_pending_approval: Number of excused requests pending faculty/dean review.
        excused_approved: Formally approved statutory medical/on-duty leaves.
        condonation_pending: Number of condonation applications pending approval.
        condoned_approved: Formal condonations approved by Academic Registrar.
        conflict_review: Sessions marked for human conflict adjudication.

    Returns:
        AttendanceMetrics containing percentage, required consecutive sessions,
        and maximum safe absence allowance.
    """
    if total_conducted < 0 or attended < 0:
        raise ValueError("Class counts cannot be negative.")
    if attended > total_conducted:
        raise ValueError("Attended classes cannot exceed total classes conducted.")
    if not (0.0 < target_threshold < 1.0):
        raise ValueError("Target threshold must be between 0.0 and 1.0.")

    target_pct = round(target_threshold * 100.0, 2)
    absent = total_conducted - attended

    # Edge Case: Zero sessions conducted yet
    if total_conducted == 0:
        return AttendanceMetrics(
            total_conducted=0,
            attended=0,
            absent=0,
            current_percentage=None,
            target_percentage=target_pct,
            is_compliant=None,
            consecutive_needed_to_reach_target=0,
            maximum_missable_classes=0,
            status_label="NOT_CONDUCTED",
            examination_eligibility="NOT_YET_CONDUCTED",
            excused_pending_approval=excused_pending_approval,
            excused_approved=excused_approved,
            condonation_pending=condonation_pending,
            condoned_approved=condoned_approved,
            conflict_review=conflict_review,
        )

    # Raw statutory percentage: (A / T) * 100
    current_pct = round((attended / total_conducted) * 100.0, 2)
    is_compliant = current_pct >= target_pct

    # Integer-safe calculations using scaled percentages
    p_scaled = round(target_threshold * 100)

    # 1. Consecutive needed: x = max(0, ceil((P*T - A) / (1 - P)))
    num_x = p_scaled * total_conducted - 100 * attended
    den_x = 100 - p_scaled
    if num_x <= 0:
        consecutive_needed = 0
    else:
        # Ceiling division: (num + den - 1) // den
        consecutive_needed = (num_x + den_x - 1) // den_x

    # 2. Maximum missable: m = max(0, floor(A / P - T))
    num_m = 100 * attended - p_scaled * total_conducted
    den_m = p_scaled
    if num_m <= 0:
        max_missable = 0
    else:
        # Floor division
        max_missable = num_m // den_m

    # Statutory VTU classification & Examination Eligibility
    if current_pct >= target_pct:
        status_label = "COMPLIANT"
        examination_eligibility = "ELIGIBLE"
    elif current_pct >= 75.0:
        status_label = "BORDERLINE"  # VTU medical condonation window (75% - 84.99%)
        examination_eligibility = "CONDONATION_REQUIRED"
    else:
        status_label = "SHORTAGE_CRITICAL"  # Below 75% detaining threshold
        examination_eligibility = "CRITICAL_SHORTAGE"

    return AttendanceMetrics(
        total_conducted=total_conducted,
        attended=attended,
        absent=absent,
        current_percentage=current_pct,
        target_percentage=target_pct,
        is_compliant=is_compliant,
        consecutive_needed_to_reach_target=consecutive_needed,
        maximum_missable_classes=max_missable,
        status_label=status_label,
        examination_eligibility=examination_eligibility,
        excused_pending_approval=excused_pending_approval,
        excused_approved=excused_approved,
        condonation_pending=condonation_pending,
        condoned_approved=condoned_approved,
        conflict_review=conflict_review,
    )
