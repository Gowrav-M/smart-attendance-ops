/**
 * Official VTU USN & Student Identity Utility
 * Department of Computer Science & Engineering (Artificial Intelligence & Machine Learning)
 * Maharaja Institute of Technology Thandavapura (MIT Thandavapura)
 * 5th Semester - Section A (64 Enrolled Students)
 */

export interface CollegeStudentRecord {
  usn: string;
  name: string;
}

export const COLLEGE_STUDENTS_ROSTER: CollegeStudentRecord[] = [
  { usn: "4MN23CI042", name: "Student 01" },
  { usn: "4MN24CI001", name: "Student 02" },
  { usn: "4MN24CI002", name: "Student 03" },
  { usn: "4MN24CI003", name: "Student 04" },
  { usn: "4MN24CI004", name: "Student 05" },
  { usn: "4MN24CI005", name: "Student 06" },
  { usn: "4MN24CI006", name: "Student 07" },
  { usn: "4MN24CI007", name: "Student 08" },
  { usn: "4MN24CI008", name: "Student 09" },
  { usn: "4MN24CI009", name: "Student 10" },
  { usn: "4MN24CI011", name: "Student 11" },
  { usn: "4MN24CI012", name: "Student 12" },
  { usn: "4MN24CI013", name: "Student 13" },
  { usn: "4MN24CI014", name: "GOWRAV M" },
  { usn: "4MN24CI015", name: "Student 14" },
  { usn: "4MN24CI016", name: "Student 15" },
  { usn: "4MN24CI017", name: "Student 16" },
  { usn: "4MN24CI018", name: "Student 17" },
  { usn: "4MN24CI019", name: "Student 18" },
  { usn: "4MN24CI020", name: "Student 19" },
  { usn: "4MN24CI021", name: "Student 20" },
  { usn: "4MN24CI022", name: "Student 21" },
  { usn: "4MN24CI023", name: "Student 22" },
  { usn: "4MN24CI024", name: "Student 23" },
  { usn: "4MN24CI025", name: "Student 24" },
  { usn: "4MN24CI026", name: "Student 25" },
  { usn: "4MN24CI027", name: "Student 26" },
  { usn: "4MN24CI028", name: "Student 27" },
  { usn: "4MN24CI029", name: "Student 28" },
  { usn: "4MN24CI030", name: "Student 29" },
  { usn: "4MN24CI031", name: "Student 30" },
  { usn: "4MN24CI032", name: "Student 31" },
  { usn: "4MN24CI033", name: "Student 32" },
  { usn: "4MN24CI034", name: "Student 33" },
  { usn: "4MN24CI036", name: "Student 34" },
  { usn: "4MN24CI037", name: "Student 35" },
  { usn: "4MN24CI038", name: "Student 36" },
  { usn: "4MN24CI039", name: "Student 37" },
  { usn: "4MN24CI040", name: "Student 38" },
  { usn: "4MN24CI041", name: "Student 39" },
  { usn: "4MN24CI042", name: "Student 40" },
  { usn: "4MN24CI043", name: "Student 41" },
  { usn: "4MN24CI044", name: "Student 42" },
  { usn: "4MN24CI045", name: "Student 43" },
  { usn: "4MN24CI046", name: "Student 44" },
  { usn: "4MN24CI047", name: "Student 45" },
  { usn: "4MN24CI048", name: "Student 46" },
  { usn: "4MN24CI049", name: "Student 47" },
  { usn: "4MN24CI050", name: "Student 48" },
  { usn: "4MN24CI051", name: "Student 49" },
  { usn: "4MN24CI052", name: "Student 50" },
  { usn: "4MN24CI053", name: "Student 51" },
  { usn: "4MN24CI054", name: "Student 52" },
  { usn: "4MN24CI055", name: "Student 53" },
  { usn: "4MN24CI056", name: "Student 54" },
  { usn: "4MN24CI057", name: "Student 55" },
  { usn: "4MN24CI058", name: "Student 56" },
  { usn: "4MN24CI059", name: "Student 57" },
  { usn: "4MN24CI060", name: "Student 58" },
  { usn: "4MN24CI061", name: "Student 59" },
  { usn: "4MN25CI400", name: "Student 60" },
  { usn: "4MN25CI401", name: "Student 61" },
  { usn: "4MN25CI404", name: "Student 62" },
  { usn: "4MN25CI405", name: "Student 63" },
];

/**
 * Standard VTU USN Regex Pattern
 * Example: 4MN24CI014 -> 4 (region) + MN (college) + 24 (year) + CI (branch) + 014 (roll)
 * Format for Google login: lowercase(usn)@gmail.com
 */
export const VTU_STUDENT_EMAIL_REGEX = /^([0-9][a-z]{2}[0-9]{2}[a-z]{2}[0-9]{3})@gmail\.com$/i;

/**
 * Derives uppercase VTU USN from an email address if it conforms to the prescribed pattern.
 */
export function deriveUsnFromEmail(email: string): string | null {
  if (!email) return null;
  const cleanEmail = email.trim().toLowerCase();
  const match = cleanEmail.match(VTU_STUDENT_EMAIL_REGEX);
  if (!match) return null;
  return match[1].toUpperCase();
}

/**
 * Constructs the canonical college Gmail address for a given USN.
 */
export function getExpectedStudentEmail(usn: string): string {
  return `${usn.trim().toLowerCase()}@gmail.com`;
}

/**
 * Checks if a USN is part of the authorized college student roster.
 */
export function isRecognizedCollegeStudent(usn: string): boolean {
  if (!usn) return false;
  const upper = usn.trim().toUpperCase();
  return COLLEGE_STUDENTS_ROSTER.some((s) => s.usn === upper);
}

/**
 * Retrieves the full roster record for a given USN or email.
 */
export function getCollegeStudentRecord(usnOrEmail: string): CollegeStudentRecord | null {
  if (!usnOrEmail) return null;
  const clean = usnOrEmail.trim();

  // If email passed, derive USN first
  if (clean.includes("@")) {
    const derived = deriveUsnFromEmail(clean);
    if (!derived) return null;
    return COLLEGE_STUDENTS_ROSTER.find((s) => s.usn === derived) || null;
  }

  const upper = clean.toUpperCase();
  return COLLEGE_STUDENTS_ROSTER.find((s) => s.usn === upper) || null;
}
