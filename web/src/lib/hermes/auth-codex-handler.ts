import { NextResponse } from "next/server";

const CODEX_OAUTH_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann";
const CODEX_USERCODE_URL = "https://auth.openai.com/api/accounts/deviceauth/usercode";
const CODEX_VERIFICATION_URL = "https://auth.openai.com/codex/device";

export async function handleHermesAuthCodexGet(action: string) {
  if (action === "status") {
    try {
      const res = await fetch("http://127.0.0.1:8000/api/v1/hermes/auth/codex/status", {
        signal: AbortSignal.timeout(1200),
      });
      if (res.ok) return NextResponse.json(await res.json());
    } catch {
      // Local Edge Gateway offline
    }

    return NextResponse.json({
      id: "openai_codex",
      name: "OpenAI Codex (ChatGPT Subscription)",
      status: "OFFLINE_EDGE",
      is_connected: false,
      is_expired: false,
      email: "Connect Local Edge Gateway (:8000) to inspect Codex subscription",
      plan_type: "ChatGPT Plus / Team (Codex)",
      models: ["gpt-5.4", "gpt-5.4-mini", "gpt-5.3-codex-spark", "gpt-5.5", "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna", "gpt-6-sol", "gpt-6-luna", "gpt-6.1-sol"],
    });
  }

  return NextResponse.json({ error: "Unknown action" }, { status: 404 });
}

export async function handleHermesAuthCodexPost(action: string, request: Request) {
  if (action === "start") {
    try {
      const res = await fetch("http://127.0.0.1:8000/api/v1/hermes/auth/codex/start", {
        method: "POST",
        signal: AbortSignal.timeout(2000),
      });
      if (res.ok) return NextResponse.json(await res.json());
    } catch {
      // Fallback
    }

    try {
      const resp = await fetch(CODEX_USERCODE_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ client_id: CODEX_OAUTH_CLIENT_ID }),
        signal: AbortSignal.timeout(10000),
      });

      if (!resp.ok) {
        const errText = await resp.text();
        return NextResponse.json({ error: `OpenAI device code request failed (${resp.status}): ${errText}` }, { status: resp.status });
      }

      const data = await resp.json();
      return NextResponse.json({
        status: "AWAITING_USER_AUTHORIZATION",
        device_auth_id: data.device_auth_id,
        user_code: data.user_code,
        verification_url: CODEX_VERIFICATION_URL,
        interval: data.interval || 5,
        instructions: `1. Open ${CODEX_VERIFICATION_URL} in your browser.\n2. Enter code: ${data.user_code}\n3. Sign in to your ChatGPT account and approve access.`,
      });
    } catch (err: unknown) {
      return NextResponse.json({ error: `Network error connecting to OpenAI: ${err instanceof Error ? err.message : "Unknown error"}` }, { status: 500 });
    }
  }

  if (action === "poll") {
    let body: { device_auth_id?: string; user_code?: string } = {};
    try {
      body = await request.json();
    } catch {
      body = {};
    }

    try {
      const res = await fetch("http://127.0.0.1:8000/api/v1/hermes/auth/codex/poll", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(3000),
      });
      if (res.ok) return NextResponse.json(await res.json());
    } catch {
      // Fallback
    }

    if (!body.device_auth_id || !body.user_code) {
      return NextResponse.json({ error: "device_auth_id and user_code are required" }, { status: 400 });
    }

    try {
      const resp = await fetch("https://auth.openai.com/api/accounts/deviceauth/token", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ device_auth_id: body.device_auth_id, user_code: body.user_code }),
        signal: AbortSignal.timeout(10000),
      });

      if (resp.status === 403 || resp.status === 404) {
        return NextResponse.json({
          status: "PENDING",
          message: "Waiting for user to complete sign-in at https://auth.openai.com/codex/device",
        });
      }

      if (resp.ok) {
        const codeResp = await resp.json();
        const authorizationCode = codeResp.authorization_code;
        const codeVerifier = codeResp.code_verifier;

        if (!authorizationCode || !codeVerifier) {
          return NextResponse.json({ status: "ERROR", error: "Missing authorization_code from OpenAI" });
        }

        const tokenResp = await fetch("https://auth.openai.com/oauth/token", {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: new URLSearchParams({
            grant_type: "authorization_code",
            code: authorizationCode,
            redirect_uri: "https://auth.openai.com/deviceauth/callback",
            client_id: "app_EMoamEEZ73f0CkXaXp7hrann",
            code_verifier: codeVerifier,
          }),
        });

        if (!tokenResp.ok) {
          return NextResponse.json({ status: "ERROR", error: `Token exchange failed: ${await tokenResp.text()}` });
        }

        const tokens = await tokenResp.json();
        return NextResponse.json({
          status: "CONNECTED",
          plan_type: "ChatGPT Plus / Team (Codex)",
          message: "Successfully authorized OpenAI Codex provider in AI Agent!",
          tokens_received: Boolean(tokens.access_token),
        });
      }

      return NextResponse.json({ status: "ERROR", error: await resp.text() });
    } catch (err: unknown) {
      return NextResponse.json({ error: `Polling error: ${err instanceof Error ? err.message : "Unknown error"}` }, { status: 500 });
    }
  }

  return NextResponse.json({ error: "Unknown action" }, { status: 404 });
}
