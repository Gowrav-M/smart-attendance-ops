import { createHmac } from "crypto";
import fs from "fs";
import path from "path";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import bridgeConfig from "./hermes/bridge_connection.json";

const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL || "";
const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "";

export function extractCallerJwt(request: Request): string | null {
  const authHeader = request.headers.get("authorization") || request.headers.get("Authorization") || "";
  if (authHeader.startsWith("Bearer ")) {
    const token = authHeader.slice(7).trim();
    if (token) return token;
  }

  const cookieHeader = request.headers.get("cookie") || "";
  if (cookieHeader) {
    for (const part of cookieHeader.split(";")) {
      const idx = part.indexOf("=");
      if (idx === -1) continue;
      const key = part.slice(0, idx).trim();
      if (key === "sb-access-token") {
        const rawVal = part.slice(idx + 1).trim();
        try {
          const decoded = decodeURIComponent(rawVal);
          if (decoded) return decoded;
        } catch {
          if (rawVal) return rawVal;
        }
      }
    }
  }

  return null;
}

export function createSupabaseServerClient(request?: Request): {
  supabase: SupabaseClient;
  accessToken: string | null;
} {
  const accessToken = request ? extractCallerJwt(request) : null;
  const supabase = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
    auth: { persistSession: false, autoRefreshToken: false },
    ...(accessToken
      ? {
          global: {
            headers: {
              Authorization: `Bearer ${accessToken}`,
            },
          },
        }
      : {}),
  });
  return { supabase, accessToken };
}

export async function getAuthenticatedCaller(request: Request): Promise<{
  userId: string;
  email: string;
  role: string;
  accessToken: string;
  supabase: SupabaseClient;
} | null> {
  const { supabase, accessToken } = createSupabaseServerClient(request);
  if (!accessToken) return null;

  const { data: userData, error: userErr } = await supabase.auth.getUser(accessToken);
  if (userErr || !userData?.user) return null;

  const { data: profile } = await supabase
    .from("users")
    .select("role, is_active")
    .eq("user_id", userData.user.id)
    .maybeSingle();

  if (profile && profile.is_active === false) return null;

  return {
    userId: userData.user.id,
    email: userData.user.email || "",
    role: String(profile?.role || userData.user.user_metadata?.role || "FACULTY").toUpperCase(),
    accessToken,
    supabase,
  };
}

let cachedPairingToken: string | null = null;

export function getServerBridgePairingToken(): string {
  const fromEnv = (process.env.HERMES_PAIRING_TOKEN || "").trim();
  if (fromEnv) return fromEnv;

  if (cachedPairingToken) return cachedPairingToken;

  const candidatePaths = [
    "D:\\SmartAttendanceAgent\\config\\bridge_auth.json",
    path.resolve(process.cwd(), "..", "data", "bridge_connection.json"),
    path.resolve(process.cwd(), "data", "bridge_connection.json"),
  ];
  for (const candidate of candidatePaths) {
    try {
      if (fs.existsSync(candidate)) {
        const parsed = JSON.parse(fs.readFileSync(candidate, "utf-8")) as { pairing_token?: string };
        if (parsed.pairing_token) {
          cachedPairingToken = parsed.pairing_token.trim();
          return cachedPairingToken;
        }
      }
    } catch {
      // Ignore unreadable local config paths on serverless hosts
    }
  }
  return "";
}

export function resolveBridgeBaseUrls(): {
  localHttp: string;
  tunnelHttps: string;
  localWs: string;
  tunnelWs: string;
  localCameraWs: string;
  tunnelCameraWs: string;
} {
  const cfg = bridgeConfig as {
    local_http?: string | null;
    tunnel_https?: string | null;
    bridge_url?: string | null;
    local_ws?: string | null;
    tunnel_wss?: string | null;
    local_camera_ws?: string | null;
    tunnel_camera_ws?: string | null;
  };
  const localHttp = (process.env.HERMES_LOCAL_BRIDGE_URL || cfg.local_http || "http://127.0.0.1:8765").trim().replace(/\/+$/, "");
  const tunnelHttps = (process.env.HERMES_TUNNEL_URL || cfg.tunnel_https || cfg.bridge_url || "").trim().replace(/\/+$/, "");
  const localWs = cfg.local_ws || `${localHttp.replace(/^http/, "ws")}/api/bridge/ws`;
  const tunnelWs = cfg.tunnel_wss || (tunnelHttps ? `${tunnelHttps.replace(/^http/, "ws")}/api/bridge/ws` : "");
  const localCameraWs = cfg.local_camera_ws || `${localHttp.replace(/^http/, "ws")}/api/bridge/camera/ws`;
  const tunnelCameraWs =
    cfg.tunnel_camera_ws || (tunnelHttps ? `${tunnelHttps.replace(/^http/, "ws")}/api/bridge/camera/ws` : "");

  return { localHttp, tunnelHttps, localWs, tunnelWs, localCameraWs, tunnelCameraWs };
}

export function buildBridgeAuthHeaders(extraHeaders?: Record<string, string>): Record<string, string> {
  const token = getServerBridgePairingToken();
  return {
    ...(token ? { "X-Bridge-Token": token, Authorization: `Bearer ${token}` } : {}),
    "ngrok-skip-browser-warning": "true",
    ...extraHeaders,
  };
}

export function mintBridgeWsTicket(role: string, ttlSeconds = 300): string | null {
  const pairingToken = getServerBridgePairingToken();
  if (!pairingToken) return null;
  const exp = Math.floor(Date.now() / 1000) + ttlSeconds;
  const cleanRole = role.toUpperCase().replace(/[^A-Z0-9_]/g, "") || "FACULTY";
  const sig = createHmac("sha256", pairingToken)
    .update(`ws_ticket:${exp}:${cleanRole}`)
    .digest("hex")
    .toLowerCase();
  return `v1.${exp}.${cleanRole}.${sig}`;
}
