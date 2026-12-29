import test from "node:test";
import assert from "node:assert/strict";
import {
  mergeScheduleForDate,
  parseIstTimestampParts,
  type LiveScheduleCatalog,
  type SimSessionLike,
  type StudentDotLike,
} from "./schedule-utils";
import { detectActiveTimetableSlot } from "./timetable-detector";

function makeIstDate(year: number, month: number, day: number, hour: number, minute: number): Date {
  return new Date(year, month - 1, day, hour, minute, 0, 0);
}

const EMPTY_CATALOG: LiveScheduleCatalog = {
  slotsByIsoDow: null,
  datedByDate: {},
  cancelledByDate: {},
};

test("Faculty morning mid-day schedule preserves conducted, live, and all remaining upcoming periods", () => {
  // Tuesday Dec 8, 2026 at 09:45 IST -> Period 1 ended, Period 2 is Live, Periods 3-5 are Upcoming
  const target = makeIstDate(2026, 12, 8, 9, 45);
  const simSessions: SimSessionLike[] = [
    {
      session_id: "sess-1",
      session_date: "2026-12-08",
      start_time: "08:30:00",
      end_time: "09:30:00",
      subject_code: "BCS503",
      subject_name: "Theory of Computation",
      faculty_name: "Prof. Shreenidhi N Koppal",
      session_status: "COMPLETED",
    },
    {
      session_id: "sess-2",
      session_date: "2026-12-08",
      start_time: "09:30:00",
      end_time: "10:30:00",
      subject_code: "BCS502",
      subject_name: "Computer Networks",
      faculty_name: "Prof. Sandhya R",
      session_status: "IN_PROGRESS",
    },
  ];

  const items = mergeScheduleForDate({
    targetDate: target,
    istNow: target,
    catalog: EMPTY_CATALOG,
    simSessions,
  });

  assert.equal(items.length, 5);
  assert.deepEqual(
    items.map((i) => ({ start: i.startTime, code: i.subjectCode, phase: i.phase, hasSim: Boolean(i.simSession) })),
    [
      { start: "08:30", code: "BCS503", phase: "CONDUCTED", hasSim: true },
      { start: "09:30", code: "BCS502", phase: "LIVE", hasSim: true },
      { start: "11:00", code: "BCS 501", phase: "UPCOMING", hasSim: false },
      { start: "12:00", code: "NPTEL501", phase: "UPCOMING", hasSim: false },
      { start: "13:45", code: "BAIL 504", phase: "UPCOMING", hasSim: false },
    ]
  );
});

test("Student mid-day schedule does not reuse morning attendance for afternoon duplicate subject", () => {
  // Wednesday Dec 9, 2026 at 10:00 IST -> BAI515A ran 08:30 AND is Upcoming at 13:45
  const target = makeIstDate(2026, 12, 9, 10, 0);
  const studentDots: StudentDotLike[] = [
    {
      sessionId: "wed-p1",
      offeringId: "BAI515A",
      date: "2026-12-09",
      startTime: "08:30",
      endTime: "09:30",
      subjectCode: "BAI515A",
      subjectName: "Unix System Programming",
      status: "PRESENT",
    },
    {
      sessionId: "wed-p2",
      offeringId: "BCS502",
      date: "2026-12-09",
      startTime: "09:30",
      endTime: "10:30",
      subjectCode: "BCS502",
      subjectName: "Computer Networks",
      status: "PRESENT",
    },
  ];

  const items = mergeScheduleForDate({
    targetDate: target,
    istNow: target,
    catalog: EMPTY_CATALOG,
    studentDots,
  });

  const wed1 = items.find((i) => i.startTime === "08:30");
  const wed2 = items.find((i) => i.startTime === "09:30");
  const wed3 = items.find((i) => i.startTime === "11:00");
  const wed5 = items.find((i) => i.startTime === "13:45");

  assert.equal(wed1?.phase, "CONDUCTED");
  assert.equal(wed1?.studentDot?.status, "PRESENT");
  assert.equal(wed2?.phase, "LIVE");
  assert.equal(wed2?.slotStatus, "IN_PROGRESS");
  assert.equal(wed3?.phase, "UPCOMING");
  assert.equal(wed3?.slotStatus, "SCHEDULED");
  assert.equal(wed5?.subjectCode, "BAI515A");
  assert.equal(wed5?.phase, "UPCOMING");
  assert.equal(wed5?.studentDot, undefined);
});

test("Extra scheduled Saturday class and explicitly cancelled Tuesday class render accurately", () => {
  const catalog: LiveScheduleCatalog = {
    slotsByIsoDow: null,
    datedByDate: {
      "2026-12-12": [
        {
          sessionId: "sat-extra-1",
          slotId: null,
          sessionDate: "2026-12-12",
          start: "10:00",
          end: "11:00",
          code: "BCS 501",
          name: "Software Engineering & Project Management",
          faculty: "Prof. Abhilash R",
          room: "CS-502",
          status: "SCHEDULED",
        },
      ],
    },
    cancelledByDate: {
      "2026-12-08": [
        {
          sessionId: "tue-cancel-nptel",
          slotId: null,
          sessionDate: "2026-12-08",
          start: "12:00",
          end: "13:00",
          code: "NPTEL501",
          name: "NPTEL VIDEOS",
          faculty: "Prof. Gowthami CN",
          room: "CS-502",
          status: "CANCELLED",
        },
      ],
    },
  };

  const morningNow = makeIstDate(2026, 12, 8, 9, 0);
  const tueItems = mergeScheduleForDate({
    targetDate: makeIstDate(2026, 12, 8, 9, 0),
    istNow: morningNow,
    catalog,
  });
  assert.equal(tueItems.some((i) => i.subjectCode === "NPTEL501"), false);
  assert.equal(tueItems.length, 4);

  const satItems = mergeScheduleForDate({
    targetDate: makeIstDate(2026, 12, 12, 10, 0),
    istNow: morningNow,
    catalog,
  });
  assert.equal(satItems.length, 1);
  assert.equal(satItems[0].phase, "UPCOMING");
  assert.equal(satItems[0].slotStatus, "SCHEDULED");
});

test("parseIstTimestampParts converts UTC timestamps to exact IST date and HH:MM", () => {
  assert.deepEqual(parseIstTimestampParts("2026-12-08T03:00:00+00:00"), {
    date: "2026-12-08",
    hm: "08:30",
  });
  assert.deepEqual(parseIstTimestampParts("2026-12-08T08:15:00+00:00"), {
    date: "2026-12-08",
    hm: "13:45",
  });
});

test("Student Tuesday 09:45 AM schedule assigns IN_PROGRESS to current class and SCHEDULED to upcoming classes", () => {
  const target = makeIstDate(2026, 12, 8, 9, 45);
  const studentDots: StudentDotLike[] = [
    {
      sessionId: "tue-p1",
      offeringId: "BCS503",
      date: "2026-12-08",
      startTime: "08:30",
      endTime: "09:30",
      subjectCode: "BCS503",
      subjectName: "Theory of Computation",
      status: "PRESENT",
    },
  ];
  const items = mergeScheduleForDate({
    targetDate: target,
    istNow: target,
    catalog: EMPTY_CATALOG,
    studentDots,
  });
  assert.deepEqual(
    items.map((i) => ({ start: i.startTime, status: i.slotStatus, marked: i.studentDot?.status })),
    [
      { start: "08:30", status: "COMPLETED", marked: "PRESENT" },
      { start: "09:30", status: "IN_PROGRESS", marked: undefined },
      { start: "11:00", status: "SCHEDULED", marked: undefined },
      { start: "12:00", status: "SCHEDULED", marked: undefined },
      { start: "13:45", status: "SCHEDULED", marked: undefined },
    ]
  );
  const slotInfo = detectActiveTimetableSlot();
  assert.equal(slotInfo.statusDescription.includes("&bull;"), false);
});
