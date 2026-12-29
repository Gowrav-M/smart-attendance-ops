import { NextResponse } from "next/server";
import { buildBridgeAuthHeaders, extractCallerJwt, resolveBridgeBaseUrls } from "@/lib/supabase-server";

export const dynamic = "force-dynamic";

const EDGE_LOCAL_API = "http://127.0.0.1:8000";
const ALLOWED_GET_SLUGS = new Set(["subjects", "session", "state"]);
const ALLOWED_POST_SLUGS = new Set(["subject", "refresh"]);

function buildKioskUpstreams(slugPath: string): Array<{ url: string; headers: Record<string, string>; isLoopback: boolean }> {
  const { tunnelHttps, localHttp } = resolveBridgeBaseUrls();
  const candidates: Array<{ url: string; headers: Record<string, string>; isLoopback: boolean }> = [
    {
      url: `${EDGE_LOCAL_API}/api/v1/kiosk/${slugPath}`,
      headers: {},
      isLoopback: true,
    },
  ];
  if (tunnelHttps) {
    candidates.push({
      url: `${tunnelHttps}/api/bridge/kiosk/${slugPath}`,
      headers: buildBridgeAuthHeaders(),
      isLoopback: false,
    });
  }
  candidates.push({
    url: `${localHttp}/api/bridge/kiosk/${slugPath}`,
    headers: buildBridgeAuthHeaders(),
    isLoopback: true,
  });
  return candidates;
}

export async function GET(request: Request, { params }: { params: Promise<{ slug?: string[] }> }) {
  const { slug = [] } = await params;
  const slugPath = slug.join("/");
  if (!ALLOWED_GET_SLUGS.has(slugPath)) {
    return NextResponse.json({ detail: `Unsupported kiosk GET route: ${slugPath}` }, { status: 404 });
  }

  const callerJwt = extractCallerJwt(request);
  const { search } = new URL(request.url);

  for (const candidate of buildKioskUpstreams(slugPath)) {
    try {
      const headers: Record<string, string> = { ...candidate.headers };
      if (callerJwt && !headers.Authorization) {
        headers.Authorization = `Bearer ${callerJwt}`;
      }
      const res = await fetch(`${candidate.url}${search}`, {
        headers,
        signal: AbortSignal.timeout(candidate.isLoopback ? 3000 : 8000),
      });
      if (res.ok || res.status === 400 || res.status === 404) {
        return NextResponse.json(await res.json(), { status: res.status });
      }
    } catch {
      // Try next upstream
    }
  }

  return NextResponse.json(
    {
      mode: "OFFLINE",
      is_standby: true,
      selected_subject_code: "AUTO",
      active_session: {
        subject_code: null,
        subject_name: "Edge Kiosk Offline",
        faculty_name: "---",
        is_standby: true,
        is_override: false,
      },
      subjects: [],
    },
    { status: 200 }
  );
}

export async function POST(request: Request, { params }: { params: Promise<{ slug?: string[] }> }) {
  const { slug = [] } = await params;
  const slugPath = slug.join("/");
  if (!ALLOWED_POST_SLUGS.has(slugPath)) {
    return NextResponse.json({ detail: `Unsupported kiosk POST route: ${slugPath}` }, { status: 404 });
  }

  const callerJwt = extractCallerJwt(request);
  const rawBody = await request.text();

  for (const candidate of buildKioskUpstreams(slugPath)) {
    try {
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
        ...candidate.headers,
      };
      if (callerJwt && !headers.Authorization) {
        headers.Authorization = `Bearer ${callerJwt}`;
      }
      const res = await fetch(candidate.url, {
        method: "POST",
        headers,
        body: rawBody || "{}",
        signal: AbortSignal.timeout(candidate.isLoopback ? 5000 : 10000),
      });
      const text = await res.text();
      let jsonBody: unknown = {};
      try {
        jsonBody = text ? JSON.parse(text) : {};
      } catch {
        jsonBody = { detail: text };
      }
      if (res.ok || res.status < 500) {
        return NextResponse.json(jsonBody, { status: res.status });
      }
    } catch {
      // Try next upstream
    }
  }

  return NextResponse.json(
    { detail: "Local Biometric Kiosk (:8000) is offline. Start the laptop edge server or agent bridge." },
    { status: 503 }
  );
}
