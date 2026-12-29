import { NextResponse } from "next/server";
import { buildBridgeAuthHeaders, resolveBridgeBaseUrls } from "@/lib/supabase-server";

const ACADEMIC_MCP_TOOLS = [
  "investigate_attendance_anomaly",
  "get_student_shortage_analysis",
  "get_course_attendance_analysis",
  "summarize_class_attendance",
  "draft_attendance_correction",
  "get_daily_attendance_digest",
  "list_unresolved_exceptions",
  "generate_attendance_slides_presentation",
  "create_student_exception_form",
  "sync_form_exception_disputes",
  "sync_academic_courses",
  "schedule_academic_recovery_session",
  "query_historical_attendance",
  "get_subject_absence_analysis",
  "get_student_attendance_timeline",
  "compare_attendance_periods",
  "get_peak_absence_analysis",
  "gmail_search_recipients",
  "gmail_create_draft",
  "gmail_send_approved_message",
  "gmail_get_message_status",
  "gmail_search_messages",
  "gmail_read_message",
];

export async function handleHermesIntegrationsGet() {
  try {
    const res = await fetch("http://127.0.0.1:8000/api/v1/hermes/integrations", {
      signal: AbortSignal.timeout(1200),
    });
    if (res.ok) {
      const data = await res.json();
      return NextResponse.json(data);
    }
  } catch {
    // Fall through to Hermes Bridge / Cloud Mode status
  }

  let bridgeStatus: {
    status?: string;
    hermes_version?: string;
    model?: string;
    provider?: string;
  } | null = null;

  const { localHttp, tunnelHttps } = resolveBridgeBaseUrls();
  const bridgeCandidates = [localHttp, tunnelHttps].filter(Boolean);

  for (const baseUrl of bridgeCandidates) {
    try {
      const res = await fetch(`${baseUrl}/api/bridge/status`, {
        headers: buildBridgeAuthHeaders(),
        signal: AbortSignal.timeout(3500),
      });
      if (res.ok) {
        const json = await res.json();
        if (json?.status === "ONLINE") {
          bridgeStatus = json;
          break;
        }
      }
    } catch {
      // Try next bridge candidate
    }
  }

  const bridgeOnline = Boolean(bridgeStatus);

  return NextResponse.json({
    mode: bridgeOnline ? "BRIDGE_TUNNEL_LIVE" : "CLOUD_READONLY",
    integrations: [
      {
        id: "hermes_runtime",
        name: "AI Agent Runtime",
        provider: "Autonomous Agent Core",
        version: (bridgeStatus?.hermes_version || "Local Edge Gateway Required").replace(/Hermes\s+Agent/gi, "Agent").replace(/\bHermes\b/gi, "Agent"),
        status: bridgeOnline ? "HEALTHY" : "OFFLINE_EDGE",
        skills_loaded: 66,
        academic_skills_loaded: 6,
      },
      {
        id: "academic_operations_mcp",
        name: "Academic Operations MCP",
        transport: "Local FastAPI / STDIO JSON-RPC",
        status: bridgeOnline ? "BRIDGE_CONNECTED" : "OFFLINE_EDGE",
        tools_count: ACADEMIC_MCP_TOOLS.length,
        tools: ACADEMIC_MCP_TOOLS,
        last_verified_utc: new Date().toISOString(),
      },
      {
        id: "ai_providers",
        name: "AI Model Provider",
        active_provider: bridgeOnline ? "openai-codex" : "cloud-supabase-readonly",
        active_model: bridgeStatus?.model || "Live Postgres Fallback (Edge Offline)",
        status: bridgeOnline ? "CONFIGURED" : "OFFLINE_EDGE",
        supported_providers: ["nous", "nvidia", "openai-codex", "openrouter", "openai", "gemini", "anthropic"],
      },
      {
        id: "openai_codex",
        name: "OpenAI Codex (ChatGPT Subscription)",
        status: "OFFLINE_EDGE",
        is_connected: false,
        is_expired: false,
        models: [
          "gpt-6-luna",
          "gpt-5.6-luna",
          "gpt-5.6-terra",
          "gpt-6-luna-900k",
          "gpt-5.6-luna-900k",
          "gpt-5.6-terra-900k",
        ],
      },
      {
        id: "nous_portal",
        name: "Nous Portal (Nous Research)",
        status: "OFFLINE_EDGE",
        portal_url: "https://portal.nousresearch.com/manage-subscription",
        tool_calling_verified: false,
        description: "Connect your local Agent Edge Gateway (:8000) to run live model inference.",
      },
      {
        id: "google_workspace",
        name: "Google Workspace Integration",
        status: "OFFLINE_EDGE",
        has_credentials: false,
        services_available: [
          { name: "Gmail", capability: "Inbox search & shortage alerts", status: "LOCAL_BRIDGE_REQUIRED" },
          { name: "Google Drive", capability: "Record folders & exports", status: "LOCAL_BRIDGE_REQUIRED" },
          { name: "Google Sheets", capability: "Monthly VTU attendance ledgers", status: "LOCAL_BRIDGE_REQUIRED" },
          { name: "Google Docs", capability: "Attendance review documents", status: "LOCAL_BRIDGE_REQUIRED" },
          { name: "Google Slides", capability: "16:9 attendance report deck", status: "LOCAL_BRIDGE_REQUIRED" },
          { name: "Google Calendar", capability: "Recovery & timetable sync", status: "LOCAL_BRIDGE_REQUIRED" },
          { name: "Google Forms", capability: "Student exception intake", status: "LOCAL_BRIDGE_REQUIRED" },
          { name: "Google Classroom", capability: "Academic Course Adapter", status: "LOCAL_BRIDGE_REQUIRED" },
          { name: "Google Tasks", capability: "Faculty follow-up queue", status: "LOCAL_BRIDGE_REQUIRED" },
        ],
      },
    ],
    timestamp_utc: new Date().toISOString(),
  });
}

export async function handleHermesIntegrationsModelPost(request: Request) {
  let body: { provider?: string; model?: string; api_key?: string } = {};
  try {
    body = await request.json();
  } catch {
    body = {};
  }

  try {
    const res = await fetch("http://127.0.0.1:8000/api/v1/hermes/integrations/model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(1500),
    });
    if (res.ok) {
      return NextResponse.json(await res.json());
    }
  } catch {
    // Fall through cleanly
  }

  return NextResponse.json(
    {
      status: "OFFLINE_EDGE",
      error: "Cannot change AI provider runtime when local Edge Gateway (:8000) is offline.",
    },
    { status: 503 }
  );
}

export async function handleHermesCodexModelsGet() {
  try {
    const res = await fetch("http://127.0.0.1:8000/api/v1/hermes/codex/models", {
      signal: AbortSignal.timeout(1200),
    });
    if (res.ok) {
      return NextResponse.json(await res.json());
    }
  } catch {
    // Fallback static model list
  }

  return NextResponse.json({
    models: [
      "gpt-6-luna",
      "gpt-5.6-luna",
      "gpt-5.6-terra",
      "gpt-6-luna-900k",
      "gpt-5.6-luna-900k",
      "gpt-5.6-terra-900k",
    ],
  });
}
