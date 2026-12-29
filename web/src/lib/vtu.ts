/**
 * VTU Attendance Intelligence Calculations
 * Compliant with VTU (Visvesvaraya Technological University) regulations.
 * Standard statutory threshold default: 85% (0.85).
 */

export interface VtuCalculationResult {
  totalConducted: number;
  attended: number;
  absent: number;
  currentPercentage: number | null;
  targetPercentage: number;
  isCompliant: boolean | null;
  consecutiveNeeded: number;
  maximumMissable: number;
  statusLabel: "COMPLIANT" | "BORDERLINE" | "SHORTAGE_CRITICAL" | "NOT_CONDUCTED";
  statusColor: string;
  examinationEligibility: "ELIGIBLE" | "CONDONATION_REQUIRED" | "CRITICAL_SHORTAGE" | "NOT_YET_CONDUCTED";
  percentageDisplay: string;
}

export function computeVtuAttendance(
  totalConducted: number,
  attended: number,
  targetThreshold = 0.85
): VtuCalculationResult {
  if (totalConducted < 0 || attended < 0) {
    throw new Error("Class counts cannot be negative");
  }
  if (attended > totalConducted) {
    throw new Error("Attended classes cannot exceed total conducted");
  }

  const targetPct = Math.round(targetThreshold * 100);
  const absent = totalConducted - attended;

  if (totalConducted === 0) {
    return {
      totalConducted: 0,
      attended: 0,
      absent: 0,
      currentPercentage: null,
      targetPercentage: targetPct,
      isCompliant: null,
      consecutiveNeeded: 0,
      maximumMissable: 0,
      statusLabel: "NOT_CONDUCTED",
      statusColor: "stone",
      examinationEligibility: "NOT_YET_CONDUCTED",
      percentageDisplay: "N/A — Not yet conducted",
    };
  }

  const currentPercentage = Number(((attended / totalConducted) * 100).toFixed(2));
  const isCompliant = currentPercentage >= targetPct;

  // 1. Minimum consecutive classes needed to attain >= target:
  // x = max(0, ceil((P*T - A) / (1 - P)))
  const numX = targetPct * totalConducted - 100 * attended;
  const denX = 100 - targetPct;
  let consecutiveNeeded = 0;
  if (numX > 0) {
    consecutiveNeeded = Math.ceil(numX / denX);
  }

  // 2. Maximum upcoming classes that can be missed while staying >= target:
  // m = max(0, floor(A / P - T))
  const numM = 100 * attended - targetPct * totalConducted;
  const denM = targetPct;
  let maximumMissable = 0;
  if (numM > 0) {
    maximumMissable = Math.floor(numM / denM);
  }

  let statusLabel: "COMPLIANT" | "BORDERLINE" | "SHORTAGE_CRITICAL" = "COMPLIANT";
  let statusColor = "emerald";
  let examinationEligibility: "ELIGIBLE" | "CONDONATION_REQUIRED" | "CRITICAL_SHORTAGE" = "ELIGIBLE";

  if (currentPercentage >= targetPct) {
    statusLabel = "COMPLIANT";
    statusColor = "emerald";
    examinationEligibility = "ELIGIBLE";
  } else if (currentPercentage >= 75.0) {
    statusLabel = "BORDERLINE";
    statusColor = "amber";
    examinationEligibility = "CONDONATION_REQUIRED";
  } else {
    statusLabel = "SHORTAGE_CRITICAL";
    statusColor = "rose";
    examinationEligibility = "CRITICAL_SHORTAGE";
  }

  return {
    totalConducted,
    attended,
    absent,
    currentPercentage,
    targetPercentage: targetPct,
    isCompliant,
    consecutiveNeeded,
    maximumMissable,
    statusLabel,
    statusColor,
    examinationEligibility,
    percentageDisplay: `${currentPercentage.toFixed(1)}%`,
  };
}
