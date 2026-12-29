import { NextResponse } from "next/server";
import cohortData from "@/lib/authoritative-cohort.json";
import { formatDepartmentLabel } from "@/lib/types";
import {
  buildBridgeAuthHeaders,
  createSupabaseServerClient,
  extractCallerJwt,
  resolveBridgeBaseUrls,
} from "@/lib/supabase-server";

export const dynamic = "force-dynamic";

interface CohortEntry {
  student_id?: string;
  usn: string;
  name: string;
  email: string;
  department?: string;
  section?: string;
  semester?: number;
}

const EDGE_LOCAL_API = "http://127.0.0.1:8000";

function buildUpstreamCandidates(slugPath: string): Array<{ url: string; headers: Record<string, string>; isLoopback: boolean }> {
  const { tunnelHttps } = resolveBridgeBaseUrls();
  const candidates: Array<{ url: string; headers: Record<string, string>; isLoopback: boolean }> = [
    {
      url: `${EDGE_LOCAL_API}/api/v1/biometrics/${slugPath}`,
      headers: {},
      isLoopback: true,
    },
  ];

  // Hermes Local Bridge exposes matching biometrics endpoints under /api/bridge/biometrics/*
  const bridgeSlug = slugPath.replace(/^validate-identity$/, "validate");
  if (tunnelHttps) {
    candidates.push({
      url: `${tunnelHttps}/api/bridge/biometrics/${bridgeSlug}`,
      headers: buildBridgeAuthHeaders(),
      isLoopback: false,
    });
  }
  const { localHttp } = resolveBridgeBaseUrls();
  candidates.push({
    url: `${localHttp}/api/bridge/biometrics/${bridgeSlug}`,
    headers: buildBridgeAuthHeaders(),
    isLoopback: true,
  });

  return candidates;
}

async function handleCloudCohortSearch(usn: string, request: Request) {
  const cleanUsn = usn.trim().toUpperCase();
  if (!cleanUsn) {
    return NextResponse.json({ error: "USN query parameter is required." }, { status: 400 });
  }
  if (cleanUsn.startsWith("1MS21CS")) {
    return NextResponse.json(
      { detail: `USN '${cleanUsn}' is a legacy fixture record and excluded from active cohort enrollment.` },
      { status: 400 }
    );
  }

  const { supabase } = createSupabaseServerClient(request);
  const { data: bioRow } = await supabase
    .from("student_biometrics")
    .select("usn, student_name, student_email, department, section, semester, enrolled_poses_count, is_active")
    .eq("usn", cleanUsn)
    .maybeSingle();

  const cohortStudents = (cohortData as { students?: CohortEntry[] }).students || [];
  const cohortMatch = cohortStudents.find((s) => s.usn.toUpperCase() === cleanUsn);

  const { data: stuRow } = await supabase
    .from("students")
    .select("student_id, usn, current_semester, users(full_name, email), departments(name)")
    .eq("usn", cleanUsn)
    .maybeSingle();

  if (!cohortMatch && !stuRow && !bioRow) {
    return NextResponse.json(
      { detail: `Student USN '${cleanUsn}' not found in authoritative cohort or cloud directory.` },
      { status: 404 }
    );
  }

  const stuUser = stuRow?.users as unknown as { full_name?: string; email?: string } | null;
  const stuDept = stuRow?.departments as unknown as { name?: string } | null;

  return NextResponse.json({
    status: "SUCCESS",
    student: {
      student_id: stuRow?.student_id || cohortMatch?.student_id || cleanUsn,
      usn: cleanUsn,
      name: stuUser?.full_name || bioRow?.student_name || cohortMatch?.name || cleanUsn,
      email: stuUser?.email || bioRow?.student_email || cohortMatch?.email || `${cleanUsn.toLowerCase()}@gmail.com`,
      department: formatDepartmentLabel(bioRow?.department || stuDept?.name || cohortMatch?.department),
      section: bioRow?.section || cohortMatch?.section || "5A",
      semester: bioRow?.semester || stuRow?.current_semester || cohortMatch?.semester || 5,
      biometric_enrolled: Boolean(bioRow && bioRow.is_active !== false),
      enrolled_poses_count: bioRow?.enrolled_poses_count || 0,
      is_gowrav: cleanUsn === "4MN24CI014",
    },
  });
}

async function handleCloudCohortRoster(request: Request) {
  const { supabase } = createSupabaseServerClient(request);
  const { data: bioRows } = await supabase
    .from("student_biometrics")
    .select("usn, enrolled_poses_count, is_active");
  const bioMap = new Map<string, number>();
  (bioRows || []).forEach((b) => {
    if (b.is_active !== false && b.usn) {
      bioMap.set(b.usn.toUpperCase(), b.enrolled_poses_count || 8);
    }
  });

  const cohortStudents = (cohortData as { students?: CohortEntry[] }).students || [];
  const students = cohortStudents.map((s) => {
    const usn = s.usn.toUpperCase();
    const poses = bioMap.get(usn) || 0;
    return {
      student_id: s.student_id || usn,
      usn,
      name: s.name,
      email: s.email,
      department: formatDepartmentLabel(s.department),
      section: s.section || "5A",
      semester: s.semester || 5,
      biometric_enrolled: poses > 0,
      enrolled_poses_count: poses,
      is_gowrav: usn === "4MN24CI014",
    };
  });

  return NextResponse.json({
    status: "SUCCESS",
    total_cohort_count: students.length,
    enrolled_count: students.filter((s) => s.biometric_enrolled).length,
    pending_count: students.filter((s) => !s.biometric_enrolled).length,
    gowrav_enrolled: bioMap.has("4MN24CI014"),
    students,
  });
}

export async function GET(request: Request, { params }: { params: Promise<{ slug?: string[] }> }) {
  const { slug = [] } = await params;
  const slugPath = slug.join("/");
  const { search, searchParams } = new URL(request.url);
  const callerJwt = extractCallerJwt(request);

  for (const candidate of buildUpstreamCandidates(slugPath)) {
    try {
      const targetUrl = `${candidate.url}${search}`;
      const headers: Record<string, string> = { ...candidate.headers };
      if (callerJwt && !headers.Authorization) {
        headers.Authorization = `Bearer ${callerJwt}`;
      }
      const res = await fetch(targetUrl, {
        headers,
        signal: AbortSignal.timeout(candidate.isLoopback ? 5000 : 8000),
      });
      if (res.ok || res.status === 400 || res.status === 404) {
        return NextResponse.json(await res.json(), { status: res.status });
      }
    } catch {
      // Try next upstream endpoint
    }
  }

  if (slugPath === "roster/search") {
    return handleCloudCohortSearch(searchParams.get("usn") || "", request);
  }
  if (slugPath === "roster") {
    return handleCloudCohortRoster(request);
  }

  return NextResponse.json(
    { detail: "Local Biometric Engine is offline. Connect the Edge Gateway (:8000) or Local Agent Bridge (:8765)." },
    { status: 503 }
  );
}

export async function POST(request: Request, { params }: { params: Promise<{ slug?: string[] }> }) {
  const { slug = [] } = await params;
  const slugPath = slug.join("/");
  const callerJwt = extractCallerJwt(request);
  const rawBody = await request.text();

  for (const candidate of buildUpstreamCandidates(slugPath)) {
    try {
      // Edge FastAPI requires Supabase Bearer JWT (not bridge pairing token) on /enroll & /evaluate-sample
      const isEdgeDirect = candidate.url.startsWith(EDGE_LOCAL_API);
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
        ...candidate.headers,
      };
      if (callerJwt) {
        headers.Authorization = `Bearer ${callerJwt}`;
        if (!isEdgeDirect && candidate.headers["X-Bridge-Token"]) {
          headers["X-Bridge-Token"] = candidate.headers["X-Bridge-Token"];
        }
      }
      const res = await fetch(candidate.url, {
        method: "POST",
        headers,
        body: rawBody,
        signal: AbortSignal.timeout(25000),
      });
      if (res.status !== 502 && res.status !== 503 && res.status !== 504) {
        const json = await res.json().catch(() => ({ detail: "Invalid JSON response from biometric engine." }));
        return NextResponse.json(json, { status: res.status });
      }
    } catch {
      // Try next upstream endpoint
    }
  }

  return NextResponse.json(
    {
      detail:
        "Face enrollment / sample evaluation requires the local Windows biometric hardware engine (:8000 or Local Agent Bridge :8765) to be online.",
    },
    { status: 503 }
  );
}
