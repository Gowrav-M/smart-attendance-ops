import { NextResponse } from "next/server";
import { createSupabaseServerClient } from "@/lib/supabase-server";
import { handleHermesChat } from "@/lib/hermes/chat-handler";
import { handleHermesSimulationApi } from "@/lib/hermes/simulation-api-handler";
import { handleHermesHistorical } from "@/lib/hermes/historical-handler";
import {
  handleHermesAuthCodexGet,
  handleHermesAuthCodexPost,
} from "@/lib/hermes/auth-codex-handler";
import {
  handleHermesIntegrationsGet,
  handleHermesIntegrationsModelPost,
  handleHermesCodexModelsGet,
} from "@/lib/hermes/integrations-handler";
import { handleHermesGmailSend } from "@/lib/hermes/gmail-handler";
import {
  handleBridgeStatus,
  handleBridgeCameraStatus,
  handleBridgeCameraFrame,
  handleBridgeCameraSnapshot,
  handleBridgeCameraBurst,
  handleBridgeBriefingsGet,
  handleBridgeBriefingRunNow,
  handleBridgeBriefingAck,
  handleBridgeCronJobsGet,
  handleBridgeCronJobAction,
  handleBridgeScreenFrame,
  handleBridgeUpload,
  handleBridgeVoiceTranscribe,
  handleBridgeArtifactDownload,
} from "@/lib/hermes/bridge-proxy";
import { getAuthenticatedCaller } from "@/lib/supabase-server";
import bridgeConfig from "@/lib/hermes/bridge_connection.json";

export const maxDuration = 60;
export const dynamic = "force-dynamic";

type RouteContext = {
  params: { slug?: string[] } | Promise<{ slug?: string[] }>;
};

async function getSlug(context: RouteContext): Promise<string[]> {
  const resolved = await Promise.resolve(context.params);
  return resolved?.slug || [];
}

async function handleProposalReview(proposalId: string, request: Request) {
  let body: { reviewer_user_id?: string; approved?: boolean; review_notes?: string } = {};
  try {
    body = await request.json();
  } catch {
    body = {};
  }

  // 1. Try local FastAPI backend first when reachable
  try {
    const backendRes = await fetch(
      `http://127.0.0.1:8000/api/v1/hermes/proposals/${encodeURIComponent(proposalId)}/review`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(2500),
      }
    );
    if (backendRes.ok) {
      return NextResponse.json(await backendRes.json());
    }
  } catch {
    // Cloud fallback via Supabase
  }

  const nextStatus = body.approved ? "APPROVED" : "REJECTED";
  const nowIso = new Date().toISOString();
  const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
    body.reviewer_user_id || ""
  );

  const { supabase } = createSupabaseServerClient(request);
  const { data, error } = await supabase
    .from("attendance_correction_proposals")
    .update({
      status: nextStatus,
      reviewed_by: isUuid ? body.reviewer_user_id : null,
      review_notes: body.review_notes || `${nextStatus} via Academic Cloud Review`,
      reviewed_at: nowIso,
    })
    .eq("proposal_id", proposalId)
    .select("proposal_id, status, reviewed_by, reviewed_at")
    .maybeSingle();

  if (error || !data) {
    return NextResponse.json(
      { detail: error?.message || "Proposal not found or unauthorized to review" },
      { status: error ? 403 : 404 }
    );
  }

  return NextResponse.json({
    status: "SUCCESS",
    proposal: {
      id: data.proposal_id,
      status: data.status === "APPROVED" ? "FACULTY_APPROVED" : "FACULTY_REJECTED",
      reviewed_by: data.reviewed_by || body.reviewer_user_id || "Registrar",
      reviewed_at: data.reviewed_at,
    },
  });
}

export async function GET(request: Request, context: RouteContext) {
  const slug = await getSlug(context);
  const head = slug[0] || "";

  if (head === "bridge") {
    if (slug[1] === "config") return NextResponse.json(bridgeConfig);
    if (slug[1] === "status") return handleBridgeStatus(request);
    if (slug[1] === "camera" && slug[2] === "status") return handleBridgeCameraStatus();
    if (slug[1] === "camera" && slug[2] === "frame") return handleBridgeCameraFrame();
    if (slug[1] === "briefings") return handleBridgeBriefingsGet(request);
    if (slug[1] === "cron" && slug[2] === "jobs") return handleBridgeCronJobsGet();
    if (slug[1] === "artifacts") return handleBridgeArtifactDownload(slug.slice(2).join("/"));
  }

  if (head === "integrations") return handleHermesIntegrationsGet();
  if (head === "codex" && slug[1] === "models") return handleHermesCodexModelsGet();
  if (head === "auth" && slug[1] === "codex") return handleHermesAuthCodexGet(slug[2] || "status");
  if (head === "historical") return handleHermesHistorical(slug.slice(1), request);
  if (head === "simulation") return handleHermesSimulationApi(slug.slice(1), request);

    return NextResponse.json(
      { error: "Unknown Agent endpoint", path: slug.join("/") },
      { status: 404 }
    );
}

async function handleUnifiedActionApprove(request: Request) {
  const caller = await getAuthenticatedCaller(request);
  const { supabase } = caller || createSupabaseServerClient(request);
  const body = (await request.json().catch(() => ({}))) as {
    action_kind?: "CONFLICT_RESOLUTION" | "DISPUTE_ADJUDICATION" | "ATTENDANCE_PROPOSAL" | "VISION_ROLLCALL_STAGE";
    target_id?: string;
    session_id?: string | null;
    student_id?: string | null;
    student_usn?: string;
    current_status?: string;
    proposed_status?: string;
    reason?: string;
    approved?: boolean;
    apply_direct?: boolean;
    reviewer_user_id?: string;
    role?: string;
    students?: Array<{
      student_usn: string;
      student_id?: string;
      current_status?: string;
      proposed_status?: string;
      similarity_score?: number;
      frame_hits?: number;
    }>;
  };

  const rawRole = String(caller?.role || body.role || "FACULTY").toUpperCase();
  const callerRole = rawRole === "HOD" || rawRole === "DEAN" ? "FACULTY" : rawRole;
  if (!["FACULTY", "ADMIN", "SYSTEM"].includes(callerRole)) {
    return NextResponse.json({ detail: "Unauthorized: Faculty or Admin access required." }, { status: 403 });
  }
  const actorUuid = caller?.userId || body.reviewer_user_id || "";
  const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(actorUuid);
  const nowIso = new Date().toISOString();

  if (body.action_kind === "CONFLICT_RESOLUTION" && body.target_id) {
    const approved = body.approved !== false;
    const resolutionStatus = approved ? "RESOLVED_ACCEPTED" : "RESOLVED_REJECTED";
    const { error } = await supabase
      .from("attendance_conflicts")
      .update({
        resolution_status: resolutionStatus,
        ...(isUuid ? { resolved_by: actorUuid } : {}),
        resolution_notes: body.reason || `${resolutionStatus} via Agent Co-Pilot 1-Click Review`,
        resolved_at: nowIso,
      })
      .eq("conflict_id", body.target_id);
    if (error) return NextResponse.json({ detail: error.message }, { status: 403 });

    if (approved && body.session_id && body.student_id && isUuid) {
      const targetStatus = body.proposed_status || "PRESENT";
      const { error: rpcErr } = await supabase.rpc("faculty_mark_attendance", {
        p_session_id: body.session_id,
        p_student_id: body.student_id,
        p_status: targetStatus,
        p_notes: body.reason || "Resolved conflict via Faculty/Admin review",
      });
      if (rpcErr) {
        await supabase.from("final_attendance_records").upsert(
          {
            session_id: body.session_id,
            student_id: body.student_id,
            status: targetStatus,
            verification_method: "TEACHER_MANUAL_OVERRIDE",
            verified_at: nowIso,
            finalized_by: actorUuid,
            sync_status: "SYNCED",
            conflict_flag: false,
          },
          { onConflict: "session_id,student_id" }
        );
      }
    }
    return NextResponse.json({ status: "SUCCESS", final_status: resolutionStatus });
  }

  if (body.action_kind === "DISPUTE_ADJUDICATION" && body.target_id) {
    const approved = body.approved !== false;
    const finalStatus = approved ? "APPROVED" : "REJECTED";
    const { error } = await supabase
      .from("student_correction_requests")
      .update({
        status: finalStatus,
        ...(isUuid ? { adjudicated_by: actorUuid } : {}),
        adjudication_notes: approved
          ? "Approved via 1-Click Faculty Review."
          : "Declined via Faculty review.",
        updated_at: nowIso,
      })
      .eq("request_id", body.target_id);
    if (error) return NextResponse.json({ detail: error.message }, { status: 403 });

    if (approved && body.session_id && body.student_id && isUuid) {
      const targetStatus = body.proposed_status || "PRESENT";
      const { error: rpcErr } = await supabase.rpc("faculty_mark_attendance", {
        p_session_id: body.session_id,
        p_student_id: body.student_id,
        p_status: targetStatus,
        p_notes: "Student correction request approved",
      });
      if (rpcErr) {
        await supabase.from("final_attendance_records").upsert(
          {
            session_id: body.session_id,
            student_id: body.student_id,
            status: targetStatus,
            verification_method: "TEACHER_MANUAL_OVERRIDE",
            verified_at: nowIso,
            finalized_by: actorUuid,
            conflict_flag: false,
          },
          { onConflict: "session_id,student_id" }
        );
      }
    }
    return NextResponse.json({ status: "SUCCESS", final_status: finalStatus });
  }

  if (body.action_kind === "VISION_ROLLCALL_STAGE") {
    const items = body.students || [];
    if (!body.session_id || items.length === 0) {
      return NextResponse.json({ detail: "Missing session_id or selected students for roll-call stage." }, { status: 400 });
    }
    if (!isUuid) {
      return NextResponse.json({ detail: "Sign in with an active Supabase Faculty/Admin account to write roll-call records." }, { status: 401 });
    }
    let updatedCount = 0;
    for (const s of items) {
      let stuUuid = s.student_id && /^[0-9a-f]{8}-/i.test(s.student_id) ? s.student_id : null;
      if (!stuUuid && s.student_usn) {
        const { data: stuRow } = await supabase
          .from("students")
          .select("student_id")
          .eq("usn", s.student_usn.toUpperCase())
          .maybeSingle();
        stuUuid = stuRow?.student_id || null;
      }
      if (!stuUuid) continue;

      if (body.apply_direct) {
        const targetStatus = s.proposed_status || "PRESENT";
        const { error: rpcErr } = await supabase.rpc("faculty_mark_attendance", {
          p_session_id: body.session_id,
          p_student_id: stuUuid,
          p_status: targetStatus,
          p_notes: "Classroom Vision Burst Biometric Verification",
        });
        if (!rpcErr) {
          updatedCount += 1;
        } else {
          const { error } = await supabase.from("final_attendance_records").upsert(
            {
              session_id: body.session_id,
              student_id: stuUuid,
              status: targetStatus,
              verification_method: "FACE_MATCH_WITH_LIVENESS",
              verified_at: nowIso,
              finalized_by: actorUuid,
              conflict_flag: false,
            },
            { onConflict: "session_id,student_id" }
          );
          if (!error) updatedCount += 1;
        }
      } else {
        const { error } = await supabase.from("attendance_correction_proposals").insert({
          session_id: body.session_id,
          student_id: stuUuid,
          proposed_by_faculty_id: actorUuid,
          current_status: s.current_status === "UNRECORDED" || !s.current_status ? "ABSENT" : s.current_status,
          proposed_status: s.proposed_status || "PRESENT",
          reason: `Multi-frame live classroom burst match (${s.frame_hits || 2} hits, sim ${s.similarity_score || "verified"}).`,
          evidence_reference: `vision_burst:${s.student_usn}`,
          status: "PENDING",
        });
        if (!error) updatedCount += 1;
      }
    }
    return NextResponse.json({ status: "SUCCESS", updated_count: updatedCount, final_status: body.apply_direct ? "APPROVED" : "PENDING" });
  }

  // Default: ATTENDANCE_PROPOSAL
  const approved = body.approved !== false;
  if (approved && ["ADMIN", "SYSTEM"].includes(callerRole) && body.target_id && /^[0-9a-f]{8}-/i.test(body.target_id)) {
    const { error: rpcErr } = await supabase.rpc("approve_attendance_correction_proposal", {
      p_proposal_id: body.target_id,
      p_notes: body.reason || "Approved via Agent Co-Pilot",
    });
    if (!rpcErr) {
      return NextResponse.json({ status: "SUCCESS", final_status: "APPROVED" });
    }
  }
  if (body.target_id) {
    const res = await handleProposalReview(
      body.target_id,
      new Request(request.url, {
        method: "POST",
        headers: request.headers,
        body: JSON.stringify({
          reviewer_user_id: actorUuid || "faculty",
          approved,
          review_notes: body.reason,
        }),
      })
    );
    return res;
  }

  return NextResponse.json({ detail: "Unsupported approval action payload" }, { status: 400 });
}

export async function POST(request: Request, context: RouteContext) {
  const slug = await getSlug(context);
  const head = slug[0] || "";

  if (head === "chat") return handleHermesChat(request);

  if (head === "bridge") {
    if (slug[1] === "upload") return handleBridgeUpload(request);
    if (slug[1] === "voice" && slug[2] === "transcribe") return handleBridgeVoiceTranscribe(request);
    if (slug[1] === "camera" && slug[2] === "snapshot") return handleBridgeCameraSnapshot(request);
    if (slug[1] === "camera" && slug[2] === "burst") return handleBridgeCameraBurst(request);
    if (slug[1] === "briefings" && slug[2] === "run-now") return handleBridgeBriefingRunNow(request);
    if (slug[1] === "briefings" && slug[2] && slug[3] === "ack") return handleBridgeBriefingAck(slug[2], request);
    if (slug[1] === "cron" && slug[2] === "jobs" && slug[3] && slug[4] === "action") {
      return handleBridgeCronJobAction(slug[3], request);
    }
    if (slug[1] === "screen" && slug[2] === "frame") return handleBridgeScreenFrame(request);
  }

  if (head === "actions" && slug[1] === "approve") {
    return handleUnifiedActionApprove(request);
  }

  if (head === "proposals" && slug[1] && slug[2] === "review") {
    return handleProposalReview(slug[1], request);
  }

  if (head === "gmail" && slug[1] === "send") return handleHermesGmailSend(request);
  if (head === "integrations" && slug[1] === "model") return handleHermesIntegrationsModelPost(request);
  if (head === "auth" && slug[1] === "codex") return handleHermesAuthCodexPost(slug[2] || "start", request);

  return NextResponse.json(
    { error: "Unknown Agent POST endpoint", path: slug.join("/") },
    { status: 404 }
  );
}
