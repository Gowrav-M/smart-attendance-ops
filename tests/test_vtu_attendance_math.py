"""
Tests for VTU Attendance Intelligence Math.
Verifies integer-safe edge cases, consecutive class requirements,
missable class allowances, statutory tracking, and boundary conditions.
"""

import pytest

from app.services.vtu_attendance_math import compute_vtu_attendance


def test_zero_classes_conducted():
    """Initial state before semester classes commence: must return None / 'N/A' (never 100%)."""
    res = compute_vtu_attendance(total_conducted=0, attended=0, target_threshold=0.85)
    assert res.current_percentage is None
    assert res.percentage_display == "N/A — Not yet conducted"
    assert res.is_compliant is None
    assert res.consecutive_needed_to_reach_target == 0
    assert res.maximum_missable_classes == 0
    assert res.status_label == "NOT_CONDUCTED"
    assert res.examination_eligibility == "NOT_YET_CONDUCTED"


def test_one_present_zero_absent():
    """Single session held and student attended -> exact 100%."""
    res = compute_vtu_attendance(total_conducted=1, attended=1, target_threshold=0.85)
    assert res.current_percentage == 100.0
    assert res.attended == 1
    assert res.absent == 0
    assert res.is_compliant is True
    assert res.status_label == "COMPLIANT"
    assert res.examination_eligibility == "ELIGIBLE"


def test_zero_present_one_absent():
    """Single session held and student absent -> exact 0%."""
    res = compute_vtu_attendance(total_conducted=1, attended=0, target_threshold=0.85)
    assert res.current_percentage == 0.0
    assert res.attended == 0
    assert res.absent == 1
    assert res.is_compliant is False
    assert res.status_label == "SHORTAGE_CRITICAL"
    assert res.examination_eligibility == "CRITICAL_SHORTAGE"


def test_perfect_attendance():
    """Student attended 10/10 classes."""
    res = compute_vtu_attendance(total_conducted=10, attended=10, target_threshold=0.85)
    assert res.current_percentage == 100.0
    assert res.is_compliant is True
    assert res.consecutive_needed_to_reach_target == 0
    # floor(10 / 0.85 - 10) = floor(11.76 - 10) = 1
    assert res.maximum_missable_classes == 1
    assert res.status_label == "COMPLIANT"
    assert res.examination_eligibility == "ELIGIBLE"


def test_attendance_deficit_consecutive_calculation():
    """
    Student attended 14 out of 20 classes (70%).
    Under 85% requirement:
    P*T - A = 0.85 * 20 - 14 = 3
    1 - P = 0.15
    ceil(3 / 0.15) = 20 consecutive classes needed.
    """
    res = compute_vtu_attendance(total_conducted=20, attended=14, target_threshold=0.85)
    assert res.current_percentage == 70.0
    assert res.is_compliant is False
    assert res.consecutive_needed_to_reach_target == 20
    assert res.maximum_missable_classes == 0
    assert res.status_label == "SHORTAGE_CRITICAL"
    assert res.examination_eligibility == "CRITICAL_SHORTAGE"

    # Verify that attending 20 consecutive classes actually achieves >= 85%
    future = compute_vtu_attendance(
        total_conducted=20 + 20, attended=14 + 20, target_threshold=0.85
    )
    assert future.current_percentage is not None
    assert future.current_percentage >= 85.0
    assert future.examination_eligibility == "ELIGIBLE"


def test_borderline_attendance_medical_condonation_zone():
    """Student attended 16 out of 20 classes (80%). Within 75%-85% condonation window."""
    res = compute_vtu_attendance(total_conducted=20, attended=16, target_threshold=0.85)
    assert res.current_percentage == 80.0
    assert res.is_compliant is False
    assert res.status_label == "BORDERLINE"
    assert res.examination_eligibility == "CONDONATION_REQUIRED"
    # P*T - A = 17 - 16 = 1. ceil(1 / 0.15) = 7
    assert res.consecutive_needed_to_reach_target == 7
    assert res.maximum_missable_classes == 0


def test_separate_statutory_tracking_does_not_distort_raw_math():
    """
    Ensure medical/on-duty requests do not artificially alter the raw attendance ratio
    prior to official dean/registrar statutory condonation.
    """
    res = compute_vtu_attendance(
        total_conducted=10,
        attended=7,
        excused_pending_approval=2,
        excused_approved=1,
        conflict_review=1,
    )
    # Raw attendance is strictly (7 / 10) * 100 = 70.0%
    assert res.current_percentage == 70.0
    assert res.attended == 7
    assert res.absent == 3
    assert res.excused_pending_approval == 2
    assert res.excused_approved == 1
    assert res.conflict_review == 1
    assert res.examination_eligibility == "CRITICAL_SHORTAGE"


def test_safe_missable_calculation_large_roster():
    """
    Student attended 88 out of 100 classes (88%).
    Under 85%:
    floor(88 / 0.85 - 100) = floor(103.53 - 100) = 3 classes can be safely missed.
    """
    res = compute_vtu_attendance(total_conducted=100, attended=88, target_threshold=0.85)
    assert res.current_percentage == 88.0
    assert res.is_compliant is True
    assert res.maximum_missable_classes == 3
    assert res.consecutive_needed_to_reach_target == 0

    # If student misses 3 classes: Attended=88, Total=103 -> 88/103 = 85.43% >= 85%
    missed_3 = compute_vtu_attendance(total_conducted=103, attended=88, target_threshold=0.85)
    assert missed_3.is_compliant is True

    # If student misses 4 classes: Attended=88, Total=104 -> 88/104 = 84.61% < 85%
    missed_4 = compute_vtu_attendance(total_conducted=104, attended=88, target_threshold=0.85)
    assert missed_4.is_compliant is False


def test_invalid_parameters_raise_value_errors():
    """Negative values or attended > conducted should fail cleanly."""
    with pytest.raises(ValueError):
        compute_vtu_attendance(-1, 0)
    with pytest.raises(ValueError):
        compute_vtu_attendance(10, 15)
    with pytest.raises(ValueError):
        compute_vtu_attendance(10, 5, target_threshold=1.5)
