/**
 * Timetable-Aware Active Lecture & Session Detection Engine
 * Authoritative source: Maharaja Institute of Technology Thandavapura
 * 5th Semester CSE (AI & ML) - Section 5A
 */

export interface TimetableSlotInfo {
  period: number | string;
  periodName: string;
  startTime: string;
  endTime: string;
  subjectCode: string;
  subjectName: string;
  facultyName: string;
  facultyInitials: string;
  offeringId: string;
  isLiveNow: boolean;
  isOutOfHours: boolean;
  statusDescription: string;
  currentIstTimeStr: string;
  currentDayName: string;
}

export const TIMETABLE_SCHEDULE: Record<number, Array<{
  period: number | string;
  periodName: string;
  start: string;
  end: string;
  code: string;
  name: string;
  faculty: string;
  initials: string;
  offeringId: string;
}>> = {
  // 1 = Monday
  1: [
    { period: 1, periodName: "Period 1", start: "08:30", end: "09:30", code: "BRMK557", name: "Research Methodology and IPR", faculty: "Prof. Gowthami CN", initials: "GCN", offeringId: "50000001-0000-0000-0000-000000000006" },
    { period: 2, periodName: "Period 2", start: "09:30", end: "10:30", code: "BCS508", name: "Environmental Studies and E-waste", faculty: "Prof. Kusma R", initials: "KR", offeringId: "50000001-0000-0000-0000-000000000005" },
    { period: 3, periodName: "Period 3", start: "11:00", end: "12:00", code: "BCS 501", name: "Software Engineering & Project Management", faculty: "Prof. Abhilash R", initials: "AR", offeringId: "50000001-0000-0000-0000-000000000002" },
    { period: 4, periodName: "Period 4", start: "12:00", end: "13:00", code: "BCS502", name: "Computer Networks", faculty: "Prof. Sandhya R", initials: "SR", offeringId: "50000001-0000-0000-0000-000000000003" },
    { period: 5, periodName: "Period 5", start: "13:45", end: "14:35", code: "BAI515A", name: "Unix System Programming", faculty: "Mamatha N B", initials: "MNB", offeringId: "50000001-0000-0000-0000-000000000001" },
    { period: 6, periodName: "Period 6", start: "14:35", end: "15:30", code: "TRAIN501", name: "Placement and Training", faculty: "Prof. Shreenidhi N Koppal", initials: "SNK", offeringId: "50000001-0000-0000-0000-000000000009" },
    { period: 7, periodName: "Period 7", start: "15:30", end: "16:15", code: "BPEK559", name: "MUSIC", faculty: "Dr. Sunil C", initials: "SNC", offeringId: "50000001-0000-0000-0000-000000000010" },
  ],
  // 2 = Tuesday
  2: [
    { period: 1, periodName: "Period 1", start: "08:30", end: "09:30", code: "BCS503", name: "Theory of Computation", faculty: "Prof. Shreenidhi N Koppal", initials: "SNK", offeringId: "50000001-0000-0000-0000-000000000004" },
    { period: 2, periodName: "Period 2", start: "09:30", end: "10:30", code: "BCS502", name: "Computer Networks", faculty: "Prof. Sandhya R", initials: "SR", offeringId: "50000001-0000-0000-0000-000000000003" },
    { period: 3, periodName: "Period 3", start: "11:00", end: "12:00", code: "BCS 501", name: "Software Engineering & Project Management", faculty: "Prof. Abhilash R", initials: "AR", offeringId: "50000001-0000-0000-0000-000000000002" },
    { period: 4, periodName: "Period 4", start: "12:00", end: "13:00", code: "NPTEL501", name: "NPTEL VIDEOS", faculty: "Prof. Gowthami CN", initials: "GCN", offeringId: "50000001-0000-0000-0000-000000000011" },
    { period: "5-7", periodName: "Periods 5-7", start: "13:45", end: "16:15", code: "BAIL 504", name: "Data Visualization Lab", faculty: "Mr. Vinay Kumar V K", initials: "VK", offeringId: "50000001-0000-0000-0000-000000000007" },
  ],
  // 3 = Wednesday
  3: [
    { period: 1, periodName: "Period 1", start: "08:30", end: "09:30", code: "BAI515A", name: "Unix System Programming", faculty: "Mamatha N B", initials: "MNB", offeringId: "50000001-0000-0000-0000-000000000001" },
    { period: 2, periodName: "Period 2", start: "09:30", end: "10:30", code: "BCS502", name: "Computer Networks", faculty: "Prof. Sandhya R", initials: "SR", offeringId: "50000001-0000-0000-0000-000000000003" },
    { period: 3, periodName: "Period 3", start: "11:00", end: "12:00", code: "BRMK557", name: "Research Methodology and IPR", faculty: "Prof. Gowthami CN", initials: "GCN", offeringId: "50000001-0000-0000-0000-000000000006" },
    { period: 4, periodName: "Period 4", start: "12:00", end: "13:00", code: "BCS 501", name: "Software Engineering & Project Management", faculty: "Prof. Abhilash R", initials: "AR", offeringId: "50000001-0000-0000-0000-000000000002" },
    { period: 5, periodName: "Period 5", start: "13:45", end: "14:35", code: "BAI515A", name: "Unix System Programming", faculty: "Mamatha N B", initials: "MNB", offeringId: "50000001-0000-0000-0000-000000000001" },
    { period: 6, periodName: "Period 6", start: "14:35", end: "15:30", code: "TRAIN501", name: "Placement and Training", faculty: "Prof. Shreenidhi N Koppal", initials: "SNK", offeringId: "50000001-0000-0000-0000-000000000009" },
    { period: 7, periodName: "Period 7", start: "15:30", end: "16:15", code: "BPEK559", name: "MUSIC", faculty: "Dr. Sunil C", initials: "SNC", offeringId: "50000001-0000-0000-0000-000000000010" },
  ],
  // 4 = Thursday
  4: [
    { period: 1, periodName: "Period 1", start: "08:30", end: "09:30", code: "BCS 501", name: "Software Engineering & Project Management", faculty: "Prof. Abhilash R", initials: "AR", offeringId: "50000001-0000-0000-0000-000000000002" },
    { period: 2, periodName: "Period 2", start: "09:30", end: "10:30", code: "BRMK557", name: "Research Methodology and IPR", faculty: "Prof. Gowthami CN", initials: "GCN", offeringId: "50000001-0000-0000-0000-000000000006" },
    { period: 3, periodName: "Period 3", start: "11:00", end: "12:00", code: "BCS503", name: "Theory of Computation", faculty: "Prof. Shreenidhi N Koppal", initials: "SNK", offeringId: "50000001-0000-0000-0000-000000000004" },
    { period: 4, periodName: "Period 4", start: "12:00", end: "13:00", code: "BCS503", name: "Theory of Computation", faculty: "Prof. Shreenidhi N Koppal", initials: "SNK", offeringId: "50000001-0000-0000-0000-000000000004" },
    { period: "5-7", periodName: "Periods 5-7", start: "13:45", end: "16:15", code: "BAIL 504", name: "Data Visualization Lab", faculty: "Mr. Vinay Kumar V K", initials: "VK", offeringId: "50000001-0000-0000-0000-000000000007" },
  ],
  // 5 = Friday
  5: [
    { period: 1, periodName: "Period 1", start: "08:30", end: "09:30", code: "BCS502", name: "Computer Networks", faculty: "Prof. Sandhya R", initials: "SR", offeringId: "50000001-0000-0000-0000-000000000003" },
    { period: 2, periodName: "Period 2", start: "09:30", end: "10:30", code: "BAI515A", name: "Unix System Programming", faculty: "Mamatha N B", initials: "MNB", offeringId: "50000001-0000-0000-0000-000000000001" },
    { period: 3, periodName: "Period 3", start: "11:00", end: "12:00", code: "BCS508", name: "Environmental Studies and E-waste", faculty: "Prof. Kusma R", initials: "KR", offeringId: "50000001-0000-0000-0000-000000000005" },
    { period: 4, periodName: "Period 4", start: "12:00", end: "13:00", code: "BCS503", name: "Theory of Computation", faculty: "Prof. Shreenidhi N Koppal", initials: "SNK", offeringId: "50000001-0000-0000-0000-000000000004" },
    { period: "5-7", periodName: "Periods 5-7", start: "13:45", end: "16:15", code: "BAI586", name: "Mini Project", faculty: "Prof. Abhilash R / Prof. Shreenidhi N Koppal", initials: "AR / SNK", offeringId: "50000001-0000-0000-0000-000000000008" },
  ],
};

const DAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

/**
 * Returns current Indian Standard Time (IST = UTC + 5:30)
 */
export function getCurrentISTDate(): Date {
  const now = new Date();
  const utcMs = now.getTime() + now.getTimezoneOffset() * 60000;
  const istOffsetMs = 5.5 * 3600 * 1000;
  return new Date(utcMs + istOffsetMs);
}

/**
 * Evaluates the current timetable slot.
 * If live class in session -> returns matching course.
 * If out-of-hours / weekend / holiday -> defaults to Prof. Abhilash R (Software Engineering - BCS 501).
 */
export function detectActiveTimetableSlot(): TimetableSlotInfo {
  const ist = getCurrentISTDate();
  const day = ist.getDay(); // 0 = Sun, 1 = Mon, ..., 6 = Sat
  const dayName = DAY_NAMES[day];
  const hours = ist.getHours();
  const minutes = ist.getMinutes();
  const timeStr = `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`;

  // Default fallback target: Prof. Abhilash R (Software Engineering - BCS 501)
  const defaultSlot: TimetableSlotInfo = {
    period: 3,
    periodName: "Period 3",
    startTime: "11:00",
    endTime: "12:00",
    subjectCode: "BCS 501",
    subjectName: "Software Engineering & Project Management",
    facultyName: "Prof. Abhilash R",
    facultyInitials: "AR",
    offeringId: "50000001-0000-0000-0000-000000000002",
    isLiveNow: false,
    isOutOfHours: true,
    statusDescription: `Timetable Aware • Out-of-Hours (${dayName} ${timeStr} IST). Defaulted to Prof. Abhilash R (Software Engineering).`,
    currentIstTimeStr: timeStr,
    currentDayName: dayName,
  };

  // If Saturday (6) or Sunday (0), we are out of schedule
  if (day === 0 || day === 6) {
    return defaultSlot;
  }

  // Check today's scheduled slots
  const todaySlots = TIMETABLE_SCHEDULE[day] || [];
  for (const slot of todaySlots) {
    if (timeStr >= slot.start && timeStr < slot.end) {
      return {
        period: slot.period,
        periodName: slot.periodName,
        startTime: slot.start,
        endTime: slot.end,
        subjectCode: slot.code,
        subjectName: slot.name,
        facultyName: slot.faculty,
        facultyInitials: slot.initials,
        offeringId: slot.offeringId,
        isLiveNow: true,
        isOutOfHours: false,
        statusDescription: `Live Timetable Match: ${slot.periodName} (${slot.start} - ${slot.end}) • ${slot.code} with ${slot.faculty}`,
        currentIstTimeStr: timeStr,
        currentDayName: dayName,
      };
    }
  }

  // Outside 8:30 - 16:15 on a weekday (morning before 8:30, evening after 16:15, or during lunch/tea break)
  return {
    ...defaultSlot,
    statusDescription: `Timetable Aware • Academic Break / Recess (${dayName} ${timeStr} IST). Defaulted to Prof. Abhilash R (Software Engineering).`,
  };
}
