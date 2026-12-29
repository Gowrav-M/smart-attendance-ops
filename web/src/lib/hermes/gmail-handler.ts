import { NextResponse } from "next/server";

export async function handleHermesGmailSend(request: Request) {
  let body: { draft_id?: string; approver_user_id?: string; approver_name?: string; role?: string } = {};
  try {
    body = await request.json();
  } catch {
    body = {};
  }

  const draftId = body.draft_id || `DRAFT-${Date.now().toString(16).toUpperCase()}`;
  const approverUid = body.approver_user_id || "";
  const approverDisplay = body.approver_name || "Authorized Coordinator";

  // Forward to local FastAPI backend when available
  try {
    const backendRes = await fetch("http://127.0.0.1:8000/api/v1/hermes/gmail/send", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        draft_id: draftId,
        approver_user_id: approverUid,
        approver_name: approverDisplay,
        role: body.role || "FACULTY",
        dry_run: false,
      }),
      signal: AbortSignal.timeout(4000),
    });
    if (backendRes.ok) {
      const data = await backendRes.json();
      return NextResponse.json(data);
    }
    const errData = await backendRes.json().catch(() => ({}));
    return NextResponse.json(errData, { status: backendRes.status });
  } catch {
    // Honest Offline Edge state: never fabricate a sent Gmail confirmation in cloud mode.
    return NextResponse.json(
      {
        status: "OFFLINE_EDGE",
        error:
          "Gmail dispatch requires the local Agent Edge Gateway (:8000) with OAuth credentials. No email was sent from the cloud fallback.",
      },
      { status: 503 }
    );
  }
}
