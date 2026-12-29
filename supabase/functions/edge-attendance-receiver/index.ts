import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "jsr:@supabase/supabase-js@2";

const MAX_BODY_BYTES = 65536; // 64 KB hard limit

// Canonical lowercase UUIDv4 format required
const SESSION_UUID_CANONICAL_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const DEVICE_UUID_REGEX = /^[a-zA-Z0-9_-]{1,64}$/;
const SIGNATURE_REGEX = /^[0-9a-fA-F]{64}$/;
const NONCE_REGEX = /^[a-zA-Z0-9_-]{1,64}$/;
const EVENT_ID_REGEX = /^[a-zA-Z0-9_-]{1,64}$/;
const USN_REGEX = /^[a-zA-Z0-9]{3,20}$/;
const TIMESTAMP_REGEX = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$/;

// Phase 5.2.2.4 Decision 3: Gateway is ONLY authorized to submit PRESENT
const ALLOWED_GATEWAY_STATUSES = new Set(["PRESENT"]);

// Phase 5.2.2.4 Section 2: Gateway channels aligned with PostgreSQL verification_channel enum
const ALLOWED_GATEWAY_CHANNELS = new Set([
  "FACE_MATCH_WITH_LIVENESS",
  "BARCODE_FAILOVER",
  "EDGE_KIOSK_AUTOMATED",
]);

interface ReadBodyResult {
  text?: string;
  error?: string;
  status?: number;
}

function hasUnpairedSurrogates(str: string): boolean {
  for (let i = 0; i < str.length; i++) {
    const code = str.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff) {
      // High surrogate: must be followed by a low surrogate (0xdc00..0xdfff)
      if (i + 1 < str.length) {
        const next = str.charCodeAt(i + 1);
        if (next >= 0xdc00 && next <= 0xdfff) {
          i++; // Valid surrogate pair
          continue;
        }
      }
      return true; // Unpaired high surrogate
    }
    if (code >= 0xdc00 && code <= 0xdfff) {
      // Unpaired low surrogate
      return true;
    }
  }
  return false;
}

async function readBoundedBody(req: Request, maxBytes = MAX_BODY_BYTES): Promise<ReadBodyResult> {
  if (!req.body) {
    return { error: "EMPTY_REQUEST_BODY", status: 400 };
  }

  const reader = req.body.getReader();
  const chunks: Uint8Array[] = [];
  let totalBytes = 0;

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (value) {
        totalBytes += value.byteLength;
        if (totalBytes > maxBytes) {
          await reader.cancel("Payload exceeds maximum size");
          return { error: "PAYLOAD_TOO_LARGE", status: 413 };
        }
        chunks.push(value);
      }
    }
  } catch (err: unknown) {
    console.error("[edge-attendance-receiver] Stream read error:", err instanceof Error ? err.message : String(err));
    return { error: "STREAM_READ_ERROR", status: 400 };
  }

  if (totalBytes === 0) {
    return { error: "EMPTY_REQUEST_BODY", status: 400 };
  }

  const combined = new Uint8Array(totalBytes);
  let offset = 0;
  for (const chunk of chunks) {
    combined.set(chunk, offset);
    offset += chunk.byteLength;
  }

  try {
    const text = new TextDecoder("utf-8", { fatal: true }).decode(combined);
    return { text };
  } catch {
    return { error: "MALFORMED_UTF8_ENCODING", status: 400 };
  }
}

function jsonResponse(data: Record<string, unknown>, status: number): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json",
      // Strictly NO wildcard CORS. Dedicated edge ingestion endpoint.
    },
  });
}

Deno.serve(async (req: Request) => {
  // 1. Strictly reject any method other than POST with HTTP 405
  if (req.method !== "POST") {
    return jsonResponse({ success: false, error: "METHOD_NOT_ALLOWED" }, 405);
  }

  // 2. Strict Content-Type check (HTTP 415 on non-application/json)
  const contentType = req.headers.get("content-type") || "";
  if (!contentType.toLowerCase().includes("application/json")) {
    return jsonResponse({ success: false, error: "UNSUPPORTED_MEDIA_TYPE", details: "Content-Type must be application/json" }, 415);
  }

  // 3. Read request body via bounded stream reader (< 64 KB hard cap)
  const bodyResult = await readBoundedBody(req, MAX_BODY_BYTES);
  if (bodyResult.error) {
    return jsonResponse({ success: false, error: bodyResult.error }, bodyResult.status ?? 400);
  }

  let body: Record<string, unknown>;
  try {
    body = JSON.parse(bodyResult.text!);
    if (typeof body !== "object" || body === null || Array.isArray(body)) {
      return jsonResponse({ success: false, error: "MALFORMED_JSON_STRUCTURE" }, 400);
    }
  } catch {
    return jsonResponse({ success: false, error: "MALFORMED_JSON_BODY" }, 400);
  }

  // 4. Strict input field extraction & validation
  const {
    device_uuid,
    timestamp,
    nonce,
    signature,
    client_event_id,
    session_id,
    student_usn,
    status,
    verification_method = "EDGE_KIOSK_AUTOMATED",
  } = body;

  if (typeof device_uuid !== "string" || !DEVICE_UUID_REGEX.test(device_uuid)) {
    return jsonResponse({ success: false, error: "INVALID_DEVICE_UUID" }, 400);
  }

  // Phase 5.2.2.4A Decision 3: Enforce canonical lowercase session UUID regex
  if (typeof session_id !== "string" || !SESSION_UUID_CANONICAL_REGEX.test(session_id)) {
    return jsonResponse({
      success: false,
      error: "INVALID_SESSION_UUID_CANONICAL_LOWERCASE",
      details: "Session UUID must be a canonical lowercase 36-character UUIDv4 format.",
    }, 400);
  }

  if (typeof nonce !== "string" || !NONCE_REGEX.test(nonce)) {
    return jsonResponse({ success: false, error: "INVALID_NONCE_FORMAT" }, 400);
  }

  if (typeof signature !== "string" || !SIGNATURE_REGEX.test(signature)) {
    return jsonResponse({ success: false, error: "INVALID_SIGNATURE_FORMAT" }, 400);
  }

  if (typeof client_event_id !== "string" || !EVENT_ID_REGEX.test(client_event_id)) {
    return jsonResponse({ success: false, error: "INVALID_CLIENT_EVENT_ID" }, 400);
  }

  if (typeof student_usn !== "string" || !USN_REGEX.test(student_usn)) {
    return jsonResponse({ success: false, error: "INVALID_STUDENT_USN" }, 400);
  }

  // Status check: Gateway is ONLY authorized to submit PRESENT
  if (typeof status !== "string" || !ALLOWED_GATEWAY_STATUSES.has(status)) {
    return jsonResponse({
      success: false,
      error: "UNAUTHORIZED_STATUS_SUBMISSION",
      details: "Classroom gateway is only authorized to submit PRESENT. Statuses LATE, ABSENT, EXCUSED, and CONFLICT_REVIEW are rejected.",
    }, 400);
  }

  // Channel check: FACE_MATCH_WITH_LIVENESS, BARCODE_FAILOVER, EDGE_KIOSK_AUTOMATED only
  if (typeof verification_method !== "string" || !ALLOWED_GATEWAY_CHANNELS.has(verification_method)) {
    return jsonResponse({
      success: false,
      error: "UNAUTHORIZED_VERIFICATION_CHANNEL",
      details: `Verification channel '${verification_method}' is not authorized for gateway kiosk ingestion.`,
    }, 400);
  }

  // Timestamp validation: Exact 6-digit microsecond UTC ISO-8601 string required
  if (typeof timestamp !== "string" || !TIMESTAMP_REGEX.test(timestamp)) {
    return jsonResponse({
      success: false,
      error: "INVALID_TIMESTAMP_FORMAT",
      details: "Timestamp must be UTC ISO-8601 with 6-digit microsecond precision (YYYY-MM-DDTHH:MM:SS.ffffffZ)",
    }, 400);
  }

  // Phase 5.2.2.4A Decision 3: Ambiguous representations (payload, raw_payload) strictly forbidden
  if ("payload" in body || "raw_payload" in body) {
    return jsonResponse({
      success: false,
      error: "AMBIGUOUS_PAYLOAD_REPRESENTATION",
      details: "Deprecated fields 'payload' and 'raw_payload' are prohibited. Send strictly 'payload_raw' as a serialized JSON string.",
    }, 400);
  }

  // Phase 5.2.2.4A Decision 3: payload_raw is required and must be a string
  if (!("payload_raw" in body) || typeof body.payload_raw !== "string") {
    return jsonResponse({
      success: false,
      error: "PAYLOAD_RAW_REQUIRED",
      details: "Field 'payload_raw' is required and must be a valid JSON-encoded string.",
    }, 400);
  }

  // Check for unpaired surrogates in payload_raw
  if (hasUnpairedSurrogates(body.payload_raw)) {
    return jsonResponse({
      success: false,
      error: "INVALID_PAYLOAD_JSON",
      details: "Field 'payload_raw' contains unpaired Unicode surrogates.",
    }, 400);
  }

  // Validate payload_raw is valid JSON and parses to a JSON object
  let parsedPayload: unknown;
  try {
    parsedPayload = JSON.parse(body.payload_raw);
  } catch {
    return jsonResponse({
      success: false,
      error: "INVALID_PAYLOAD_JSON",
      details: "Field 'payload_raw' is not valid JSON.",
    }, 400);
  }

  if (typeof parsedPayload !== "object" || parsedPayload === null || Array.isArray(parsedPayload)) {
    return jsonResponse({
      success: false,
      error: "INVALID_PAYLOAD_STRUCTURE",
      details: "Field 'payload_raw' must deserialize to a JSON object, not null, scalar, or array.",
    }, 400);
  }

  // Exact raw payload string passed through to preserve byte-for-byte HMAC verification
  const exactPayloadRaw = body.payload_raw;

  // 5. Server-Side Supabase Client (Service Role)
  const supabaseUrl = Deno.env.get("SUPABASE_URL") ?? "";
  const supabaseServiceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "";

  if (!supabaseUrl || !supabaseServiceKey) {
    console.error("[edge-attendance-receiver] Missing service-role configuration in environment.");
    return jsonResponse({ success: false, error: "CONFIGURATION_ERROR" }, 500);
  }

  const supabase = createClient(supabaseUrl, supabaseServiceKey, {
    auth: { persistSession: false },
  });

  // 6. Invoke restricted PostgreSQL ingestion operation
  try {
    const { data, error } = await supabase.rpc("ingest_edge_attendance_record", {
      p_device_uuid: device_uuid,
      p_timestamp_raw: timestamp,
      p_nonce: nonce,
      p_signature: signature,
      p_client_event_id: client_event_id,
      p_session_id: session_id,
      p_student_usn: student_usn,
      p_status: status,
      p_verification_method: verification_method,
      p_payload_raw: exactPayloadRaw,
    });

    if (error) {
      console.error("[edge-attendance-receiver] Database execution error:", error.message);
      // Sanitize: do not leak internal Postgres error details to external callers
      return jsonResponse({ success: false, error: "INTERNAL_INGESTION_ERROR" }, 500);
    }

    // 7. Map domain responses to clean HTTP status codes
    if (!data.success) {
      if (data.error === "INVALID_HMAC_SIGNATURE") {
        return jsonResponse(data, 401);
      }
      if (data.error === "REPLAY_ATTACK_NONCE_ALREADY_CONSUMED") {
        return jsonResponse(data, 409);
      }
      if (data.conflict === true) {
        // Quarantined conflict is acknowledged to edge with 200 so outbox stops retrying
        return jsonResponse(data, 200);
      }
      return jsonResponse(data, 422);
    }

    return jsonResponse(data, 200);
  } catch (err: unknown) {
    console.error("[edge-attendance-receiver] Unhandled exception:", err instanceof Error ? err.message : String(err));
    return jsonResponse({ success: false, error: "INTERNAL_SERVER_ERROR" }, 500);
  }
});
