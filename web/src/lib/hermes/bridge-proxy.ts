import { NextResponse } from "next/server";
import {
  buildBridgeAuthHeaders,
  getAuthenticatedCaller,
  mintBridgeWsTicket,
  resolveBridgeBaseUrls,
} from "@/lib/supabase-server";

function getCandidateUrls(): string[] {
  const { localHttp, tunnelHttps } = resolveBridgeBaseUrls();
  return [localHttp, tunnelHttps].filter(Boolean);
}

export async function handleBridgeStatus(request?: Request): Promise<Response> {
  const urls = resolveBridgeBaseUrls();
  const headers = buildBridgeAuthHeaders();
  const caller = request ? await getAuthenticatedCaller(request).catch(() => null) : null;

  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/status`, {
        headers,
        signal: AbortSignal.timeout(5000),
      });
      if (res.ok) {
        const data = (await res.json()) as Record<string, unknown>;
        const safeData = { ...data };
        delete safeData.pairing_token;

        const wsTicket = caller ? mintBridgeWsTicket(caller.role) : null;
        return NextResponse.json({
          ...safeData,
          active_endpoint: baseUrl,
          ...(wsTicket ? { ws_ticket: wsTicket } : {}),
          ws_urls: {
            localWs: urls.localWs,
            tunnelWs: urls.tunnelWs || null,
            localCameraWs: urls.localCameraWs,
            tunnelCameraWs: urls.tunnelCameraWs || null,
          },
        });
      }
    } catch {
      // Try next candidate
    }
  }

  return NextResponse.json(
    {
      status: "OFFLINE",
      message: "Attendance processing service is offline. Please check connection.",
      token_required: true,
      workspace_root: "D:\\SmartAttendanceAgent\\workspace",
      model: "gpt-6-luna",
    },
    { status: 503 }
  );
}

export async function handleBridgeCameraStatus(): Promise<Response> {
  const headers = buildBridgeAuthHeaders();
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/camera/status`, {
        headers,
        signal: AbortSignal.timeout(5000),
      });
      if (res.ok) {
        const data = await res.json();
        return NextResponse.json(data);
      }
    } catch {
      // Try next candidate
    }
  }

  return NextResponse.json(
    { connected: false, message: "Local bridge offline" },
    { status: 503 }
  );
}

export async function handleBridgeCameraFrame(): Promise<Response> {
  const headers = buildBridgeAuthHeaders();
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/camera/frame`, {
        headers,
        signal: AbortSignal.timeout(4000),
      });
      if (res.ok) {
        const imageBlob = await res.blob();
        return new Response(imageBlob, {
          status: 200,
          headers: {
            "Content-Type": "image/jpeg",
            "Cache-Control": "no-cache, no-store, must-revalidate",
          },
        });
      }
    } catch {
      // Try next candidate
    }
  }

  return NextResponse.json(
    { error: "Physical laptop camera is offline." },
    { status: 503 }
  );
}

export async function handleBridgeCameraSnapshot(request?: Request): Promise<Response> {
  let bodyJson: Record<string, unknown> | null = null;
  if (request) {
    try {
      bodyJson = await request.json();
    } catch {
      bodyJson = null;
    }
  }

  const headers = buildBridgeAuthHeaders({ "Content-Type": "application/json" });
  for (const baseUrl of getCandidateUrls()) {
    try {
      const fetchOptions: RequestInit = {
        method: "POST",
        headers,
        signal: AbortSignal.timeout(10000),
      };
      if (bodyJson) {
        fetchOptions.body = JSON.stringify(bodyJson);
      }
      const res = await fetch(`${baseUrl}/api/bridge/camera/snapshot`, fetchOptions);
      if (res.ok) {
        const data = await res.json();
        return NextResponse.json(data);
      }
    } catch {
      // Try next candidate
    }
  }

  return NextResponse.json(
    { error: "Attendance processing service is offline. Please check connection." },
    { status: 503 }
  );
}

export async function handleBridgeCameraBurst(request?: Request): Promise<Response> {
  const bodyJson = request ? await request.json().catch(() => ({})) : {};
  const headers = buildBridgeAuthHeaders({ "Content-Type": "application/json" });
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/camera/burst`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          num_frames: Number((bodyJson as Record<string, unknown>).num_frames || 4),
          interval_ms: Number((bodyJson as Record<string, unknown>).interval_ms || 450),
        }),
        signal: AbortSignal.timeout(20000),
      });
      if (res.ok) {
        return NextResponse.json(await res.json());
      }
    } catch {
      // Try next candidate
    }
  }
  return NextResponse.json(
    { error: "Camera burst capture service is offline." },
    { status: 503 }
  );
}

export async function handleBridgeBriefingsGet(request: Request): Promise<Response> {
  const caller = await getAuthenticatedCaller(request).catch(() => null);
  const headers = buildBridgeAuthHeaders(
    caller?.accessToken ? { "X-Supabase-Token": caller.accessToken } : undefined
  );
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/briefings`, {
        headers,
        signal: AbortSignal.timeout(8000),
      });
      if (res.ok) {
        const data = await res.json();
        return NextResponse.json({
          ...data,
          caller_role: caller?.role || "FACULTY",
        });
      }
    } catch {
      // Try next candidate
    }
  }
  return NextResponse.json(
    {
      status: "OFFLINE",
      unacknowledged_briefings: 0,
      live_pending_counts: { conflicts: 0, student_disputes: 0, correction_proposals: 0, total_actionable: 0 },
      briefings: [],
      cron_logs: [],
    },
    { status: 200 }
  );
}

export async function handleBridgeBriefingRunNow(request: Request): Promise<Response> {
  const caller = await getAuthenticatedCaller(request).catch(() => null);
  const body = (await request.json().catch(() => ({}))) as { days_back?: number };
  const daysBack = Number(body.days_back || 7);
  const headers = buildBridgeAuthHeaders(
    caller?.accessToken ? { "X-Supabase-Token": caller.accessToken } : undefined
  );
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/briefings/run-now?days_back=${encodeURIComponent(String(daysBack))}`, {
        method: "POST",
        headers,
        signal: AbortSignal.timeout(25000),
      });
      if (res.ok) {
        const data = await res.json();
        return NextResponse.json({ ...data, triggered_by: caller?.email || "faculty" });
      }
    } catch {
      // Try next candidate
    }
  }
  return NextResponse.json({ error: "Local Agent Bridge offline; cannot run Gmail triage." }, { status: 503 });
}

export async function handleBridgeBriefingAck(briefingId: string, request: Request): Promise<Response> {
  const caller = await getAuthenticatedCaller(request).catch(() => null);
  const reviewer = caller?.userId || "faculty";
  const headers = buildBridgeAuthHeaders();
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(
        `${baseUrl}/api/bridge/briefings/${encodeURIComponent(briefingId)}/ack?reviewer_user_id=${encodeURIComponent(reviewer)}`,
        {
          method: "POST",
          headers,
          signal: AbortSignal.timeout(8000),
        }
      );
      if (res.ok) {
        return NextResponse.json(await res.json());
      }
    } catch {
      // Try next candidate
    }
  }
  return NextResponse.json({ error: "Bridge offline" }, { status: 503 });
}

export async function handleBridgeCronJobsGet(): Promise<Response> {
  const headers = buildBridgeAuthHeaders();
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/cron/jobs`, {
        headers,
        signal: AbortSignal.timeout(6000),
      });
      if (res.ok) {
        return NextResponse.json(await res.json());
      }
    } catch {
      // Try next candidate
    }
  }
  return NextResponse.json(
    { status: "OFFLINE", active_count: 0, total_count: 0, jobs: [] },
    { status: 200 }
  );
}

export async function handleBridgeCronJobAction(jobId: string, request: Request): Promise<Response> {
  const body = (await request.json().catch(() => ({}))) as { action?: string };
  const headers = buildBridgeAuthHeaders({ "Content-Type": "application/json" });
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/cron/jobs/${encodeURIComponent(jobId)}/action`, {
        method: "POST",
        headers,
        body: JSON.stringify({ action: body.action || "pause" }),
        signal: AbortSignal.timeout(15000),
      });
      if (res.ok) {
        return NextResponse.json(await res.json());
      }
    } catch {
      // Try next candidate
    }
  }
  return NextResponse.json({ error: "Bridge offline" }, { status: 503 });
}

export async function handleBridgeScreenFrame(request: Request): Promise<Response> {
  const body = await request.json().catch(() => ({}));
  const headers = buildBridgeAuthHeaders({ "Content-Type": "application/json" });
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/screen/frame`, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(15000),
      });
      if (res.ok) {
        const data = await res.json();
        return NextResponse.json(data);
      }
    } catch {
      // Try next candidate
    }
  }

  return NextResponse.json(
    { error: "Attendance processing service is offline. Please check connection." },
    { status: 503 }
  );
}

export async function handleBridgeUpload(request: Request): Promise<Response> {
  const formData = await request.formData().catch(() => null);
  if (!formData) {
    return NextResponse.json({ error: "Missing formData" }, { status: 400 });
  }

  const headers = buildBridgeAuthHeaders();
  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/upload`, {
        method: "POST",
        headers,
        body: formData,
        signal: AbortSignal.timeout(30000),
      });
      if (res.ok) {
        const data = await res.json();
        return NextResponse.json(data);
      }
    } catch {
      // Try next candidate
    }
  }

  return NextResponse.json(
    { error: "Attendance processing service is offline. Please check connection." },
    { status: 503 }
  );
}

export async function handleBridgeVoiceTranscribe(request: Request): Promise<Response> {
  const incomingFormData = await request.formData().catch(() => null);
  const audioEntry = incomingFormData?.get("file");
  if (!incomingFormData || !(audioEntry instanceof Blob)) {
    return NextResponse.json({ error: "Missing audio recording payload." }, { status: 400 });
  }

  const audioBuffer = await audioEntry.arrayBuffer();
  const audioType = audioEntry.type || "audio/webm";
  const fileName = audioEntry instanceof File && audioEntry.name ? audioEntry.name : "voice_input.webm";
  const model = String(incomingFormData.get("model") || "saaras:v3");
  const languageCode = String(incomingFormData.get("language_code") || "en-IN");
  const mode = String(incomingFormData.get("mode") || "translate");

  const headers = buildBridgeAuthHeaders();
  for (const baseUrl of getCandidateUrls()) {
    try {
      const outbound = new FormData();
      outbound.append("file", new Blob([audioBuffer], { type: audioType }), fileName);
      outbound.append("model", model);
      outbound.append("language_code", languageCode);
      outbound.append("mode", mode);

      const res = await fetch(`${baseUrl}/api/bridge/voice/transcribe`, {
        method: "POST",
        headers,
        body: outbound,
        signal: AbortSignal.timeout(30000),
      });
      if (res.ok) {
        const data = await res.json();
        return NextResponse.json(data);
      } else {
        const errJson = await res.json().catch(() => ({ error: `Voice service returned HTTP ${res.status}` }));
        if (res.status >= 400 && res.status < 600) {
          return NextResponse.json(errJson, { status: res.status });
        }
      }
    } catch {
      // Try next candidate
    }
  }

  return NextResponse.json(
    { error: "Sarvam voice transcription service is offline. Ensure the Classroom Bridge is running." },
    { status: 503 }
  );
}

function getArtifactMimeType(pathOrName: string): string {
  const lower = pathOrName.toLowerCase();
  if (lower.endsWith(".pdf")) return "application/pdf";
  if (lower.endsWith(".csv")) return "text/csv; charset=utf-8";
  if (lower.endsWith(".txt")) return "text/plain; charset=utf-8";
  if (lower.endsWith(".md")) return "text/markdown; charset=utf-8";
  if (lower.endsWith(".json")) return "application/json";
  if (lower.endsWith(".xlsx")) return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
  if (lower.endsWith(".pptx")) return "application/vnd.openxmlformats-officedocument.presentationml.presentation";
  if (lower.endsWith(".docx")) return "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  if (lower.endsWith(".png")) return "image/png";
  if (lower.endsWith(".webp")) return "image/webp";
  if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
  return "application/octet-stream";
}

export async function handleBridgeArtifactDownload(artifactPath: string): Promise<Response> {
  const headers = buildBridgeAuthHeaders();
  const cleanPath = artifactPath.replace(/^\/+/, "");
  const isImage = /\.(jpg|jpeg|png|webp|gif|svg)$/i.test(cleanPath);

  for (const baseUrl of getCandidateUrls()) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/artifacts/${cleanPath}`, {
        headers,
        signal: AbortSignal.timeout(10000),
      });
      if (res.ok) {
        const blob = await res.blob();
        const respHeaders = new Headers();
        const mime = getArtifactMimeType(cleanPath) || res.headers.get("Content-Type") || "application/octet-stream";
        respHeaders.set("Content-Type", mime);
        respHeaders.set(
          "Content-Disposition",
          isImage
            ? "inline"
            : (res.headers.get("Content-Disposition") || `attachment; filename="${cleanPath.split("/").pop()}"`)
        );
        respHeaders.set("Cache-Control", "no-cache, no-store, must-revalidate");
        return new Response(blob, { status: 200, headers: respHeaders });
      }
    } catch {
      // Try next candidate
    }
  }

  // Contained Local Windows Disk Fallback (prevents path-traversal outside allowed artifact roots)
  try {
    const fs = await import("fs");
    const path = await import("path");
    const slashPath = cleanPath.replace(/\\/g, "/");
    const baseName = path.basename(slashPath);
    const localAppData = process.env.LOCALAPPDATA || "C:\\Users\\gowra\\AppData\\Local";
    const workspaceRoot = path.resolve("D:\\SmartAttendanceAgent\\workspace");
    const scratchRoot = path.resolve(localAppData, "hermes", "cache", "scratch");
    const candidates: Array<{ root: string; full: string }> = [
      { root: workspaceRoot, full: path.resolve(workspaceRoot, slashPath) },
      { root: workspaceRoot, full: path.resolve(workspaceRoot, "generated_pdfs", baseName) },
      { root: workspaceRoot, full: path.resolve(workspaceRoot, "reports", baseName) },
      { root: workspaceRoot, full: path.resolve(workspaceRoot, "images", baseName) },
      { root: workspaceRoot, full: path.resolve(workspaceRoot, "uploads", baseName) },
      { root: scratchRoot, full: path.resolve(scratchRoot, baseName) },
    ];
    for (const { root, full } of candidates) {
      if (!full.startsWith(root + path.sep) && full !== root) continue;
      if (fs.existsSync(full) && fs.statSync(full).isFile()) {
        const fileBuf = fs.readFileSync(full);
        const respHeaders = new Headers();
        respHeaders.set("Content-Type", getArtifactMimeType(full));
        respHeaders.set("Content-Disposition", isImage ? "inline" : `attachment; filename="${baseName}"`);
        respHeaders.set("Cache-Control", "no-cache, no-store, must-revalidate");
        return new Response(fileBuf, { status: 200, headers: respHeaders });
      }
    }
  } catch {
    // Ignore disk fallback errors
  }

  return NextResponse.json(
    { error: "Artifact not found or attendance service is offline." },
    { status: 404 }
  );
}
