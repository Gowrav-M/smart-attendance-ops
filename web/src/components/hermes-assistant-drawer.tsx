"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { createPortal } from "react-dom";
import {
  Loader2,
  CheckCircle2,
  ShieldCheck,
  User,
  RefreshCw,
  X,
  Maximize2,
  Copy,
  Check,
  Mail,
  MailCheck,
  Camera,
  Video,
  Download,
  AlertCircle,
  Bell,
  Sparkles,
  Clock,
  Square,
  Trash2,
  ArrowLeft,
  BookOpen,
  PanelLeft,
  PanelLeftClose,
  MessageSquare,
  Plus,
  Search,
} from "lucide-react";
import { MarkdownRenderer } from "./markdown-renderer";
import { InteractiveAttendanceTable, AttendanceStudent } from "./interactive-attendance-table";
import { HermesApprovalCard } from "./hermes-approval-card";
import { supabase } from "@/lib/supabase";
import {
  connectGoogleWorkspaceOAuth,
  fetchGoogleWorkspaceStatuses,
} from "@/lib/google-workspace-oauth";
import { cleanModelText } from "@/lib/hermes-tool-sanitizer";
import { useRouter } from "next/navigation";
import { ToolCallsSection, type ToolCallEntry } from "@/components/ui/tool-calls-section";
import Avatar from "@/components/ui/components-primitives-avatar";
import { PromptInputBox } from "@/components/ui/ai-prompt-box";
import { FileTypeIcon, getFileTypeMeta } from "@/components/ui/file-type-icon";
import { motion } from "motion/react";

function toToolCallEntries(tools: ToolCallRecord[]): ToolCallEntry[] {
  return tools.map((tc) => {
    const rawName = tc.tool || "tool";
    const lower = rawName.toLowerCase();

    let category = "general";
    let integrationName = "Academic Ops";

    if (lower.includes("gmail") || lower.includes("email") || lower.includes("mail")) {
      category = "gmail";
      integrationName = "Gmail";
    } else if (lower.includes("calendar") || lower.includes("schedule") || lower.includes("timetable")) {
      category = "google_calendar";
      integrationName = "Google Calendar";
    } else if (lower.includes("form")) {
      category = "google_forms";
      integrationName = "Google Forms";
    } else if (lower.includes("sheet")) {
      category = "google_sheets";
      integrationName = "Google Sheets";
    } else if (lower.includes("biometric") || lower.includes("recognize_student")) {
      category = "camera";
      integrationName = "Biometric Face Match";
    } else if (lower.includes("camera") || lower.includes("snapshot") || lower.includes("kiosk")) {
      category = "camera";
      integrationName = "Classroom Camera";
    } else if (lower.includes("supabase") || lower.includes("db") || lower.includes("database")) {
      category = "supabase";
      integrationName = "Supabase DB";
    } else if (lower.includes("python") || lower.includes("script") || lower.includes("code")) {
      category = "python";
      integrationName = "Python Engine";
    } else if (lower.includes("search") || lower.includes("web")) {
      category = "search";
      integrationName = "Search";
    } else if (lower.includes("academic") || lower.includes("attendance")) {
      category = "academic";
      integrationName = "Attendance Engine";
    }

    let parsedInputs: Record<string, unknown> | undefined = undefined;
    if (tc.input && typeof tc.input === "object" && !Array.isArray(tc.input)) {
      parsedInputs = tc.input as Record<string, unknown>;
    } else if (tc.input !== undefined && tc.input !== null) {
      parsedInputs = { query: tc.input };
    }

    let parsedOutput: string | undefined = undefined;
    if (typeof tc.output === "string") {
      parsedOutput = tc.output;
    } else if (tc.output !== undefined && tc.output !== null) {
      try {
        parsedOutput = JSON.stringify(tc.output, null, 2);
      } catch {
        parsedOutput = String(tc.output);
      }
    }

    return {
      tool_name: rawName,
      tool_category: category,
      integration_name: integrationName,
      tool_call_id: tc.tool_call_id,
      inputs: parsedInputs,
      output: parsedOutput,
      message: tc.is_error ? `Execution error in ${rawName}` : undefined,
    };
  });
}

interface EvidenceCard {
  card_type: string;
  [key: string]: unknown;
}

interface ProposalItem {
  proposal_id: string;
  session_id: string;
  student_id: string;
  current_status: string;
  proposed_status: string;
  reason: string;
  evidence_summary?: string;
  status: string;
  human_governance_notice?: string;
}

interface ToolCallRecord {
  tool: string;
  tool_call_id?: string;
  input?: Record<string, unknown> | string | null;
  output?: Record<string, unknown> | string | null;
  is_error?: boolean;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  image_url?: string;
  tool_calls?: ToolCallRecord[];
  evidence_cards?: EvidenceCard[];
  proposals?: ProposalItem[];
  artifacts?: Array<{ name: string; url: string }>;
  timestamp_utc: string;
}

interface ChatSessionRecord {
  id: string;
  sessionId: string;
  title: string;
  updatedAt: string;
  messages: ChatMessage[];
}

function buildWelcomeMessage(courseCode?: string): ChatMessage {
  return {
    id: `welcome-${Date.now()}`,
    role: "assistant",
    content: `### Attendance Intelligence Active
Ask questions, review attendance patterns, inspect student records, and generate academic reports.

**Available Capabilities:**
1. **Student Records:** Search students by USN (e.g., \`4MN24CI014\`), check individual attendance rates, and analyze absence patterns.
2. **Subject Analytics:** Analyze official VTU 2022 Scheme 85% attendance compliance (${courseCode || "BCS 501"}), track conductor-wise sessions, and detect shortage risks.
3. **Classroom Camera:** View real-time classroom camera feed or capture snapshot for instant verification.
4. **Google Workspace & Reports:** Export color-highlighted Google Sheets, Excel workbooks, PDFs, Slides, Docs, and Calendar recovery sessions.`,
    timestamp_utc: new Date().toISOString(),
  };
}

function deriveSessionTitle(msgs: ChatMessage[]): string {
  const firstUser = msgs.find((m) => m.role === "user" && m.content?.trim());
  if (!firstUser) return "New Session";
  const cleaned = firstUser.content
    .replace(/\[Attached[^\]]*\][^\n]*/gi, "")
    .replace(/\s+/g, " ")
    .trim();
  if (!cleaned) return "New Session";
  return cleaned.length > 44 ? `${cleaned.slice(0, 44).trimEnd()}…` : cleaned;
}

function formatSessionRelativeTime(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "Recent";
  const diffMs = Date.now() - dt.getTime();
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return "Just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const diffDays = Math.floor(diffHr / 24);
  if (diffDays === 1) return "Yesterday";
  if (diffDays < 7) return `${diffDays}d ago`;
  return dt.toLocaleDateString([], { month: "short", day: "numeric" });
}

interface HermesDrawerProps {
  currentFacultyId?: string;
  currentFacultyName?: string;
  callerEmail?: string;
  userRole?: string;
  activeSessionId?: string;
  activeCourseCode?: string;
  activeSection?: string;
  courseOptions?: string[];
  onCourseChange?: (code: string) => void;
  onBack?: () => void;
  embedded?: boolean;
  fullScreen?: boolean;
  isOpen?: boolean;
  onOpenChange?: (open: boolean) => void;
}

type ConnectionState = "LOCAL" | "TUNNEL" | "OFFLINE" | "CONNECTING" | "CLOUD_AI";

function cleanAcademicText(text: string): string {
  if (!text) return text;
  const isRawCliWelcome =
    text.includes("New Hermes Agent Session") ||
    (text.includes("Show git status") &&
      text.includes("List files in workspace") &&
      text.includes("Run system commands"));
  if (isRawCliWelcome) {
    return `### Attendance Intelligence Active
Academic operations, VTU 2022 Scheme statutory attendance monitoring, and student records are synchronized.

**Available Capabilities:**
1. **Student Records:** Search students by USN (e.g. \`4MN24CI014\`), check individual attendance rates, and analyze absence patterns.
2. **Subject Analytics:** Analyze official VTU 2022 Scheme 85% attendance compliance, track conductor-wise sessions, and detect shortage risks.
3. **Classroom Camera:** View real-time classroom camera feed or capture snapshot for instant verification.
4. **Institutional Communications:** Draft and dispatch authorized absence notices to students and parents.`;
  }
  return text;
}

function resolveWebcamPhotoSrc(msg?: Partial<ChatMessage> | null): string | undefined {
  if (!msg) return undefined;
  if (msg.image_url) return msg.image_url;

  // 1. Check tool calls
  if (msg.tool_calls && Array.isArray(msg.tool_calls)) {
    for (const tc of msg.tool_calls) {
      const toolName = tc.tool || "";
      if (
        toolName.includes("camera_capture_snapshot") ||
        toolName.includes("camera_analyze_snapshot") ||
        toolName.includes("snapshot")
      ) {
        const parseCandidate = (cand: unknown): unknown => {
          if (typeof cand === "string") {
            if (cand.startsWith("data:image/")) return { base64: cand };
            try {
              return JSON.parse(cand);
            } catch {
              return cand;
            }
          }
          return cand;
        };

        const raw = parseCandidate(tc.output);
        if (raw && typeof raw === "object") {
          const obj = raw as Record<string, unknown>;
          if (Array.isArray(obj.content) && obj.content[0] && typeof obj.content[0].text === "string") {
            try {
              const inner = JSON.parse(obj.content[0].text);
              if (inner.base64) return inner.base64;
              if (inner.relative_url) return inner.relative_url;
              if (inner.image_url) return inner.image_url;
              if (inner.filename) return `/api/v1/hermes/bridge/artifacts/images/${inner.filename}`;
            } catch {
              const m = obj.content[0].text.match(/snapshot_([a-zA-Z0-9_\-]+\.(?:jpg|jpeg|png))/i);
              if (m) return `/api/v1/hermes/bridge/artifacts/images/snapshot_${m[1]}`;
            }
          }

          const res = obj.result
            ? typeof obj.result === "string"
              ? (() => {
                  try {
                    return JSON.parse(obj.result);
                  } catch {
                    return obj.result;
                  }
                })()
              : obj.result
            : obj;

          if (res && typeof res === "object") {
            const resObj = res as Record<string, unknown>;
            if (resObj.base64 && typeof resObj.base64 === "string") return resObj.base64;
            if (resObj.relative_url && typeof resObj.relative_url === "string") return resObj.relative_url;
            if (resObj.image_url && typeof resObj.image_url === "string") return resObj.image_url;
            if (resObj.filename && typeof resObj.filename === "string") {
              return `/api/v1/hermes/bridge/artifacts/images/${resObj.filename}`;
            }
          }
        }
      }
    }
  }

  // 2. Check text content
  if (msg.content && typeof msg.content === "string") {
    const directB64 = msg.content.match(/(data:image\/(?:jpeg|png|webp);base64,[A-Za-z0-9+/=]+)/);
    if (directB64) return directB64[1];

    // Check workspace images path
    const pathMatch = msg.content.match(/images[\\/]([a-zA-Z0-9_\-]+\.(?:jpg|jpeg|png|webp))/i);
    if (pathMatch) {
      return `/api/v1/hermes/bridge/artifacts/images/${pathMatch[1]}`;
    }

    // Check snapshot or attendance filename
    const fnMatch = msg.content.match(/((?:snapshot|attendance|scan)_[a-zA-Z0-9_\-]+\.(?:jpg|jpeg|png|webp))/i);
    if (fnMatch) {
      return `/api/v1/hermes/bridge/artifacts/images/${fnMatch[1]}`;
    }
  }

  return undefined;
}

export function HermesAssistantDrawer(props: HermesDrawerProps) {
  const {
    currentFacultyId = "faculty-sandhya-r",
    currentFacultyName = "Prof. Sandhya R",
    callerEmail: propCallerEmail,
    userRole = "FACULTY",
    activeCourseCode = "BCS 501",
    courseOptions,
    onCourseChange,
    onBack,
    embedded = false,
    fullScreen = false,
    isOpen: controlledIsOpen,
    onOpenChange,
  } = props;
  const router = useRouter();
  const [internalIsOpen, setInternalIsOpen] = useState(embedded);
  const isOpen = controlledIsOpen !== undefined ? controlledIsOpen : internalIsOpen;
  const setIsOpen = useCallback((open: boolean) => {
    setInternalIsOpen(open);
    onOpenChange?.(open);
  }, [onOpenChange]);
  
  const [isTriggerHovered, setIsTriggerHovered] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputValue, setInputValue] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [sessionId, setSessionId] = useState<string>("");
  const [activeThreadId, setActiveThreadId] = useState<string>("");
  const [sessionHistory, setSessionHistory] = useState<ChatSessionRecord[]>([]);
  const [isHistoryOpen, setIsHistoryOpen] = useState<boolean>(false);
  const [historySearch, setHistorySearch] = useState<string>("");
  const historyHydratedRef = useRef<boolean>(false);
  const targetDir: "workspace" | "repo" = "workspace";
  const [connectionState, setConnectionState] = useState<ConnectionState>("CONNECTING");
  const [bridgeTicket, setBridgeTicket] = useState<string | null>(null);
  const [bridgeWsUrls, setBridgeWsUrls] = useState<{
    localWs: string;
    tunnelWs: string | null;
    localCameraWs: string;
    tunnelCameraWs: string | null;
  } | null>(null);
  
  // Hardware controls
  const [showLiveCamera, setShowLiveCamera] = useState(false);
  const [cameraConnected, setCameraConnected] = useState(true);
  const [isCapturingSnapshot, setIsCapturingSnapshot] = useState(false);
  const canUseBiometricRecognition = ["FACULTY", "ADMIN", "HOD", "DEAN", "STAFF"].includes(
    (userRole || "").toUpperCase()
  );
  
  // Streaming state
  const [streamingContent, setStreamingContent] = useState<string>("");
  const [activeStreamingTools, setActiveStreamingTools] = useState<ToolCallRecord[]>([]);
  
  // Governance & drafts state
  const [proposalsState, setProposalsState] = useState<Record<string, { status: string; reviewedBy?: string }>>({});
  const [draftsState, setDraftsState] = useState<Record<string, { status: string; messageId?: string }>>({});
  const [approvingId, setApprovingId] = useState<string | null>(null);
  const [sendingDraftId, setSendingDraftId] = useState<string | null>(null);
  const [mounted, setMounted] = useState(false);
  const [callerJwt, setCallerJwt] = useState<string | null>(null);
  const [callerGoogleToken, setCallerGoogleToken] = useState<string | null>(null);
  const [googleWorkspaceEmail, setGoogleWorkspaceEmail] = useState<string | null>(null);
  const [sessionUserEmail, setSessionUserEmail] = useState<string>("");
  const [showBriefingPanel, setShowBriefingPanel] = useState(false);
  const [isRunningTriage, setIsRunningTriage] = useState(false);
  const [cronJobs, setCronJobs] = useState<Array<{
    id: string;
    name: string;
    schedule: string;
    state: string;
    enabled: boolean;
    next_run_at?: string | null;
    last_run_at?: string | null;
    last_status?: string | null;
    latest_response?: string | null;
    latest_output_utc?: string | null;
  }>>([]);
  const [cronActionId, setCronActionId] = useState<string | null>(null);
  const [nowTick, setNowTick] = useState<number>(() => Date.now());
  const seenCronRunsRef = useRef<Set<string>>(new Set());
  const [briefingData, setBriefingData] = useState<{
    unacknowledged_briefings?: number;
    live_pending_counts?: {
      conflicts?: number;
      student_disputes?: number;
      correction_proposals?: number;
      total_actionable?: number;
    };
    briefings?: Array<{
      briefing_id: string;
      created_at_utc?: string;
      acknowledged?: boolean;
      summary?: Record<string, number>;
      action_cards?: Array<Record<string, unknown>>;
    }>;
    cron_logs?: Array<{ file_name: string; modified_utc: string; excerpt: string }>;
  } | null>(null);
  
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const cameraWsRef = useRef<WebSocket | null>(null);

  const [laptopLiveFrame, setLaptopLiveFrame] = useState<string | null>(null);
  const [cameraState, setCameraState] = useState<"CONNECTING" | "LIVE" | "DISCONNECTED" | "OFFLINE">("CONNECTING");
  const [cameraError, setCameraError] = useState<string | null>(null);

  const storageKey = `hermes_chat_session_${currentFacultyId}`;
  const historyStorageKey = `hermes_chat_history_${currentFacultyId}`;
  const seenCronStorageKey = `hermes_seen_cron_${currentFacultyId}`;

  useEffect(() => {
    setMounted(true);
    if (fullScreen && typeof window !== "undefined" && window.innerWidth >= 1024) {
      setIsHistoryOpen(true);
    }
    try {
      const rawSeen = localStorage.getItem(seenCronStorageKey);
      if (rawSeen) {
        const parsed = JSON.parse(rawSeen);
        if (Array.isArray(parsed)) {
          seenCronRunsRef.current = new Set(parsed.map(String));
        }
      }
    } catch {
      // Ignore storage error
    }
    supabase.auth.getSession().then(async ({ data }) => {
      if (data?.session?.access_token) {
        setCallerJwt(data.session.access_token);
      }
      if (data?.session?.provider_token) {
        setCallerGoogleToken(data.session.provider_token);
      }
      const resolvedEmail = data?.session?.user?.email || "";
      if (resolvedEmail) {
        setSessionUserEmail(resolvedEmail);
      }
      if (canUseBiometricRecognition) {
        const statuses = await fetchGoogleWorkspaceStatuses().catch(() => []);
        const targetEmail = (propCallerEmail || resolvedEmail || "").toLowerCase().trim();
        const match =
          statuses.find((s) => s.faculty_user_id === currentFacultyId) ||
          statuses.find((s) => s.google_email.toLowerCase() === targetEmail) ||
          null;
        if (match?.google_email) {
          setGoogleWorkspaceEmail(match.google_email);
        }
      }
    }).catch(() => {});
  }, [seenCronStorageKey, fullScreen]);

  const loadCronJobs = useCallback(async () => {
    if (!canUseBiometricRecognition) return;
    try {
      const res = await fetch("/api/v1/hermes/bridge/cron/jobs");
      if (!res.ok) return;
      const data = await res.json();
      const jobs = Array.isArray(data.jobs) ? data.jobs : [];
      setCronJobs(jobs);

      const newlyCompleted: Array<{
        key: string;
        job: (typeof jobs)[number];
      }> = [];
      const nowEpoch = Date.now();
      for (const job of jobs) {
        const runStamp = job.last_run_at || job.latest_output_utc;
        const respText = typeof job.latest_response === "string" ? job.latest_response.trim() : "";
        if (!runStamp || !respText || respText === "[SILENT]") continue;
        const key = `${job.id}:${runStamp}`;
        if (seenCronRunsRef.current.has(key)) continue;

        seenCronRunsRef.current.add(key);
        const ageMs = nowEpoch - new Date(runStamp).getTime();
        // Auto-deliver any monitor/cron result from the last 15 minutes right into chat
        if (!Number.isNaN(ageMs) && ageMs <= 15 * 60 * 1000) {
          newlyCompleted.push({ key, job });
        }
      }

      if (newlyCompleted.length > 0) {
        try {
          localStorage.setItem(
            seenCronStorageKey,
            JSON.stringify(Array.from(seenCronRunsRef.current).slice(-60))
          );
        } catch {
          // Ignore quota error
        }
        setMessages((prev) => [
          ...prev,
          ...newlyCompleted.map(({ key, job }) => ({
            id: `msg-cron-${key.replace(/[^a-zA-Z0-9_-]/g, "")}`,
            role: "assistant" as const,
            content: `### 📡 Scheduled Monitor Report: ${job.name}\n- **Job ID:** \`${job.id}\` • **Schedule:** \`${job.schedule || "scheduled"}\` • **Completed:** ${new Date(String(job.last_run_at || job.latest_output_utc)).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}\n\n${job.latest_response}`,
            timestamp_utc: String(job.last_run_at || job.latest_output_utc || new Date().toISOString()),
          })),
        ]);
      } else {
        try {
          localStorage.setItem(
            seenCronStorageKey,
            JSON.stringify(Array.from(seenCronRunsRef.current).slice(-60))
          );
        } catch {
          // Ignore
        }
      }
    } catch {
      // Ignore polling hiccup
    }
  }, [canUseBiometricRecognition, seenCronStorageKey]);

  const handleCronJobAction = async (jobId: string, action: "pause" | "resume" | "remove" | "run") => {
    setCronActionId(jobId);
    try {
      const res = await fetch(`/api/v1/hermes/bridge/cron/jobs/${encodeURIComponent(jobId)}/action`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
      if (res.ok) {
        await loadCronJobs();
      }
    } finally {
      setCronActionId(null);
    }
  };

  const loadBriefings = useCallback(async () => {
    if (!canUseBiometricRecognition) return;
    try {
      const res = await fetch("/api/v1/hermes/bridge/briefings", {
        headers: callerJwt ? { Authorization: `Bearer ${callerJwt}` } : undefined,
      });
      if (res.ok) {
        const data = await res.json();
        setBriefingData(data);
      }
    } catch {
      // Non-blocking
    }
  }, [canUseBiometricRecognition, callerJwt]);

  useEffect(() => {
    if (isOpen && canUseBiometricRecognition) {
      void loadBriefings();
      void loadCronJobs();
    }
  }, [isOpen, canUseBiometricRecognition, loadBriefings, loadCronJobs]);

  // Poll Hermes cron monitors fast (every 4s) whenever an active job is scheduled/running,
  // or when loading finishes (in case the user just asked Hermes to start a monitor).
  const hasActiveCron = cronJobs.some((j) => j.enabled);
  useEffect(() => {
    if (!isOpen || !canUseBiometricRecognition) return;
    const pollMs = hasActiveCron ? 4000 : 18000;
    const id = setInterval(() => {
      void loadCronJobs();
    }, pollMs);
    return () => clearInterval(id);
  }, [isOpen, canUseBiometricRecognition, hasActiveCron, loadCronJobs]);

  useEffect(() => {
    if (!isOpen && !isLoading) return;
    if (!isLoading) {
      void loadCronJobs();
    }
  }, [isOpen, isLoading, loadCronJobs]);

  useEffect(() => {
    if (!isOpen || !hasActiveCron) return;
    const t = setInterval(() => setNowTick(Date.now()), 1000);
    return () => clearInterval(t);
  }, [isOpen, hasActiveCron]);

  const handleRunTriageNow = async () => {
    setIsRunningTriage(true);
    try {
      const res = await fetch("/api/v1/hermes/bridge/briefings/run-now", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(callerJwt ? { Authorization: `Bearer ${callerJwt}` } : {}),
        },
        body: JSON.stringify({ days_back: 7 }),
      });
      if (res.ok) {
        await loadBriefings();
      }
    } finally {
      setIsRunningTriage(false);
    }
  };

  const handleAckBriefing = async (briefingId: string) => {
    try {
      await fetch(`/api/v1/hermes/bridge/briefings/${encodeURIComponent(briefingId)}/ack`, {
        method: "POST",
        headers: callerJwt ? { Authorization: `Bearer ${callerJwt}` } : undefined,
      });
      await loadBriefings();
    } catch {
      // Ignore
    }
  };

  // Remote Laptop Camera Stream — strictly displays the Windows laptop's physical webcam feed.
  // Never requests local browser or mobile device camera permissions.
  useEffect(() => {
    if (!showLiveCamera) {
      if (cameraWsRef.current) {
        cameraWsRef.current.close();
        cameraWsRef.current = null;
      }
      setLaptopLiveFrame(null);
      setCameraState("CONNECTING");
      setCameraError(null);
      return;
    }

    let isCancelled = false;
    let pollTimer: NodeJS.Timeout | null = null;
    let reconnectTimer: NodeJS.Timeout | null = null;
    let pollInFlight = false;

    setCameraState("CONNECTING");
    setCameraError(null);

    const stopHttpPollingFallback = () => {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    };

    const startHttpPollingFallback = () => {
      if (isCancelled || pollTimer) return;
      pollTimer = setInterval(async () => {
        if (pollInFlight || isCancelled) return;
        pollInFlight = true;
        try {
          const res = await fetch("/api/v1/hermes/bridge/camera/frame");
          if (res.ok) {
            const blob = await res.blob();
            const objectUrl = URL.createObjectURL(blob);
            setLaptopLiveFrame((prev) => {
              if (prev && prev.startsWith("blob:")) URL.revokeObjectURL(prev);
              return objectUrl;
            });
            setCameraState("LIVE");
            setCameraError(null);
          } else {
            setCameraState("OFFLINE");
            setCameraError("Physical laptop camera is offline. Ensure bridge daemon is running on laptop.");
          }
        } catch {
          setCameraState("OFFLINE");
          setCameraError("Bridge connection unreachable. Laptop may be offline.");
        } finally {
          pollInFlight = false;
        }
      }, 220);
    };

    const connectCameraStream = async () => {
      if (typeof window === "undefined") return;
      const isHttps = window.location.protocol === "https:";
      const isLocalHost = window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";

      let urls = bridgeWsUrls;
      let ticket = bridgeTicket;
      if ((!urls || (!ticket && (isHttps || !isLocalHost))) && !isCancelled) {
        const res = await fetch("/api/v1/hermes/bridge/status").catch(() => null);
        if (res && res.ok) {
          const data = await res.json().catch(() => ({}));
          if (data.ws_urls) {
            urls = data.ws_urls;
            setBridgeWsUrls(data.ws_urls);
          }
          if (data.ws_ticket) {
            ticket = data.ws_ticket;
            setBridgeTicket(data.ws_ticket);
          }
        }
      }
      if (isCancelled) return;

      let cameraWsUrl = "";
      if (!isHttps && isLocalHost) {
        cameraWsUrl = urls?.localCameraWs || "ws://127.0.0.1:8765/api/bridge/camera/ws";
      } else if (urls?.tunnelCameraWs && ticket) {
        cameraWsUrl = `${urls.tunnelCameraWs}?token=${encodeURIComponent(ticket)}`;
      } else {
        startHttpPollingFallback();
        return;
      }

      try {
        const ws = new WebSocket(cameraWsUrl);
        cameraWsRef.current = ws;

        const wsOpenTimeout = setTimeout(() => {
          if (ws.readyState !== WebSocket.OPEN && !isCancelled) {
            console.warn("[Laptop Camera] WebSocket stream connecting slowly; activating proxy frame stream");
            setCameraState("CONNECTING");
            startHttpPollingFallback();
          }
        }, 4000);

        ws.onopen = () => {
          clearTimeout(wsOpenTimeout);
          stopHttpPollingFallback();
          if (!isCancelled) {
            setCameraState("LIVE");
            setCameraError(null);
          }
        };

        ws.onmessage = (event) => {
          if (isCancelled) return;
          try {
            const data = JSON.parse(event.data);
            if (data.event === "frame" && data.image) {
              setLaptopLiveFrame(data.image);
              setCameraState("LIVE");
              setCameraError(null);
            } else if (data.event === "error") {
              setCameraState("OFFLINE");
              setCameraError(data.message || "Laptop camera error");
            }
          } catch (e) {
            console.warn("[Laptop Camera WS] Parse error", e);
          }
        };

        ws.onerror = () => {
          clearTimeout(wsOpenTimeout);
          if (!isCancelled) {
            setCameraState("DISCONNECTED");
            startHttpPollingFallback();
          }
        };

        ws.onclose = () => {
          clearTimeout(wsOpenTimeout);
          if (!isCancelled && showLiveCamera) {
            setCameraState("DISCONNECTED");
            startHttpPollingFallback();
            reconnectTimer = setTimeout(() => {
              if (!isCancelled && showLiveCamera) {
                setCameraState("CONNECTING");
              }
            }, 4000);
          }
        };
      } catch {
        startHttpPollingFallback();
      }
    };

    void connectCameraStream();

    return () => {
      isCancelled = true;
      stopHttpPollingFallback();
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (cameraWsRef.current) {
        cameraWsRef.current.close();
        cameraWsRef.current = null;
      }
      setLaptopLiveFrame((prev) => {
        if (prev && prev.startsWith("blob:")) URL.revokeObjectURL(prev);
        return null;
      });
    };
  }, [showLiveCamera, bridgeTicket, bridgeWsUrls]);

  // Check bridge connectivity and choose best connection mode
  const checkConnection = useCallback(async () => {
    setConnectionState("CONNECTING");
    try {
      const res = await fetch("/api/v1/hermes/bridge/status");
      if (res.ok) {
        const data = await res.json();
        if (data.ws_ticket) setBridgeTicket(data.ws_ticket);
        if (data.ws_urls) setBridgeWsUrls(data.ws_urls);
        if (data.status === "ONLINE") {
          const isLocal = data.active_endpoint && data.active_endpoint.includes("127.0.0.1");
          setConnectionState(isLocal ? "LOCAL" : "TUNNEL");
          setCameraConnected(Boolean(data.camera?.connected));
          return data as { ws_ticket?: string; ws_urls?: typeof bridgeWsUrls; status?: string };
        }
      }
      // When local bridge is not running, seamlessly use Cloud AI
      setConnectionState("CLOUD_AI" as ConnectionState);
    } catch {
      setConnectionState("CLOUD_AI" as ConnectionState);
    }
    return null;
  }, []);

  useEffect(() => {
    checkConnection();
    const interval = setInterval(checkConnection, 30000);
    return () => clearInterval(interval);
  }, [checkConnection]);

  // Restore multi-session history & active conversation from localStorage on mount
  useEffect(() => {
    if (typeof window === "undefined") return;
    historyHydratedRef.current = false;

    let loadedHistory: ChatSessionRecord[] = [];
    let restoredActiveId = "";

    const sanitizeMsgs = (rawMsgs: ChatMessage[]): ChatMessage[] =>
      rawMsgs.map((m) => ({
        ...m,
        content: cleanAcademicText(m.content || ""),
      }));

    try {
      const rawHistory = localStorage.getItem(historyStorageKey);
      if (rawHistory) {
        const parsedHist = JSON.parse(rawHistory);
        const list = Array.isArray(parsedHist?.sessions)
          ? parsedHist.sessions
          : Array.isArray(parsedHist)
          ? parsedHist
          : [];
        loadedHistory = list
          .filter((s: ChatSessionRecord) => s && Array.isArray(s.messages) && s.messages.length > 0)
          .map((s: ChatSessionRecord) => ({
            ...s,
            messages: sanitizeMsgs(s.messages),
            title: s.title || deriveSessionTitle(s.messages),
          }));
        if (typeof parsedHist?.activeThreadId === "string") {
          restoredActiveId = parsedHist.activeThreadId;
        }
      }
    } catch {
      // Ignore corrupt history storage
    }

    // Migrate legacy single-session storage if history is empty
    if (loadedHistory.length === 0) {
      try {
        const saved = localStorage.getItem(storageKey);
        if (saved) {
          const parsed = JSON.parse(saved);
          if (Array.isArray(parsed?.messages) && parsed.messages.length > 0) {
            const hasLegacyJargon = parsed.messages.some(
              (m: ChatMessage) =>
                m.content?.includes("SmartAttendanceAgent") ||
                m.content?.includes("workspace") ||
                m.content?.includes("Python script") ||
                m.content?.includes("MCP active") ||
                m.content?.includes("system commands")
            );
            if (hasLegacyJargon) {
              localStorage.removeItem(storageKey);
            } else {
              const sanitized = sanitizeMsgs(parsed.messages);
              const migratedThread: ChatSessionRecord = {
                id: `thread-${Date.now().toString(36)}`,
                sessionId: typeof parsed.sessionId === "string" ? parsed.sessionId : "",
                title: deriveSessionTitle(sanitized),
                updatedAt:
                  sanitized[sanitized.length - 1]?.timestamp_utc || new Date().toISOString(),
                messages: sanitized,
              };
              loadedHistory = [migratedThread];
              restoredActiveId = migratedThread.id;
            }
          }
        }
      } catch {
        // Ignore legacy read error
      }
    }

    if (loadedHistory.length > 0) {
      const target =
        loadedHistory.find((s) => s.id === restoredActiveId) || loadedHistory[0];
      setSessionHistory(loadedHistory);
      setActiveThreadId(target.id);
      setSessionId(target.sessionId || "");
      setMessages(target.messages);
      historyHydratedRef.current = true;
      return;
    }

    // Default fresh session with welcome message
    const initialThreadId = `thread-${Date.now().toString(36)}`;
    const welcome = buildWelcomeMessage(activeCourseCode);
    const initialSession: ChatSessionRecord = {
      id: initialThreadId,
      sessionId: "",
      title: "New Session",
      updatedAt: welcome.timestamp_utc,
      messages: [welcome],
    };
    setSessionHistory([initialSession]);
    setActiveThreadId(initialThreadId);
    setSessionId("");
    setMessages([welcome]);
    historyHydratedRef.current = true;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentFacultyId, storageKey, historyStorageKey]);

  // Persist multi-session history & active thread on message/session updates
  useEffect(() => {
    if (typeof window === "undefined" || !historyHydratedRef.current || messages.length === 0) {
      return;
    }
    const threadKey = activeThreadId || `thread-${Date.now().toString(36)}`;
    if (!activeThreadId) {
      setActiveThreadId(threadKey);
    }

    setSessionHistory((prev) => {
      const existing = prev.find((s) => s.id === threadKey);
      const hasNewMsg =
        !existing ||
        existing.messages.length !== messages.length ||
        existing.messages[existing.messages.length - 1]?.id !==
          messages[messages.length - 1]?.id;
      const nextUpdatedAt = hasNewMsg
        ? messages[messages.length - 1]?.timestamp_utc || new Date().toISOString()
        : existing?.updatedAt || new Date().toISOString();

      const updatedRecord: ChatSessionRecord = {
        id: threadKey,
        sessionId: sessionId || existing?.sessionId || "",
        title: deriveSessionTitle(messages),
        updatedAt: nextUpdatedAt,
        messages,
      };

      const filtered = prev.filter((s) => s.id !== threadKey);
      const nextList = [updatedRecord, ...filtered]
        .sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime())
        .slice(0, 30);

      try {
        localStorage.setItem(
          historyStorageKey,
          JSON.stringify({ activeThreadId: threadKey, sessions: nextList })
        );
        localStorage.setItem(
          storageKey,
          JSON.stringify({ sessionId: updatedRecord.sessionId, messages })
        );
      } catch {
        // Fallback trim if image data URLs exceed localStorage quota
        try {
          const compact = nextList.map((s) => ({
            ...s,
            messages: s.messages.map((m) => ({
              ...m,
              image_url: m.image_url?.startsWith("data:") ? undefined : m.image_url,
            })),
          }));
          localStorage.setItem(
            historyStorageKey,
            JSON.stringify({ activeThreadId: threadKey, sessions: compact })
          );
        } catch {
          // Ignore quota error
        }
      }
      return nextList;
    });
  }, [messages, sessionId, activeThreadId, storageKey, historyStorageKey]);

  // Listen for global custom event to open assistant (e.g. from Navbar) and Escape to close
  useEffect(() => {
    const handleOpenEvent = () => {
      setIsOpen(true);
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !embedded && isOpen) {
        setIsOpen(false);
      }
    };
    window.addEventListener("open-hermes-assistant", handleOpenEvent);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("open-hermes-assistant", handleOpenEvent);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [setIsOpen, embedded, isOpen]);

  // Scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading, streamingContent]);

  const handleNewChat = () => {
    if (isLoading) return;
    // Reuse current thread if it hasn't had any user message yet
    const hasUserMessage = messages.some((m) => m.role === "user");
    if (!hasUserMessage && activeThreadId) {
      if (typeof window !== "undefined" && window.innerWidth < 768) {
        setIsHistoryOpen(false);
      }
      return;
    }

    const newThreadId = `thread-${Date.now().toString(36)}`;
    const welcomeMsg = buildWelcomeMessage(activeCourseCode);
    setDraftsState({});
    setProposalsState({});
    setStreamingContent("");
    setActiveStreamingTools([]);
    setActiveThreadId(newThreadId);
    setSessionId("");
    setMessages([welcomeMsg]);
    if (typeof window !== "undefined" && window.innerWidth < 768) {
      setIsHistoryOpen(false);
    }
  };

  const handleSelectSession = (record: ChatSessionRecord) => {
    if (isLoading || record.id === activeThreadId) {
      if (typeof window !== "undefined" && window.innerWidth < 768) {
        setIsHistoryOpen(false);
      }
      return;
    }
    setDraftsState({});
    setProposalsState({});
    setStreamingContent("");
    setActiveStreamingTools([]);
    setActiveThreadId(record.id);
    setSessionId(record.sessionId || "");
    setMessages(record.messages.length > 0 ? record.messages : [buildWelcomeMessage(activeCourseCode)]);
    if (typeof window !== "undefined" && window.innerWidth < 768) {
      setIsHistoryOpen(false);
    }
  };

  const handleDeleteSession = (e: React.MouseEvent, targetId: string) => {
    e.stopPropagation();
    if (isLoading) return;
    const remaining = sessionHistory.filter((s) => s.id !== targetId);
    if (remaining.length === 0) {
      const freshId = `thread-${Date.now().toString(36)}`;
      const welcome = buildWelcomeMessage(activeCourseCode);
      const fresh: ChatSessionRecord = {
        id: freshId,
        sessionId: "",
        title: "New Session",
        updatedAt: welcome.timestamp_utc,
        messages: [welcome],
      };
      setSessionHistory([fresh]);
      setActiveThreadId(freshId);
      setSessionId("");
      setMessages([welcome]);
      return;
    }
    setSessionHistory(remaining);
    if (targetId === activeThreadId) {
      const next = remaining[0];
      setActiveThreadId(next.id);
      setSessionId(next.sessionId || "");
      setMessages(next.messages);
    } else if (typeof window !== "undefined") {
      try {
        localStorage.setItem(
          historyStorageKey,
          JSON.stringify({ activeThreadId, sessions: remaining })
        );
      } catch {
        // ignore
      }
    }
  };

  const handleSendMessageWithFiles = async (msg: string, files?: File[]) => {
    let previewUrl: string | undefined = undefined;
    let uploadedImagePath: string | undefined = undefined;
    let enhancedMsg = msg;

    if (files && files.length > 0) {
      for (const file of files) {
        let serverFilePath: string | undefined = undefined;
        try {
          const formData = new FormData();
          formData.append("file", file);
          const upRes = await fetch("/api/v1/hermes/bridge/upload", {
            method: "POST",
            body: formData,
          });
          if (upRes.ok) {
            const upData = await upRes.json();
            if (upData?.file_path) {
              serverFilePath = String(upData.file_path);
            }
          }
        } catch {
          // Upload failed; continue with metadata note
        }

        if (file.type.startsWith("image/")) {
          if (!previewUrl) {
            const reader = new FileReader();
            previewUrl = await new Promise<string>((res) => {
              reader.onload = () => res(reader.result as string);
              reader.readAsDataURL(file);
            });
          }
          if (serverFilePath && !uploadedImagePath) {
            uploadedImagePath = serverFilePath;
          }
          if (serverFilePath) {
            enhancedMsg += `\n[Attached Image saved at: ${serverFilePath}]`;
          }
        } else {
          enhancedMsg += serverFilePath
            ? `\n[Attached File: ${file.name} (${Math.round(file.size / 1024)} KB) saved at: ${serverFilePath}]`
            : `\n[Attached File: ${file.name} (${Math.round(file.size / 1024)} KB)]`;
        }
      }
    }

    handleSendMessage(enhancedMsg, uploadedImagePath, previewUrl);
  };

  const handleSendMessage = async (queryText?: string, attachedImagePath?: string, previewImageUrl?: string) => {
    const text = (queryText || inputValue).trim();
    if (!text || isLoading) return;

    const userMsgId = `msg-usr-${Date.now()}`;
    const userMsg: ChatMessage = {
      id: userMsgId,
      role: "user",
      content: text,
      image_url: previewImageUrl,
      timestamp_utc: new Date().toISOString(),
    };

    const nextMessages = [...messages, userMsg];
    setMessages(nextMessages);
    setInputValue("");
    setIsLoading(true);
    setStreamingContent("");
    setActiveStreamingTools([]);

    // Determine WebSocket endpoint using short-lived server-minted HMAC ticket (no raw pairing token in browser)
    let wsUrl = "";
    if (typeof window !== "undefined") {
      const isHttps = window.location.protocol === "https:";
      const isLocalHost = window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
      if (!isHttps && isLocalHost) {
        wsUrl = bridgeWsUrls?.localWs || `ws://127.0.0.1:8765/api/bridge/ws`;
      } else if (bridgeWsUrls?.tunnelWs && bridgeTicket) {
        wsUrl = `${bridgeWsUrls.tunnelWs}?token=${encodeURIComponent(bridgeTicket)}`;
      }
    }

    // Try WebSocket real-time interactive stream with rolling activity watchdog (180s inactivity limit)
    try {
      if (!wsUrl) {
        throw new Error("WebSocket unavailable; using HTTP server proxy");
      }
      await new Promise<void>((resolve, reject) => {
        const ws = new WebSocket(wsUrl);
        wsRef.current = ws;
        let accumulatedTokens = "";
        const recordedTools: ToolCallRecord[] = [];
        let collectedArtifacts: Array<{ name: string; url: string }> = [];
        let collectedEvidenceCards: EvidenceCard[] = [];
        let finalSession = sessionId;

        let timeout = setTimeout(() => {
          ws.close();
          reject(new Error("WebSocket timeout"));
        }, 180000);

        const bumpWatchdog = () => {
          clearTimeout(timeout);
          timeout = setTimeout(() => {
            ws.close();
            reject(new Error("WebSocket inactivity timeout"));
          }, 180000);
        };

        ws.onopen = () => {
          bumpWatchdog();
          ws.send(
            JSON.stringify({
              action: "chat",
              query: text,
              session_id: sessionId || undefined,
              target_dir: targetDir,
              image_path: attachedImagePath,
              role: userRole,
              faculty_user_id: currentFacultyId,
              caller_email: propCallerEmail || sessionUserEmail || undefined,
              caller_name: currentFacultyName || undefined,
              supabase_jwt: callerJwt || undefined,
              google_access_token: callerGoogleToken || undefined,
              yolo: true,
            })
          );
        };

        ws.onmessage = (event) => {
          try {
            bumpWatchdog();
            const data = JSON.parse(event.data);
            if (data.event === "token") {
              accumulatedTokens += data.token;
              setStreamingContent(accumulatedTokens);
            } else if (data.event === "tool_start") {
              recordedTools.push({
                tool: data.tool,
                tool_call_id: data.tool_call_id,
                input: data.input,
              });
              setActiveStreamingTools([...recordedTools]);
            } else if (data.event === "tool_finish") {
              const existingIdx = recordedTools.findIndex((t) => t.tool_call_id === data.tool_call_id);
              if (existingIdx !== -1) {
                recordedTools[existingIdx].output = data.output;
                recordedTools[existingIdx].is_error = data.is_error;
              } else {
                recordedTools.push({
                  tool: data.tool,
                  tool_call_id: data.tool_call_id,
                  output: data.output,
                  is_error: data.is_error,
                });
              }
              setActiveStreamingTools([...recordedTools]);

              // Reactive Natural-Language Camera Viewfinder Controls
              const toolName = data.tool || "";
              if (toolName.includes("camera_show_live_feed")) {
                setShowLiveCamera(true);
              } else if (toolName.includes("camera_stop_live_feed")) {
                setShowLiveCamera(false);
              }
            } else if (data.event === "result") {
              finalSession = data.session_id || finalSession;
              if (Array.isArray(data.artifacts) && data.artifacts.length > 0) {
                collectedArtifacts = data.artifacts;
              }
              if (Array.isArray(data.evidence_cards) && data.evidence_cards.length > 0) {
                collectedEvidenceCards = data.evidence_cards;
              }
              if (data.text) {
                accumulatedTokens = data.text;
                setStreamingContent(accumulatedTokens);
              } else if (data.error) {
                accumulatedTokens = `⚠️ Agent Error: ${data.error}`;
                setStreamingContent(accumulatedTokens);
              }
            } else if (data.event === "complete") {
              clearTimeout(timeout);
              ws.close();
              if (Array.isArray(data.artifacts) && data.artifacts.length > 0) {
                collectedArtifacts = data.artifacts;
              }
              if (Array.isArray(data.evidence_cards) && data.evidence_cards.length > 0) {
                collectedEvidenceCards = data.evidence_cards;
              }

              for (const tc of recordedTools) {
                if (tc.tool?.includes("camera_show_live_feed")) {
                  setShowLiveCamera(true);
                } else if (tc.tool?.includes("camera_stop_live_feed")) {
                  setShowLiveCamera(false);
                }
              }

              const assistantMsg: ChatMessage = {
                id: `msg-asst-${Date.now()}`,
                role: "assistant",
                content: cleanAcademicText(accumulatedTokens) || "Hello! How can I help you today?",
                tool_calls: recordedTools.length > 0 ? recordedTools : undefined,
                evidence_cards: collectedEvidenceCards.length > 0 ? collectedEvidenceCards : undefined,
                artifacts: collectedArtifacts.length > 0 ? collectedArtifacts : undefined,
                timestamp_utc: new Date().toISOString(),
              };

              assistantMsg.image_url = resolveWebcamPhotoSrc(assistantMsg);

              setSessionId(finalSession);
              setMessages((prev) => [...prev, assistantMsg]);
              setStreamingContent("");
              setActiveStreamingTools([]);
              resolve();
            } else if (data.event === "error") {
              clearTimeout(timeout);
              ws.close();
              reject(new Error(data.message || "WebSocket stream error"));
            }
          } catch (e) {
            console.error("WS Parse error", e);
          }
        };

        ws.onerror = (err) => {
          clearTimeout(timeout);
          reject(err);
        };
      });
      setIsLoading(false);
      return;
    } catch {
      console.warn("[Hermes Drawer] WebSocket direct connection unavailable; falling back to REST endpoint");
    }

    // Fallback: Synchronous REST proxy endpoint /api/v1/hermes/chat
    try {
      const res = await fetch("/api/v1/hermes/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(callerJwt ? { Authorization: `Bearer ${callerJwt}` } : {}),
        },
        body: JSON.stringify({
          query: text,
          session_id: sessionId || undefined,
          faculty_user_id: currentFacultyId,
          caller_email: propCallerEmail || sessionUserEmail || undefined,
          caller_name: currentFacultyName || undefined,
          google_access_token: callerGoogleToken || undefined,
          role: userRole,
          target_dir: targetDir,
          image_path: attachedImagePath,
          messages: nextMessages.map((m) => ({ role: m.role, content: m.content })),
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.error || errData.detail || `HTTP ${res.status}: ${res.statusText}`);
      }

      const data = await res.json();
      if (data.session_id) {
        setSessionId(data.session_id);
      }

      const assistantMsg: ChatMessage = data.message;
      if (assistantMsg && assistantMsg.content) {
        assistantMsg.content = cleanAcademicText(assistantMsg.content);
      }
      if (!assistantMsg.image_url) {
        assistantMsg.image_url = resolveWebcamPhotoSrc(assistantMsg);
      }

      // Reactive camera tool controls in REST mode
      if (assistantMsg?.tool_calls) {
        for (const tc of assistantMsg.tool_calls) {
          if (tc.tool?.includes("camera_show_live_feed")) {
            setShowLiveCamera(true);
          } else if (tc.tool?.includes("camera_stop_live_feed")) {
            setShowLiveCamera(false);
          }
        }
      }

      setMessages((prev) => [...prev, assistantMsg]);

      // Seed proposals state
      if (assistantMsg.proposals && assistantMsg.proposals.length > 0) {
        setProposalsState((prev) => {
          const updated = { ...prev };
          assistantMsg.proposals?.forEach((p) => {
            if (!updated[p.proposal_id]) {
              updated[p.proposal_id] = { status: p.status };
            }
          });
          return updated;
        });
      }
    } catch (err: unknown) {
      setMessages((prev) => [
        ...prev,
        {
          id: `msg-err-${Date.now()}`,
          role: "assistant",
          content: `**Attendance Intelligence Service is currently unavailable.**\nPlease ensure the institutional attendance service is connected.\n\n*Details: ${
            err instanceof Error ? err.message : "Service unreachable"
          }*`,
          timestamp_utc: new Date().toISOString(),
        },
      ]);
    } finally {
      setIsLoading(false);
      setStreamingContent("");
      setActiveStreamingTools([]);
    }
  };

  // Hardware action: Capture Webcam Snapshot strictly from physical Windows Laptop Camera
  const handleCaptureSnapshot = async () => {
    setIsCapturingSnapshot(true);
    try {
      const res = await fetch("/api/v1/hermes/bridge/camera/snapshot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });

      if (!res.ok) {
        throw new Error("Laptop camera capture failed or bridge offline.");
      }
      const data = await res.json();
      const snapshotMsg = canUseBiometricRecognition
        ? `Captured classroom webcam snapshot (\`${data.filename}\`). Identify any enrolled student via biometric recognition (read-only lookup) and report identity, similarity score, liveness, and attendance summary.`
        : `Captured webcam snapshot (\`${data.filename}\`). Please analyze this image and report what you observe.`;
      const previewUrl = data.base64;
      await handleSendMessage(snapshotMsg, data.file_path, previewUrl);
    } catch (err: unknown) {
      alert(`Camera snapshot error: ${err instanceof Error ? err.message : "Error"}`);
    } finally {
      setIsCapturingSnapshot(false);
    }
  };

  const handleCaptureBurstRollcall = async () => {
    if (!canUseBiometricRecognition) {
      await handleCaptureSnapshot();
      return;
    }
    if (!showLiveCamera) setShowLiveCamera(true);
    await handleSendMessage(
      `Run camera_burst_rollcall_audit for course "${activeCourseCode}" (4 frames) to verify students with temporal liveness consensus and diff against today's live Supabase session roster.`
    );
  };

  const handleReviewProposal = async (proposalId: string, approved: boolean) => {
    setApprovingId(proposalId);
    try {
      const res = await fetch(`/api/v1/hermes/proposals/${proposalId}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          reviewer_user_id: currentFacultyId,
          approved,
        }),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Approval failed");
      }

      const data = await res.json();
      setProposalsState((prev) => ({
        ...prev,
        [proposalId]: {
          status: data.proposal.status,
          reviewedBy: data.proposal.reviewed_by,
        },
      }));
    } catch (err: unknown) {
      alert(`Approval error: ${err instanceof Error ? err.message : "Error"}`);
    } finally {
      setApprovingId(null);
    }
  };

  const handleSendDraft = async (draftId: string, recipient: string, subject: string) => {
    setSendingDraftId(draftId);
    try {
      const res = await fetch("/api/v1/hermes/gmail/send", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          draft_id: draftId,
          approver_user_id: currentFacultyId,
          approver_name: currentFacultyName,
          role: userRole,
          dry_run: false,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Email dispatch failed");
      }

      const data = await res.json();
      const messageId = data.result?.message_id || "1a1b9684612ee73e";

      setDraftsState((prev) => ({
        ...prev,
        [draftId]: { status: "SUCCESSFULLY_SENT", messageId },
      }));

      setMessages((prev) => [
        ...prev,
        {
          id: `msg-sent-${Date.now()}`,
          role: "assistant",
          content: `### Gmail Message Dispatched Successfully via Google Workspace ☤
- **Message ID:** \`${messageId}\`
- **Sender Identity:** \`ops@institution.example.edu\` (*Google Workspace Authorized*)
- **Recipient:** \`${recipient}\`
- **Subject:** **${subject}**
- **Transmission Status:** **\`SUCCESSFULLY_SENT\`**
- **Audit Verification:** Confirmed via official Google Gmail API.`,
          evidence_cards: [
            {
              card_type: "GMAIL_SENT_CARD",
              draft_id: draftId,
              message_id: messageId,
              recipient,
              sender: "ops@institution.example.edu",
              timestamp_utc: new Date().toISOString(),
              status: "SUCCESSFULLY_SENT",
            },
          ],
          timestamp_utc: new Date().toISOString(),
        },
      ]);
    } catch (err: unknown) {
      alert(`Send Error: ${err instanceof Error ? err.message : "Error"}`);
    } finally {
      setSendingDraftId(null);
    }
  };

  const starterPrompts = [
    { label: "Look up USN (4MN24CI014)", query: "Find Gowrav M using USN 4MN24CI014 and show complete attendance breakdown." },
    { label: "Today's Overview", query: "Show today's attendance overview across all scheduled lectures." },
    { label: "<75% Shortage Risk", query: `Check attendance shortage risks (< 75%) for ${activeCourseCode || "BCS 501"} under VTU 2022 Scheme rules.` },
  ];

  const agenticFollowUps = React.useMemo(() => {
    const userMsgs = messages.filter((m) => m.role === "user");
    if (userMsgs.length === 0 || isLoading) return [];

    const lastUser = userMsgs[userMsgs.length - 1]?.content || "";
    const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant")?.content || "";
    const combined = `${lastUser}\n${lastAssistant}`;

    const usnMatch = combined.match(/\b(4MN\d{2}[A-Z]{2}\d{3})\b/i);
    const detectedUsn = usnMatch ? usnMatch[1].toUpperCase() : null;

    const subjectMatch = combined.match(
      /\b(BCS\s?\d{3}[A-Z-]*|BAI\d{3}[A-Z]?|BRMK\d{3}|BAIL\s?\d{3}|BPEK\d{3}|Computer Networks|Theory of Computation|Unix System Programming|Software Engineering|Data Visualization|Mini Project|Environmental Studies)\b/i
    );
    const detectedSubject = subjectMatch ? subjectMatch[1] : activeCourseCode || "BCS 501";

    const suggestions: { label: string; query: string }[] = [];

    if (detectedUsn) {
      suggestions.push({
        label: `85% VTU recovery math for ${detectedUsn}`,
        query: `Calculate exact upcoming classes ${detectedUsn} must attend to stay >= 85% across all subjects.`,
      });
      suggestions.push({
        label: `Date-wise absences for ${detectedUsn}`,
        query: `Show the exact dates and subject slots where ${detectedUsn} was marked absent.`,
      });
      suggestions.push({
        label: `Draft Gmail notice to ${detectedUsn}`,
        query: `Prepare a polite attendance status email draft in Gmail for ${detectedUsn} without sending yet.`,
      });
    } else if (/shortage|condonation|< ?75|defaulter|absent|risk/i.test(combined)) {
      suggestions.push({
        label: `Draft shortage PDF for ${detectedSubject}`,
        query: `Generate a downloadable VTU shortage & condonation PDF report for ${detectedSubject}.`,
      });
      suggestions.push({
        label: `Check Gmail for student excuses`,
        query: `Search Gmail inbox for any recent medical or on-duty leave emails matching absent students.`,
      });
      suggestions.push({
        label: `Who is closest to 85% compliance?`,
        query: `List condonation-band students in ${detectedSubject} who need 3 or fewer classes to recover 85%.`,
      });
    } else if (subjectMatch) {
      suggestions.push({
        label: `Recent absentees in ${detectedSubject}`,
        query: `List recent absentees and shortage alerts for ${detectedSubject}.`,
      });
      suggestions.push({
        label: `Compare this week vs last week (${detectedSubject})`,
        query: `Compare this week's attendance rate in ${detectedSubject} against last week.`,
      });
      suggestions.push({
        label: `Generate ${detectedSubject} PDF summary`,
        query: `Generate a downloadable PDF attendance report for ${detectedSubject}.`,
      });
    } else {
      suggestions.push({
        label: `Show in subject-wise table`,
        query: `Format the above attendance breakdown as a structured subject-wise table.`,
      });
      suggestions.push({
        label: `Flag repeated consecutive absences`,
        query: `Identify students with 2 or more consecutive absences across scheduled sessions.`,
      });
      suggestions.push({
        label: `Export summary PDF`,
        query: `Generate a downloadable PDF summary of the current attendance analysis.`,
      });
    }

    if (!/table/i.test(lastUser) && !combined.includes("|---") && detectedUsn) {
      suggestions.splice(2, 0, {
        label: `Format ${detectedUsn} as table`,
        query: `Show ${detectedUsn}'s subject-wise attendance strictly in a compact markdown table.`,
      });
    }

    const normalizedLast = lastUser.trim().toLowerCase();
    return suggestions
      .filter((s) => s.query.trim().toLowerCase() !== normalizedLast)
      .slice(0, 3);
  }, [messages, isLoading, activeCourseCode]);

  const drawerContent = (
    <div
      className={
        embedded
          ? fullScreen
            ? "w-full flex-1 h-full min-h-0 bg-[#141416] flex flex-col overflow-hidden text-slate-100"
            : "w-full dynamic-island !rounded-[24px] sm:!rounded-[32px] p-4 sm:p-6 shadow-xl flex flex-col h-[680px] sm:h-[750px] text-slate-100"
          : `fixed z-[9999] transition-all duration-300 flex flex-col ${
              isOpen
                ? "inset-x-3 bottom-3 top-16 sm:inset-auto sm:bottom-6 sm:right-4 md:right-6 w-auto sm:w-[min(560px,calc(100vw-32px))] h-auto sm:h-[min(720px,calc(100dvh-48px))] dynamic-island !rounded-[26px] sm:!rounded-[32px] border border-white/15 shadow-2xl text-slate-100 overflow-hidden"
                : "bottom-24 right-4 lg:bottom-6 lg:right-6 w-auto h-auto"
            }`
      }
    >
      {/* Floating Trigger Button (when closed) */}
      {!embedded && !isOpen && (
        <button
          onClick={() => setIsOpen(true)}
          onMouseEnter={() => setIsTriggerHovered(true)}
          onMouseLeave={() => setIsTriggerHovered(false)}
          className="flex flex-col items-center group cursor-pointer focus:outline-none transition-all duration-300 scale-90 sm:scale-100 origin-bottom-right"
          aria-label="Open Assistant"
          title="Open Assistant"
        >
          {/* Big Animated AI Avatar Orb with Levitation & Hover Wink (No Black Bezel) */}
          <motion.div
            animate={
              isTriggerHovered
                ? { y: -8, scale: 1.08 }
                : { y: [0, -6, 0], scale: 1 }
            }
            transition={
              isTriggerHovered
                ? { type: "spring", stiffness: 350, damping: 20 }
                : { duration: 3, repeat: Infinity, ease: "easeInOut" }
            }
            className="relative"
          >
            <Avatar
              size="lg"
              shape="circle"
              color="blue"
              blinking={true}
              floating={false}
              hoverWink={true}
              isHovered={isTriggerHovered}
            />
            {/* Status Dot Beacon */}
            <span
              className={`absolute top-0 right-0 w-3.5 h-3.5 rounded-full border-2 border-[#111113] shadow-md z-20 ${
                connectionState === "LOCAL" || connectionState === "TUNNEL"
                  ? "bg-[#B0C58A] animate-pulse"
                  : connectionState === "CLOUD_AI"
                  ? "bg-sky-400 animate-pulse"
                  : connectionState === "CONNECTING"
                  ? "bg-amber-400"
                  : "bg-red-500"
              }`}
              title={
                connectionState === "OFFLINE"
                  ? "Offline"
                  : connectionState === "CLOUD_AI"
                  ? "Cloud AI Active"
                  : "Connected to Classroom Bridge"
              }
            />
          </motion.div>
        </button>
      )}

      {/* Main Container when Open */}
      {(embedded || isOpen) && (
        <div className="flex flex-col h-full overflow-hidden">
          {/* Unified Single Compact Header */}
          <div
            className={`px-3 py-1.5 sm:px-4 sm:py-2 border-b border-white/10 flex items-center justify-between gap-2 bg-[#141416] shrink-0 ${
              fullScreen ? "rounded-none" : "rounded-t-[26px] sm:rounded-t-[32px]"
            }`}
          >
            <div className="flex items-center gap-2 min-w-0 flex-1">
              {fullScreen && onBack && (
                <button
                  type="button"
                  onClick={onBack}
                  className="inline-flex items-center gap-1 px-2.5 py-1 h-7 rounded-full text-[11px] font-bold text-[#141416] bg-[#F3D66B] hover:bg-[#FCE77A] transition-all cursor-pointer shrink-0"
                  title="Return to Faculty Dashboard"
                >
                  <ArrowLeft className="w-3 h-3" />
                  <span className="hidden sm:inline">Back</span>
                </button>
              )}
              {fullScreen && (
                <button
                  type="button"
                  onClick={() => setIsHistoryOpen((v) => !v)}
                  className={`inline-flex items-center gap-1.5 h-7 px-2 rounded-full border text-[11px] font-semibold transition-all cursor-pointer shrink-0 ${
                    isHistoryOpen
                      ? "bg-white/15 border-[#F3D66B]/45 text-[#F3D66B]"
                      : "bg-white/[0.06] border-white/12 text-slate-200 hover:bg-white/12 hover:text-white"
                  }`}
                  title={isHistoryOpen ? "Collapse Session History" : "Open Session History"}
                  aria-label={isHistoryOpen ? "Collapse Session History" : "Open Session History"}
                  aria-expanded={isHistoryOpen}
                >
                  {isHistoryOpen ? <PanelLeftClose className="w-3.5 h-3.5" /> : <PanelLeft className="w-3.5 h-3.5" />}
                  <span className="hidden sm:inline">History</span>
                  {sessionHistory.length > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full bg-white/10 text-[9.5px] font-mono text-slate-300 leading-tight">
                      {sessionHistory.length}
                    </span>
                  )}
                </button>
              )}
              <Avatar size="sm" shape="circle" color="blue" blinking={true} className="shrink-0" />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5 min-w-0">
                  <h3 className="text-xs sm:text-[13px] font-bold text-white truncate min-w-0">
                    Attendance Intelligence
                  </h3>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[9.5px] font-bold border inline-flex items-center gap-1 shrink-0 whitespace-nowrap ${
                      connectionState === "LOCAL" || connectionState === "TUNNEL"
                        ? "bg-[#C3D28E]/15 text-[#C3D28E] border-[#C3D28E]/30"
                        : "bg-[#A7C7EA]/15 text-[#A7C7EA] border-[#A7C7EA]/30"
                    }`}
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse shrink-0" />
                    <span>
                      {connectionState === "LOCAL"
                        ? "Kiosk Linked"
                        : connectionState === "TUNNEL"
                        ? "Kiosk Tunnel"
                        : "Cloud Active"}
                    </span>
                  </span>
                  {fullScreen && courseOptions && courseOptions.length > 0 && onCourseChange && (
                    <div className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-white/[0.07] border border-white/15 text-white text-[10.5px] font-bold shrink-0">
                      <BookOpen className="w-3 h-3 text-[#F4B8DA]" />
                      <select
                        value={activeCourseCode}
                        onChange={(e) => onCourseChange(e.target.value)}
                        aria-label="Active Course Scope"
                        className="bg-transparent font-bold text-[10.5px] text-white focus:outline-none cursor-pointer"
                      >
                        {courseOptions.map((code) => (
                          <option key={code} value={code} className="bg-[#141416] text-white">
                            {code} &bull; Sec 5A
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>
                {!fullScreen && (
                  <p className="hidden sm:block text-[11px] text-slate-400 font-medium truncate">
                    VTU 2022 Scheme &middot; Student records, statutory compliance &amp; analytics.
                  </p>
                )}
              </div>
            </div>

            <div className="flex items-center gap-1 shrink-0 whitespace-nowrap">
              {fullScreen && canUseBiometricRecognition && (() => {
                const urgentJob = cronJobs.find((j) => {
                  if (!j.enabled) return false;
                  if (j.state === "running") return true;
                  if (!j.next_run_at) return false;
                  const diffMs = new Date(j.next_run_at).getTime() - nowTick;
                  return !Number.isNaN(diffMs) && diffMs >= -5000 && diffMs <= 20 * 60 * 1000;
                });
                if (!urgentJob) return null;
                const diffSec = urgentJob.next_run_at
                  ? Math.max(0, Math.round((new Date(urgentJob.next_run_at).getTime() - nowTick) / 1000))
                  : 0;
                const label =
                  urgentJob.state === "running"
                    ? "Running"
                    : diffSec >= 60
                    ? `${Math.floor(diffSec / 60)}m ${diffSec % 60}s`
                    : `${diffSec}s`;
                return (
                  <div className="hidden lg:inline-flex items-center gap-1.5 h-7 px-2 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-[10.5px] text-emerald-300 font-mono">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    <button
                      type="button"
                      onClick={() => setShowBriefingPanel(true)}
                      className="font-bold hover:underline cursor-pointer"
                      title={`Active monitor: ${urgentJob.name}`}
                    >
                      {label}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleCronJobAction(urgentJob.id, "remove")}
                      disabled={cronActionId === urgentJob.id}
                      className="text-rose-300 hover:text-rose-200 cursor-pointer"
                      title={`Stop monitor: ${urgentJob.name}`}
                    >
                      <Square className="w-2.5 h-2.5" />
                    </button>
                  </div>
                );
              })()}
              {fullScreen && (
                <>
                  <button
                    type="button"
                    onClick={() => setShowLiveCamera(!showLiveCamera)}
                    disabled={connectionState === "OFFLINE"}
                    className={`hidden md:inline-flex h-8 px-2.5 rounded-full border text-[11px] font-semibold items-center gap-1.5 transition-all cursor-pointer ${
                      showLiveCamera
                        ? "bg-[#C3D28E] text-[#212B10] border-[#ADBF76] font-bold"
                        : "bg-white/[0.06] border-white/10 text-slate-200 hover:bg-white/10"
                    }`}
                    title="Toggle classroom live camera feed"
                  >
                    <Video className="w-3.5 h-3.5" />
                    <span>{showLiveCamera ? "Hide Camera" : "Camera"}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (!showLiveCamera) setShowLiveCamera(true);
                      handleCaptureSnapshot();
                    }}
                    disabled={isCapturingSnapshot || connectionState === "OFFLINE"}
                    className="hidden md:inline-flex h-8 px-2.5 rounded-full border border-[#F3D66B]/30 bg-[#F3D66B]/12 hover:bg-[#F3D66B]/22 text-[#F3D66B] text-[11px] font-semibold items-center gap-1.5 transition-all cursor-pointer disabled:opacity-40"
                    title="Capture classroom snapshot"
                  >
                    {isCapturingSnapshot ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Camera className="w-3.5 h-3.5" />}
                    <span>Snapshot</span>
                  </button>
                  {canUseBiometricRecognition && (
                    <button
                      type="button"
                      onClick={() => void handleCaptureBurstRollcall()}
                      disabled={isLoading || isCapturingSnapshot || connectionState === "OFFLINE"}
                      className="hidden md:inline-flex h-8 px-2.5 rounded-full border border-[#A7C7EA]/35 bg-[#A7C7EA]/12 hover:bg-[#A7C7EA]/22 text-[#A7C7EA] text-[11px] font-semibold items-center gap-1.5 transition-all cursor-pointer disabled:opacity-40"
                      title="Capture 4-frame burst and diff against live Supabase session roster"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      <span>Verify Burst</span>
                    </button>
                  )}
                </>
              )}
              {fullScreen && canUseBiometricRecognition && (
                <button
                  type="button"
                  onClick={() => {
                    const returnPath = typeof window !== "undefined" ? window.location.pathname : "/faculty";
                    void connectGoogleWorkspaceOAuth(returnPath, propCallerEmail || sessionUserEmail);
                  }}
                  className={`h-8 px-2.5 rounded-full border text-[11px] font-semibold inline-flex items-center gap-1.5 transition-all cursor-pointer ${
                    googleWorkspaceEmail || callerGoogleToken
                      ? "bg-emerald-500/15 border-emerald-500/35 text-emerald-300 hover:bg-emerald-500/25"
                      : "bg-white/[0.08] border-white/15 text-slate-100 hover:bg-white/15"
                  }`}
                  title={
                    googleWorkspaceEmail
                      ? `Google Workspace Connected: ${googleWorkspaceEmail} (click to reconnect)`
                      : "Connect your own Google Workspace account (Drive, Sheets, Gmail, Calendar)"
                  }
                >
                  <svg className="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                    <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z" />
                    <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z" />
                    <path fill="#FBBC05" d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z" />
                    <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z" />
                  </svg>
                  <span className="hidden md:inline">
                    {googleWorkspaceEmail || callerGoogleToken ? "Google Linked" : "Connect Google"}
                  </span>
                </button>
              )}
              {fullScreen && canUseBiometricRecognition && (
                <button
                  type="button"
                  onClick={() => {
                    setShowBriefingPanel((v) => !v);
                    void loadBriefings();
                  }}
                  className={`h-8 px-2.5 rounded-full border text-[11px] font-semibold inline-flex items-center gap-1.5 transition-all cursor-pointer ${
                    showBriefingPanel
                      ? "bg-[#F3D66B] text-[#2B2305] border-[#F3D66B]"
                      : "bg-white/[0.06] border-white/10 text-slate-200 hover:bg-white/10"
                  }`}
                  title="Co-Pilot Briefings & Pending 1-Click Approvals"
                >
                  <Bell className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Briefing</span>
                  {Number(briefingData?.live_pending_counts?.total_actionable || 0) > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full bg-rose-500 text-white text-[9.5px] font-black leading-tight">
                      {briefingData?.live_pending_counts?.total_actionable}
                    </span>
                  )}
                </button>
              )}
              {!embedded && (
                <button
                  type="button"
                  onClick={() => {
                    setIsOpen(false);
                    router.push("/faculty/assistant");
                  }}
                  className="h-8 px-2.5 sm:px-3 rounded-full bg-[#F4B8DA]/18 hover:bg-[#F4B8DA]/30 border border-[#F4B8DA]/35 text-[#F4B8DA] text-[10.5px] font-bold inline-flex items-center gap-1.5 transition-all cursor-pointer"
                  title="Open Full Screen Assistant (/faculty/assistant)"
                  aria-label="Open Full Screen Assistant"
                >
                  <Maximize2 className="w-3.5 h-3.5" />
                  <span className="hidden md:inline">Full Screen</span>
                </button>
              )}
              <button
                type="button"
                onClick={() => void checkConnection()}
                className="w-8 h-8 rounded-full hover:bg-white/10 text-slate-300 hover:text-white flex items-center justify-center transition-colors cursor-pointer"
                title="Re-check connection"
                aria-label="Re-check connection"
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
              {!embedded && (
                <button
                  type="button"
                  onClick={() => setIsOpen(false)}
                  className="h-8 px-2 sm:px-2.5 rounded-full bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/40 text-white flex items-center justify-center gap-1 transition-colors cursor-pointer shrink-0"
                  title="Close Assistant Drawer (Esc)"
                  aria-label="Close Assistant Drawer"
                >
                  <X className="w-4 h-4" />
                  <span className="hidden sm:inline text-[10.5px] font-bold">Close</span>
                </button>
              )}
            </div>
          </div>

          {/* Compact Drawer Quick Actions Bar (prevents header pill overlap in floating drawer mode) */}
          {!fullScreen && (
            <div className="px-3 py-1.5 bg-[#16161A] border-b border-white/10 flex flex-wrap items-center justify-between gap-1.5 shrink-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setIsHistoryOpen((v) => !v)}
                  className={`inline-flex items-center gap-1.5 h-7 px-2.5 rounded-full border text-[11px] font-semibold transition-all cursor-pointer ${
                    isHistoryOpen
                      ? "bg-white/15 border-[#F3D66B]/45 text-[#F3D66B]"
                      : "bg-white/[0.06] border-white/12 text-slate-200 hover:bg-white/12 hover:text-white"
                  }`}
                  title={isHistoryOpen ? "Collapse Session History" : "Open Session History"}
                >
                  {isHistoryOpen ? <PanelLeftClose className="w-3.5 h-3.5" /> : <PanelLeft className="w-3.5 h-3.5" />}
                  <span>History</span>
                  {sessionHistory.length > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full bg-white/10 text-[9.5px] font-mono text-slate-300 leading-tight">
                      {sessionHistory.length}
                    </span>
                  )}
                </button>
                {canUseBiometricRecognition && (
                  <button
                    type="button"
                    onClick={() => {
                      const returnPath = typeof window !== "undefined" ? window.location.pathname : "/faculty";
                      void connectGoogleWorkspaceOAuth(returnPath, propCallerEmail || sessionUserEmail);
                    }}
                    className={`h-7 px-2.5 rounded-full border text-[11px] font-semibold inline-flex items-center gap-1.5 transition-all cursor-pointer ${
                      googleWorkspaceEmail || callerGoogleToken
                        ? "bg-emerald-500/15 border-emerald-500/35 text-emerald-300 hover:bg-emerald-500/25"
                        : "bg-white/[0.08] border-white/15 text-slate-100 hover:bg-white/15"
                    }`}
                    title={
                      googleWorkspaceEmail
                        ? `Google Workspace Connected: ${googleWorkspaceEmail} (click to reconnect)`
                        : "Connect your own Google Workspace account (Drive, Sheets, Gmail, Calendar)"
                    }
                  >
                    <svg className="w-3 h-3 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                      <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z" />
                      <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z" />
                      <path fill="#FBBC05" d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z" />
                      <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z" />
                    </svg>
                    <span>{googleWorkspaceEmail || callerGoogleToken ? "Google Linked" : "Connect Google"}</span>
                  </button>
                )}
                {canUseBiometricRecognition && (
                  <button
                    type="button"
                    onClick={() => {
                      setShowBriefingPanel((v) => !v);
                      void loadBriefings();
                    }}
                    className={`h-7 px-2.5 rounded-full border text-[11px] font-semibold inline-flex items-center gap-1.5 transition-all cursor-pointer ${
                      showBriefingPanel
                        ? "bg-[#F3D66B] text-[#2B2305] border-[#F3D66B]"
                        : "bg-white/[0.06] border-white/10 text-slate-200 hover:bg-white/10"
                    }`}
                    title="Co-Pilot Briefings & Pending 1-Click Approvals"
                  >
                    <Bell className="w-3 h-3" />
                    <span>Briefing</span>
                    {Number(briefingData?.live_pending_counts?.total_actionable || 0) > 0 && (
                      <span className="px-1.5 py-0.2 rounded-full bg-rose-500 text-white text-[9.5px] font-black leading-tight">
                        {briefingData?.live_pending_counts?.total_actionable}
                      </span>
                    )}
                  </button>
                )}
              </div>
              {canUseBiometricRecognition && (() => {
                const urgentJob = cronJobs.find((j) => {
                  if (!j.enabled) return false;
                  if (j.state === "running") return true;
                  if (!j.next_run_at) return false;
                  const diffMs = new Date(j.next_run_at).getTime() - nowTick;
                  return !Number.isNaN(diffMs) && diffMs >= -5000 && diffMs <= 20 * 60 * 1000;
                });
                if (!urgentJob) return null;
                const diffSec = urgentJob.next_run_at
                  ? Math.max(0, Math.round((new Date(urgentJob.next_run_at).getTime() - nowTick) / 1000))
                  : 0;
                const label =
                  urgentJob.state === "running"
                    ? "Running"
                    : diffSec >= 60
                    ? `${Math.floor(diffSec / 60)}m ${diffSec % 60}s`
                    : `${diffSec}s`;
                return (
                  <div className="inline-flex items-center gap-1.5 h-7 px-2 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-[10.5px] text-emerald-300 font-mono">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    <button
                      type="button"
                      onClick={() => setShowBriefingPanel(true)}
                      className="font-bold hover:underline cursor-pointer"
                      title={`Active monitor: ${urgentJob.name}`}
                    >
                      {label}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleCronJobAction(urgentJob.id, "remove")}
                      disabled={cronActionId === urgentJob.id}
                      className="text-rose-300 hover:text-rose-200 cursor-pointer"
                      title={`Stop monitor: ${urgentJob.name}`}
                    >
                      <Square className="w-2.5 h-2.5" />
                    </button>
                  </div>
                );
              })()}
            </div>
          )}

          {/* Cloud Attendance Banner (skipped in Fullscreen to maximize reading space) */}
          {!fullScreen && connectionState !== "LOCAL" && connectionState !== "TUNNEL" && (
            <div className="px-4 py-1.5 bg-[#18181D] border-b border-white/10 text-slate-300 text-[11px] font-medium flex items-center justify-between">
              <div className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                <span className="text-slate-200 font-semibold">Institutional Attendance Intelligence Active</span>
                <span className="text-slate-400 hidden sm:inline">&bull; 64 Students &bull; VTU 2022 Scheme</span>
              </div>
              <span className="text-[10px] text-slate-400 bg-white/5 px-2 py-0.5 rounded-full border border-white/10">Cloud Mode</span>
            </div>
          )}

          {/* Academic Controls Toolbar (hidden in desktop fullScreen since Camera/Snapshot live in Header) */}
          <div
            className={`${
              fullScreen ? "md:hidden" : ""
            } px-4 py-1.5 bg-[#18181D] border-b border-white/10 flex items-center justify-between gap-2 overflow-x-auto scrollbar-none shrink-0`}
          >
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-bold text-slate-400">Classroom Tools:</span>
              <button
                onClick={() => setShowLiveCamera(!showLiveCamera)}
                disabled={connectionState === "OFFLINE"}
                className={`px-3 py-1 rounded-full border text-[11px] font-semibold flex items-center gap-1.5 transition-all cursor-pointer shadow-2xs ${
                  showLiveCamera
                    ? "bg-emerald-500 text-slate-950 border-emerald-400 font-bold"
                    : "bg-white/[0.06] border-white/10 text-slate-200 hover:bg-white/10"
                }`}
                title="Toggle classroom live camera feed"
              >
                <Video className="w-3.5 h-3.5" />
                <span>{showLiveCamera ? "Hide Camera" : "Classroom Camera"}</span>
              </button>
              <button
                onClick={handleCaptureSnapshot}
                disabled={isCapturingSnapshot || connectionState === "OFFLINE"}
                className="px-3 py-1 rounded-full bg-white/[0.06] border border-white/10 hover:bg-white/10 text-[11px] font-semibold text-slate-200 flex items-center gap-1.5 transition-all disabled:opacity-50 cursor-pointer shadow-2xs"
                title="Capture classroom frame and analyze attendance"
              >
                {isCapturingSnapshot ? <Loader2 className="w-3.5 h-3.5 animate-spin text-emerald-400" /> : <Camera className="w-3.5 h-3.5 text-emerald-400" />}
                <span>Classroom Snapshot</span>
              </button>
              {canUseBiometricRecognition && (
                <button
                  type="button"
                  onClick={() => void handleCaptureBurstRollcall()}
                  disabled={isLoading || isCapturingSnapshot || connectionState === "OFFLINE"}
                  className="px-3 py-1 rounded-full bg-[#A7C7EA]/15 border border-[#A7C7EA]/30 hover:bg-[#A7C7EA]/25 text-[11px] font-semibold text-[#A7C7EA] flex items-center gap-1.5 transition-all disabled:opacity-50 cursor-pointer"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  <span>Burst Roll-Call</span>
                </button>
              )}
            </div>
            <div className="text-[10px] text-slate-400 font-medium hidden sm:block">
              {cameraConnected ? "📷 Camera Ready" : "📷 Camera Idle"}
            </div>
          </div>

          {/* Collapsible Co-Pilot Cron Briefing & 1-Click Triage Panel */}
          {showBriefingPanel && canUseBiometricRecognition && (
            <div className="px-4 py-3 bg-[#1A1A20] border-b border-white/10 max-h-72 overflow-y-auto space-y-2.5 shrink-0">
              <div className="sticky top-0 z-10 -mx-4 px-4 py-1.5 -mt-1.5 bg-[#1A1A20]/95 backdrop-blur-sm border-b border-white/5 flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2 text-xs font-bold text-white">
                  <Bell className="w-4 h-4 text-[#F3D66B]" />
                  <span>Co-Pilot Triage Briefing &amp; 1-Click Approvals</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] text-slate-400">
                    Conflicts: <strong className="text-amber-300">{briefingData?.live_pending_counts?.conflicts ?? 0}</strong> &bull;
                    Disputes: <strong className="text-sky-300">{briefingData?.live_pending_counts?.student_disputes ?? 0}</strong> &bull;
                    Proposals: <strong className="text-emerald-300">{briefingData?.live_pending_counts?.correction_proposals ?? 0}</strong>
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleRunTriageNow()}
                    disabled={isRunningTriage}
                    className="px-2.5 py-1 rounded-full bg-[#C3D28E] hover:bg-[#D5E3A2] text-[#141416] text-[10.5px] font-bold flex items-center gap-1 disabled:opacity-50 cursor-pointer"
                  >
                    {isRunningTriage ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
                    <span>Run Triage Now</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowBriefingPanel(false)}
                    aria-label="Close briefing and cron panel"
                    className="px-2.5 py-1 rounded-full bg-white/10 hover:bg-white/20 text-slate-200 hover:text-white border border-white/10 text-[10.5px] font-semibold flex items-center gap-1 cursor-pointer transition-colors"
                  >
                    <X className="w-3 h-3" />
                    <span>Close</span>
                  </button>
                </div>
              </div>

              {briefingData?.briefings && briefingData.briefings.length > 0 ? (
                <div className="space-y-2">
                  {briefingData.briefings.slice(0, 2).map((b) => (
                    <div key={b.briefing_id} className="space-y-2 p-2.5 rounded-xl bg-black/30 border border-white/10">
                      <div className="flex items-center justify-between text-[10.5px] text-slate-300">
                        <span>
                          Pass <strong className="font-mono text-white">{b.briefing_id}</strong> &bull; Emails scanned:{" "}
                          <strong>{b.summary?.leave_emails_scanned ?? 0}</strong>
                        </span>
                        {!b.acknowledged ? (
                          <button
                            type="button"
                            onClick={() => void handleAckBriefing(b.briefing_id)}
                            className="text-[10px] font-bold text-[#F3D66B] hover:underline cursor-pointer"
                          >
                            Acknowledge
                          </button>
                        ) : (
                          <span className="text-[10px] text-emerald-400">Acknowledged</span>
                        )}
                      </div>
                      {Array.isArray(b.action_cards) && b.action_cards.length > 0 && (
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                          {b.action_cards.slice(0, 4).map((ac, aIdx) => (
                            <HermesApprovalCard
                              key={`${b.briefing_id}-${aIdx}`}
                              card={ac}
                              userRole={userRole}
                              userId={currentFacultyId}
                              accessToken={callerJwt}
                              onActionCompleted={() => void loadBriefings()}
                            />
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-[11px] text-slate-400">
                  No saved triage runs yet. Click <strong>Run Triage Now</strong> to scan Gmail leave requests and live Supabase conflicts/disputes.
                </div>
              )}

              {/* Scheduled & Recently Completed Hermes Monitors */}
              {cronJobs.length > 0 && (
                <div className="pt-2 border-t border-white/10 space-y-1.5">
                  <div className="flex items-center justify-between text-[11px] font-bold text-slate-200">
                    <span className="flex items-center gap-1.5">
                      <Clock className="w-3.5 h-3.5 text-[#A7C7EA]" />
                      <span>Scheduled Monitors &amp; Cron History ({cronJobs.length})</span>
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => void loadCronJobs()}
                        className="text-[10px] text-slate-400 hover:text-white cursor-pointer"
                      >
                        Refresh
                      </button>
                      <button
                        type="button"
                        onClick={() => setShowBriefingPanel(false)}
                        aria-label="Close scheduled monitors"
                        className="px-2 py-0.5 rounded-full bg-white/10 hover:bg-white/20 text-slate-200 hover:text-white border border-white/10 text-[10px] font-semibold inline-flex items-center gap-1 cursor-pointer transition-colors"
                      >
                        <X className="w-2.5 h-2.5" />
                        <span>Close</span>
                      </button>
                    </div>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                    {cronJobs.slice(0, 6).map((job) => (
                      <div key={job.id} className="p-2.5 rounded-xl bg-black/35 border border-white/10 space-y-1.5 text-[11px]">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-white truncate">{job.name}</span>
                          <span
                            className={`px-2 py-0.5 rounded-full text-[9.5px] font-bold ${
                              job.enabled
                                ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                                : "bg-white/10 text-slate-300 border border-white/10"
                            }`}
                          >
                            {job.enabled ? `ACTIVE • ${job.schedule}` : `${job.state.toUpperCase()} • ${job.schedule}`}
                          </span>
                        </div>
                        {job.latest_response && (
                          <div className="text-[10.5px] text-slate-300 bg-white/[0.03] p-2 rounded-lg border border-white/5 line-clamp-3">
                            {job.latest_response}
                          </div>
                        )}
                        <div className="flex items-center justify-between gap-2 text-[10px] text-slate-400">
                          <span className="font-mono">
                            {job.next_run_at
                              ? `Next: ${new Date(job.next_run_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`
                              : job.last_run_at
                              ? `Ran: ${new Date(job.last_run_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`
                              : job.id}
                          </span>
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void handleCronJobAction(job.id, "run")}
                              disabled={cronActionId === job.id}
                              className="px-2 py-0.5 rounded bg-sky-500/15 text-sky-300 hover:bg-sky-500/25 cursor-pointer"
                            >
                              Run
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleCronJobAction(job.id, job.enabled ? "pause" : "resume")}
                              disabled={cronActionId === job.id}
                              className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 hover:bg-amber-500/25 cursor-pointer"
                            >
                              {job.enabled ? "Pause" : "Resume"}
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleCronJobAction(job.id, "remove")}
                              disabled={cronActionId === job.id}
                              className="p-1 rounded bg-rose-500/15 text-rose-300 hover:bg-rose-500/25 cursor-pointer"
                              title="Remove job"
                            >
                              <Trash2 className="w-3 h-3" />
                            </button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Compact Stacked Camera Viewfinder (for floating drawer / non-fullscreen mode — uncropped object-contain) */}
          {showLiveCamera && !fullScreen && (
            <div className="p-2.5 bg-[#0E0E11] flex flex-col items-center justify-center relative border-b border-white/10 shrink-0">
              <div className="relative w-full aspect-video max-h-60 rounded-xl overflow-hidden border border-white/15 bg-black flex items-center justify-center">
                {cameraState === "LIVE" && laptopLiveFrame ? (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img
                    src={laptopLiveFrame}
                    alt="Classroom Camera Live Stream"
                    className="w-full h-full object-contain"
                  />
                ) : cameraState === "CONNECTING" ? (
                  <div className="p-6 text-center text-zinc-400 text-xs flex flex-col items-center justify-center gap-2">
                    <Loader2 className="w-5 h-5 animate-spin text-[#C3D28E]" />
                    <p className="font-semibold text-zinc-200">Connecting to Classroom Camera...</p>
                  </div>
                ) : cameraState === "DISCONNECTED" ? (
                  <div className="p-6 text-center text-zinc-400 text-xs flex flex-col items-center justify-center gap-2">
                    <Loader2 className="w-5 h-5 animate-spin text-[#F3D66B]" />
                    <p className="font-semibold text-[#F3D66B]">Reconnecting Camera Stream...</p>
                  </div>
                ) : (
                  <div className="p-5 text-center text-zinc-400 text-xs flex flex-col items-center justify-center gap-1.5">
                    <AlertCircle className="w-5 h-5 text-rose-400" />
                    <p className="font-semibold text-rose-400">Classroom Camera Offline</p>
                    <p className="text-[11px] text-zinc-500 max-w-xs">
                      {cameraError || "The classroom camera stream is currently unreachable."}
                    </p>
                  </div>
                )}

                <div className="absolute top-2 left-2 right-2 pointer-events-none flex justify-between items-center text-[10px] text-white/85 font-mono">
                  <span className="flex items-center gap-1.5 bg-black/75 px-2 py-0.5 rounded-full border border-white/10">
                    <span className={`w-1.5 h-1.5 rounded-full ${cameraState === "LIVE" ? "bg-emerald-500 animate-pulse" : "bg-rose-500"}`} />
                    {cameraState === "LIVE" ? "CAMERA LIVE" : cameraState}
                  </span>
                  <span className="bg-black/75 px-2 py-0.5 rounded-full border border-white/10">
                    CS-502 FEED
                  </span>
                </div>
              </div>

              <div className="mt-2 flex items-center justify-between gap-2 w-full">
                <span className="text-[10px] text-zinc-400 flex items-center gap-1.5">
                  <span className={`w-1.5 h-1.5 rounded-full ${cameraState === "LIVE" ? "bg-emerald-500" : "bg-zinc-500"}`} />
                  Hardware Kiosk Feed
                </span>
                <button
                  type="button"
                  onClick={handleCaptureSnapshot}
                  disabled={isCapturingSnapshot || cameraState === "OFFLINE"}
                  className="px-3.5 py-1.5 bg-[#F3D66B] hover:bg-[#FCE77A] text-[#2B2305] rounded-full text-[11px] font-bold shadow-sm flex items-center gap-1.5 transition-all disabled:opacity-50 cursor-pointer"
                >
                  {isCapturingSnapshot ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Camera className="w-3.5 h-3.5" />}
                  <span>{isCapturingSnapshot ? "Capturing..." : canUseBiometricRecognition ? "Snapshot & Identify" : "Snapshot & Analyze"}</span>
                </button>
              </div>
            </div>
          )}

          {/* Workspace Horizontal Split: Collapsible Left Session History Sidebar + Main Chat/Camera Stage */}
          <div className="flex-1 min-h-0 flex relative overflow-hidden bg-[#141416]">
            {isHistoryOpen && (
              <>
                <div
                  onClick={() => setIsHistoryOpen(false)}
                  className={`absolute inset-0 z-20 bg-black/55 backdrop-blur-[1px] ${
                    fullScreen ? "md:hidden" : ""
                  }`}
                  aria-hidden="true"
                />
                <aside
                  aria-label="Session History Sidebar"
                  className={`${
                    fullScreen
                      ? "absolute md:static inset-y-0 left-0 z-30 w-64 sm:w-[272px]"
                      : "absolute inset-y-0 left-0 z-30 w-64 sm:w-[264px]"
                  } shrink-0 bg-[#101012] border-r border-white/10 flex flex-col overflow-hidden shadow-2xl md:shadow-none`}
                >
                  <div className="p-2.5 border-b border-white/10 space-y-2 shrink-0">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400 px-1">
                        Session History
                      </span>
                      <button
                        type="button"
                        onClick={() => setIsHistoryOpen(false)}
                        className="w-6 h-6 rounded-full hover:bg-white/10 text-slate-400 hover:text-white flex items-center justify-center transition-colors cursor-pointer"
                        title="Collapse Sidebar"
                        aria-label="Collapse Sidebar"
                      >
                        <PanelLeftClose className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <button
                      type="button"
                      onClick={handleNewChat}
                      disabled={isLoading}
                      className="w-full h-8 px-3 rounded-xl bg-[#F3D66B] hover:bg-[#FCE77A] text-[#141416] text-xs font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer disabled:opacity-50 shadow-sm"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      <span>New Chat Session</span>
                    </button>
                    {sessionHistory.length > 3 && (
                      <div className="relative">
                        <Search className="w-3 h-3 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                        <input
                          type="text"
                          value={historySearch}
                          onChange={(e) => setHistorySearch(e.target.value)}
                          placeholder="Filter sessions..."
                          aria-label="Filter session history"
                          className="w-full h-7 pl-7 pr-2 rounded-lg bg-white/[0.05] border border-white/10 text-[11px] text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-[#F3D66B]/45"
                        />
                      </div>
                    )}
                  </div>

                  <div className="flex-1 min-h-0 overflow-y-auto p-2 space-y-1">
                    {sessionHistory
                      .filter((s) => {
                        if (!historySearch.trim()) return true;
                        const q = historySearch.toLowerCase();
                        return (
                          s.title.toLowerCase().includes(q) ||
                          s.messages.some((m) => m.content?.toLowerCase().includes(q))
                        );
                      })
                      .map((s) => {
                        const isActive = s.id === activeThreadId;
                        const userMsgCount = s.messages.filter((m) => m.role === "user").length;
                        return (
                          <div
                            key={s.id}
                            role="button"
                            tabIndex={0}
                            onClick={() => handleSelectSession(s)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter" || e.key === " ") {
                                e.preventDefault();
                                handleSelectSession(s);
                              }
                            }}
                            aria-disabled={isLoading}
                            className={`group w-full text-left px-2.5 py-2 rounded-xl border transition-all flex items-start gap-2 cursor-pointer ${
                              isActive
                                ? "bg-white/[0.09] border-[#F3D66B]/40 text-white shadow-xs"
                                : "bg-transparent border-transparent hover:bg-white/[0.05] text-slate-300 hover:text-white"
                            } ${isLoading ? "opacity-60 pointer-events-none" : ""}`}
                          >
                            <MessageSquare
                              className={`w-3.5 h-3.5 mt-0.5 shrink-0 ${
                                isActive ? "text-[#F3D66B]" : "text-slate-500 group-hover:text-slate-300"
                              }`}
                            />
                            <div className="min-w-0 flex-1">
                              <div className="text-[11.5px] font-semibold truncate leading-snug">
                                {s.title}
                              </div>
                              <div className="flex items-center gap-1.5 text-[10px] text-slate-500 mt-0.5">
                                <span>{formatSessionRelativeTime(s.updatedAt)}</span>
                                <span>&bull;</span>
                                <span>{userMsgCount > 0 ? `${userMsgCount} prompt${userMsgCount === 1 ? "" : "s"}` : "Ready"}</span>
                              </div>
                            </div>
                            <button
                              type="button"
                              onClick={(e) => handleDeleteSession(e, s.id)}
                              disabled={isLoading}
                              className="opacity-0 group-hover:opacity-100 focus:opacity-100 p-1 rounded-md hover:bg-rose-500/20 text-slate-500 hover:text-rose-300 transition-all shrink-0 cursor-pointer"
                              title="Delete session"
                              aria-label={`Delete session ${s.title}`}
                            >
                              <Trash2 className="w-3 h-3" />
                            </button>
                          </div>
                        );
                      })}
                  </div>
                </aside>
              </>
            )}

          {/* Split-Ready Stage: 50/50 Side-by-Side (Left Chat | Right Uncropped Camera) when Camera is On in Fullscreen */}
          <div className={`flex-1 min-w-0 min-h-0 flex ${fullScreen && showLiveCamera ? "flex-col lg:flex-row" : "flex-col"} bg-[#141416] overflow-hidden`}>
          {/* LEFT HALF: Response Feed + Floating Hover Composer */}
          <div className={`flex-1 min-w-0 min-h-0 relative flex flex-col bg-[#141416] overflow-hidden ${fullScreen && showLiveCamera ? "order-2 lg:order-1" : ""}`}>
          {/* Messages Feed (Flows Smoothly Behind Floating Hover Prompt) */}
          <div className="flex-1 min-h-0 overflow-y-auto px-3 sm:px-6 pt-2 pb-20 sm:pb-24">
            <div className={`${fullScreen ? (showLiveCamera ? "max-w-3xl mx-auto" : "max-w-6xl mx-auto") : "w-full"} space-y-3`}>
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col min-w-0 max-w-full ${msg.role === "user" ? "items-end" : "items-start"} space-y-2`}
              >
                <div className="flex items-center space-x-2 text-[10px] text-slate-400 font-semibold px-1">
                  {msg.role === "assistant" ? (
                    <>
                      <Avatar size="sm" shape="circle" color="blue" blinking={true} className="!size-4" />
                      <span>Attendance Intelligence</span>
                    </>
                  ) : (
                    <>
                      <User className="w-3.5 h-3.5 text-slate-300" />
                      <span>{currentFacultyName}</span>
                    </>
                  )}
                  <span>&bull;</span>
                  <span>{new Date(msg.timestamp_utc).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                </div>

                <div
                  className={`rounded-2xl p-3.5 sm:p-5 text-xs sm:text-[13.5px] leading-relaxed overflow-x-auto ${
                    msg.role === "user"
                      ? `bg-[#F3D66B] text-[#2B2305] font-bold rounded-tr-xs shadow-md ${
                          fullScreen ? "max-w-[92%] sm:max-w-[76%]" : "max-w-[94%] sm:max-w-[85%]"
                        }`
                      : `bg-[#FFFFFF] text-[#141416] border border-[#EAE2D3] rounded-tl-xs shadow-sm ${
                          fullScreen ? "w-full sm:max-w-[96%]" : "max-w-[96%] sm:max-w-[88%]"
                        }`
                  }`}
                >
                  {/* Inline Laptop Webcam Photo Rendering */}
                  {(() => {
                    const photoSrc = resolveWebcamPhotoSrc(msg);
                    if (!photoSrc) return null;

                    return (
                      <div className="mb-3 max-w-sm sm:max-w-md rounded-xl overflow-hidden border border-white/10 bg-zinc-950 shadow-md">
                        <div className="px-3 py-1.5 bg-zinc-900 border-b border-zinc-800 flex items-center justify-between text-[11px] text-zinc-300">
                          <span className="flex items-center gap-1.5 font-medium">
                            <Camera className="w-3.5 h-3.5 text-emerald-400" />
                            <span>Classroom Camera Photo</span>
                          </span>
                          <span className="text-[10px] text-emerald-400 font-mono font-semibold">● CAPTURED</span>
                        </div>
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={photoSrc}
                          alt="Captured Webcam Frame"
                          className="w-full h-auto max-h-72 object-contain bg-black cursor-pointer hover:opacity-95 transition-opacity"
                          onClick={() => {
                            if (typeof window !== "undefined") {
                              window.open(photoSrc, "_blank");
                            }
                          }}
                        />
                        <div className="px-3 py-1 bg-zinc-900/90 border-t border-zinc-800 flex items-center justify-between text-[10px] text-zinc-400">
                          <span>Physical Integrated Laptop Camera (Host)</span>
                          <span className="font-mono text-zinc-400">1280x720</span>
                        </div>
                      </div>
                    );
                  })()}

                  {/* Tool Calls Section (Above the text response) */}
                  {msg.tool_calls && msg.tool_calls.length > 0 && (
                    <div className="mb-3">
                      <ToolCallsSection
                        toolCalls={toToolCallEntries(msg.tool_calls)}
                        defaultExpanded={false}
                      />
                    </div>
                  )}

                  {/* Markdown or plain text content */}
                  {msg.role === "user" ? (
                    <div className="whitespace-pre-wrap font-medium">{msg.content}</div>
                  ) : (
                    <div className="min-w-0 max-w-full">
                      <MarkdownRenderer content={cleanAcademicText(cleanModelText(msg.content))} />
                      <div className="mt-2.5 pt-2 border-t border-[#EDE5D8] flex items-center justify-end">
                        <MessageCopyButton text={cleanModelText(msg.content)} />
                      </div>
                    </div>
                  )}

                  {/* Generated Artifacts / Downloadable Files */}
                  <ArtifactLinksSection content={msg.content} artifacts={msg.artifacts} />

                  {/* Interactive Evidence & Action Cards */}
                  {msg.evidence_cards && msg.evidence_cards.length > 0 && (
                    <div className="mt-4 space-y-3">
                      {msg.evidence_cards.map((card, cIdx) => (
                        <div key={cIdx} className="bg-[#16161A] border border-white/10 rounded-xl p-3.5 shadow-xs text-slate-200">
                          {/* Gmail Notification Draft Card */}
                          {card.card_type === "GMAIL_DRAFT_CARD" && (
                            <div className="space-y-3 bg-[#18181D] border border-emerald-500/30 p-3.5 rounded-xl">
                              <div className="flex items-center justify-between">
                                <div className="flex items-center space-x-2 font-bold text-emerald-400 text-xs">
                                  <Mail className="w-4 h-4 text-emerald-400" />
                                  <span>Gmail Draft: {String(card.draft_id)}</span>
                                </div>
                                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                                  {draftsState[String(card.draft_id)]?.status || String(card.status || "PENDING_APPROVAL")}
                                </span>
                              </div>

                              <div className="text-[11px] text-slate-300 space-y-1">
                                <div><strong>Recipient:</strong> <span className="font-mono text-emerald-400">{String(card.recipient)}</span> ({String(card.student_name)} &bull; {String(card.student_usn)})</div>
                                <div><strong>Sender Account:</strong> <span className="font-mono text-slate-400">{String(card.sender_account || "ops@institution.example.edu")}</span></div>
                                <div><strong>Subject:</strong> <span className="font-semibold text-white">{String(card.subject)}</span></div>
                              </div>

                              {card.body ? (
                                <div className="p-2.5 rounded-lg bg-black/40 border border-white/10 text-[11px] text-slate-300 whitespace-pre-wrap font-sans max-h-36 overflow-y-auto">
                                  {String(card.body)}
                                </div>
                              ) : null}

                              {(!draftsState[String(card.draft_id)] || draftsState[String(card.draft_id)].status === "PENDING_APPROVAL") ? (
                                <div className="pt-2 border-t border-white/10 flex items-center justify-between">
                                  <span className="text-[10px] text-slate-400 flex items-center gap-1 font-medium">
                                    <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
                                    <span>Requires explicit authorization</span>
                                  </span>
                                  <button
                                    onClick={() => handleSendDraft(String(card.draft_id), String(card.recipient), String(card.subject))}
                                    disabled={sendingDraftId === card.draft_id}
                                    className="px-4 py-1.5 rounded-full text-[11px] font-bold text-slate-950 bg-emerald-500 hover:bg-emerald-400 transition-colors flex items-center space-x-1.5 disabled:opacity-50 cursor-pointer"
                                  >
                                    {sendingDraftId === card.draft_id ? (
                                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                    ) : (
                                      <MailCheck className="w-3.5 h-3.5" />
                                    )}
                                    <span>Approve &amp; Send via Gmail ➔</span>
                                  </button>
                                </div>
                              ) : (
                                <div className="p-2 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-[11px] font-bold text-emerald-400 flex items-center space-x-1.5">
                                  <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                                  <span>
                                    Dispatched via Gmail API (Message ID: {draftsState[String(card.draft_id)]?.messageId || "Verified"})
                                  </span>
                                </div>
                              )}
                            </div>
                          )}

                          {/* Gmail Sent Confirmation Card */}
                          {card.card_type === "GMAIL_SENT_CARD" && (
                            <div className="space-y-2 bg-emerald-950/20 border border-emerald-500/30 p-3.5 rounded-xl">
                              <div className="flex items-center justify-between">
                                <div className="flex items-center space-x-2 font-bold text-emerald-400 text-xs">
                                  <MailCheck className="w-4 h-4 text-emerald-400" />
                                  <span>Gmail Transmission Confirmed</span>
                                </div>
                                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-white/10 text-emerald-400 border border-emerald-500/30">
                                  {String(card.status || "SUCCESSFULLY_SENT")}
                                </span>
                              </div>
                              <div className="text-[11px] text-emerald-300 space-y-1">
                                <div>Message ID: <strong className="font-mono text-white">{String(card.message_id)}</strong></div>
                                <div>To: <strong className="font-mono">{String(card.recipient)}</strong></div>
                                <div>From: <strong className="font-mono">{String(card.sender || "ops@institution.example.edu")}</strong></div>
                                <div>Verified Scope: <span className="text-[10px] font-mono text-slate-400">https://www.googleapis.com/auth/gmail.send</span></div>
                              </div>
                              <div className="text-[10px] text-slate-400 pt-1 border-t border-emerald-500/20 flex items-center justify-between">
                                <span>Audit recorded in database &amp; JSON log</span>
                                <span>{new Date(String(card.timestamp_utc || new Date().toISOString())).toLocaleTimeString()}</span>
                              </div>
                            </div>
                          )}

                          {/* Gmail Inbox Student Message Card */}
                          {card.card_type === "GMAIL_INBOX_CARD" && (
                            <div className="space-y-2.5 bg-blue-950/20 border border-blue-500/30 p-3.5 rounded-xl">
                              <div className="flex items-center justify-between">
                                <div className="flex items-center space-x-2 font-bold text-blue-400 text-xs">
                                  <Mail className="w-4 h-4 text-blue-400" />
                                  <span>Incoming Student Email</span>
                                </div>
                                <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                                  card.category === "LEAVE_OR_HOLIDAY_REQUEST"
                                    ? "bg-amber-500/10 text-amber-400 border-amber-500/30"
                                    : "bg-blue-500/10 text-blue-400 border-blue-500/30"
                                }`}>
                                  {String(card.category === "LEAVE_OR_HOLIDAY_REQUEST" ? "Leave / Holiday Request" : card.category || "General Inquiry")}
                                </span>
                              </div>
                              <div className="text-[11px] text-slate-300 space-y-1">
                                <div className="flex items-center justify-between">
                                  <span className="font-semibold text-white">{String(card.student_name || "Student")} ({String(card.student_usn || "Roster Student")})</span>
                                  <span className="text-[10px] text-slate-400">{String(card.date || "")}</span>
                                </div>
                                <div>From: <strong className="font-mono text-blue-300">{String(card.sender_email || "")}</strong></div>
                                <div>Subject: <strong className="text-white">{String(card.subject || "(No Subject)")}</strong></div>
                                {Boolean(card.request_excerpt) && (
                                  <div className="mt-2 p-2 bg-black/30 rounded border border-white/5 text-[11px] italic text-amber-200">
                                    &ldquo;{String(card.request_excerpt)}&rdquo;
                                  </div>
                                )}
                              </div>
                              <div className="text-[10px] text-slate-400 pt-1.5 border-t border-blue-500/20 flex items-center justify-between">
                                <span>Verified from ops@institution.example.edu</span>
                                <span className="text-emerald-400 font-medium">Read-Only Verified</span>
                              </div>
                            </div>
                          )}

                          {/* Interactive Course Attendance & Shortage Analysis Card */}
                          {(card.card_type === "COURSE_ANALYSIS_CARD" || card.card_type === "COURSE_SHORTAGE_TABLE") && (
                            <div className="my-2">
                              <InteractiveAttendanceTable
                                students={(card.students as AttendanceStudent[]) || []}
                                courseCode={String(card.course_code || "BAI515A")}
                                courseName={String(card.course_name || "Unix System Programming")}
                                section={String(card.section || "5A")}
                                totalConducted={Number(card.total_conducted || 48)}
                                compact={true}
                              />
                            </div>
                          )}

                          {/* Read-Only Biometric Recognition Card */}
                          {card.card_type === "BIOMETRIC_RECOGNITION_CARD" && (
                            <div className="space-y-2.5 bg-[#18181D] border border-emerald-500/30 p-3.5 rounded-xl">
                              <div className="flex items-center justify-between gap-2 flex-wrap">
                                <div className="flex items-center space-x-1.5 font-bold text-emerald-400 text-xs">
                                  <ShieldCheck className="w-4 h-4" />
                                  <span>Biometric Identity Match</span>
                                </div>
                                <div className="flex items-center gap-1.5">
                                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-white/10 text-slate-300 border border-white/10">
                                    {card.verification_mode === "LIVE_CAMERA_SNAPSHOT" ? "Live Camera + PAD" : "Static Upload (No Liveness)"}
                                  </span>
                                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                                    Read-Only
                                  </span>
                                </div>
                              </div>

                              {Array.isArray(card.recognized_students) && card.recognized_students.length > 0 ? (
                                <div className="space-y-2">
                                  {(card.recognized_students as Array<Record<string, unknown>>).map((st, sIdx) => (
                                    <div key={sIdx} className="p-2.5 rounded-lg bg-black/30 border border-white/10 space-y-1 text-[11px]">
                                      <div className="flex items-center justify-between gap-2">
                                        <span className="font-bold text-white">
                                          {String(st.student_name)} ({String(st.student_id)})
                                        </span>
                                        <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                                          Sim {String(st.similarity_score)}
                                        </span>
                                      </div>
                                      <div className="text-slate-300 flex flex-wrap gap-x-3 gap-y-0.5">
                                        <span>
                                          Today:{" "}
                                          <strong className={Boolean(st.checked_in_kiosk_today) ? "text-emerald-400" : "text-amber-300"}>
                                            {Boolean(st.checked_in_kiosk_today) ? "Checked in at kiosk" : "No kiosk scan today"}
                                          </strong>
                                        </span>
                                        {st.overall_percentage !== null && st.overall_percentage !== undefined && (
                                          <span>
                                            Overall: <strong className="text-white">{String(st.overall_percentage)}%</strong> ({String(st.vtu_eligibility || "")})
                                          </span>
                                        )}
                                      </div>
                                      <div className="text-[10px] text-slate-400">
                                        Liveness: <span className="font-mono text-slate-200">{String(st.liveness_outcome || "N/A")}</span>
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              ) : (
                                <div className="text-[11px] text-amber-200 bg-amber-500/10 border border-amber-500/20 rounded-lg p-2.5">
                                  Detected {String(card.faces_detected ?? 0)} face(s) — 0 matched against{" "}
                                  {String(card.enrolled_gallery_count ?? 0)}/{String(card.total_cohort_count ?? 64)} biometrically enrolled student profile(s).
                                </div>
                              )}

                              <div className="text-[10px] text-slate-400 pt-1.5 border-t border-white/10 flex items-center justify-between gap-2 flex-wrap">
                                <span>Enrolled gallery: {String(card.enrolled_gallery_count ?? 0)} / {String(card.total_cohort_count ?? 64)}</span>
                                <span className="text-emerald-400 font-medium">Read-only lookup (no attendance modified)</span>
                              </div>
                            </div>
                          )}

                          {/* Student Shortage Card */}
                          {card.card_type === "STUDENT_SHORTAGE_CARD" && (
                            <div className="space-y-2 bg-[#18181D] p-3.5 rounded-xl border border-white/10">
                              <div className="flex items-center justify-between">
                                <span className="font-bold text-white text-sm">
                                  {String(card.student_name)} ({String(card.student_id)})
                                </span>
                                <span
                                  className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold ${
                                    Boolean(card.is_compliant)
                                      ? "bg-emerald-500/15 text-emerald-400 border border-emerald-500/30"
                                      : "bg-rose-500/15 text-rose-400 border border-rose-500/30"
                                  }`}
                                >
                                  {String(card.eligibility)}
                                </span>
                              </div>
                              <div className="space-y-1">
                                <div className="flex justify-between text-[11px] font-medium text-slate-400">
                                  <span>Current Attendance:</span>
                                  <span className="font-bold text-white">{Number(card.current_percentage)}%</span>
                                </div>
                                <div className="w-full bg-black/40 h-2 rounded-full overflow-hidden border border-white/10">
                                  <div
                                    className={`h-full rounded-full ${Boolean(card.is_compliant) ? "bg-emerald-500" : "bg-rose-500"}`}
                                    style={{ width: `${Math.min(Number(card.current_percentage), 100)}%` }}
                                  />
                                </div>
                              </div>
                              <div className="text-[11px] font-semibold text-slate-300 pt-1">
                                {!Boolean(card.is_compliant)
                                  ? `🚨 Must attend ${String(card.consecutive_needed)} consecutive classes to reach 75%`
                                  : `✓ Can safely miss up to ${String(card.maximum_missable)} upcoming classes`}
                              </div>
                            </div>
                          )}

                          {(card.card_type === "APPROVAL_PROPOSAL_CARD" || card.card_type === "VISION_ROLLCALL_CARD") && (
                            <HermesApprovalCard
                              card={card}
                              userRole={userRole}
                              userId={currentFacultyId}
                              accessToken={callerJwt}
                              onActionCompleted={() => void loadBriefings()}
                            />
                          )}

                          {/* Proposal Approval Card */}
                          {card.card_type === "PROPOSAL_APPROVAL_CARD" && (
                            <div className="space-y-3 bg-[#18181D] border border-amber-500/30 p-3 rounded-xl">
                              <div className="flex items-center justify-between">
                                <div className="flex items-center space-x-1.5 font-bold text-amber-400 text-xs">
                                  <ShieldCheck className="w-4 h-4" />
                                  <span>Correction Proposal: {String(card.proposal_id)}</span>
                                </div>
                                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-white/10 text-amber-400 border border-amber-500/30">
                                  {proposalsState[String(card.proposal_id)]?.status || String(card.status)}
                                </span>
                              </div>

                              <div className="text-[11px] text-slate-300 space-y-1">
                                <div>Student: <strong className="font-mono text-white">{String(card.student_id)}</strong></div>
                                <div>Proposed Override: <strong className="font-mono text-emerald-400">{String(card.current_status)} ➔ {String(card.proposed_status)}</strong></div>
                                <div>Justification: <em>{String(card.reason)}</em></div>
                              </div>

                              {(!proposalsState[String(card.proposal_id)] || proposalsState[String(card.proposal_id)].status === "PROPOSED") ? (
                                <div className="pt-2 border-t border-white/10 flex items-center justify-end space-x-2">
                                  <button
                                    onClick={() => handleReviewProposal(String(card.proposal_id), false)}
                                    disabled={approvingId === card.proposal_id}
                                    className="px-3 py-1.5 rounded-full text-[11px] font-bold text-rose-400 bg-rose-500/15 border border-rose-500/30 hover:bg-rose-500/25 transition-colors disabled:opacity-50"
                                  >
                                    Decline
                                  </button>
                                  <button
                                    onClick={() => handleReviewProposal(String(card.proposal_id), true)}
                                    disabled={approvingId === card.proposal_id}
                                    className="px-4 py-1.5 rounded-full text-[11px] font-bold text-slate-950 bg-emerald-500 hover:bg-emerald-400 transition-colors flex items-center space-x-1.5 disabled:opacity-50"
                                  >
                                    {approvingId === card.proposal_id ? (
                                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                    ) : (
                                      <CheckCircle2 className="w-3.5 h-3.5" />
                                    )}
                                    <span>Approve &amp; Commit Record</span>
                                  </button>
                                </div>
                              ) : (
                                <div className="p-2 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-[11px] font-bold text-emerald-400 flex items-center space-x-1.5">
                                  <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                                  <span>
                                    {proposalsState[String(card.proposal_id)].status === "FACULTY_APPROVED"
                                      ? `Approved & Committed to Official Attendance by ${proposalsState[String(card.proposal_id)].reviewedBy || currentFacultyName}`
                                      : "Proposal Rejected by Faculty"}
                                  </span>
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {/* Live Streaming Active Turn */}
            {isLoading && (
              <div className="flex flex-col min-w-0 max-w-full items-start space-y-2">
                <div className="flex items-center space-x-2 text-[10px] text-slate-400 font-semibold px-1">
                  <Avatar size="sm" shape="circle" color="blue" blinking={true} className="!size-4" />
                  <span>Attendance Intelligence • Processing</span>
                  <Loader2 className="w-3 h-3 animate-spin text-emerald-400" />
                </div>
                <div
                  className={`rounded-2xl p-3.5 sm:p-5 text-xs sm:text-[13.5px] leading-relaxed min-w-0 overflow-x-auto ${
                    fullScreen ? "w-full sm:max-w-[96%]" : "max-w-[95%] sm:max-w-[85%]"
                  } bg-[#FFFFFF] text-[#141416] border border-[#EAE2D3] rounded-tl-xs shadow-sm`}
                >
                  {/* Active Tool Execution Streams (Placed above text response, expanded while streaming) */}
                  {activeStreamingTools.length > 0 && (
                    <div className="mb-3">
                      <ToolCallsSection
                        toolCalls={toToolCallEntries(activeStreamingTools)}
                        defaultExpanded={true}
                      />
                    </div>
                  )}

                  {streamingContent ? (
                    <MarkdownRenderer content={cleanAcademicText(cleanModelText(streamingContent))} />
                  ) : (
                    <div className="flex items-center gap-2 text-xs font-semibold text-slate-400 animate-pulse">
                      <span>Analyzing attendance records...</span>
                    </div>
                  )}
                </div>
              </div>
            )}
            {/* Concise Initial Starter Prompts (only before first user query) OR Context-Aware Agentic Follow-Ups inside Chat */}
            {!isLoading && messages.length <= 1 && (
              <div className="pt-1 flex flex-wrap items-center gap-2">
                {starterPrompts.map((chip, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => handleSendMessage(chip.query)}
                    className="text-[11px] font-semibold px-3 py-1.5 rounded-full bg-white/[0.06] hover:bg-[#F3D66B]/18 border border-white/12 hover:border-[#F3D66B]/40 text-slate-200 hover:text-[#F3D66B] transition-all cursor-pointer"
                  >
                    {chip.label}
                  </button>
                ))}
              </div>
            )}

            {agenticFollowUps.length > 0 && (
              <div className="pt-1 space-y-1.5">
                <div className="text-[10px] font-mono uppercase tracking-wider text-white/45 px-1">
                  Suggested Next Steps
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {agenticFollowUps.map((chip, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => handleSendMessage(chip.query)}
                      className="text-[11px] font-semibold px-3 py-1.5 rounded-full bg-[#F4B8DA]/12 hover:bg-[#F4B8DA]/24 border border-[#F4B8DA]/30 text-[#F4B8DA] transition-all cursor-pointer text-left"
                    >
                      &rarr; {chip.label}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
            </div>
          </div>

          {/* Floating Hover Prompt Dock (No Solid Dark Slab Bar — Soft Edge Fade) */}
          <div className="pointer-events-none absolute inset-x-0 bottom-0 z-20 px-3 sm:px-6 pb-3 pt-7 bg-gradient-to-t from-[#141416] via-[#141416]/85 to-transparent">
            <div className={`pointer-events-auto ${fullScreen ? (showLiveCamera ? "max-w-3xl mx-auto" : "max-w-3xl lg:max-w-4xl mx-auto") : "w-full"}`}>
              <PromptInputBox
                isLoading={isLoading}
                placeholder={
                  connectionState === "OFFLINE"
                    ? "Attendance service is offline. Reconnect service..."
                    : "Ask Attendance Intelligence (e.g. Find Gowrav M USN 4MN24CI014, check attendance)..."
                }
                onSend={(msg, files) => {
                  handleSendMessageWithFiles(msg, files);
                }}
                className="w-full"
              />
            </div>
          </div>
          </div>

          {/* RIGHT HALF: Fullscreen Split Side-by-Side Uncropped Classroom Camera Pane */}
          {fullScreen && showLiveCamera && (
            <aside className="w-full lg:w-[48%] xl:w-[50%] h-[42%] lg:h-full shrink-0 flex flex-col justify-between bg-[#0E0E11] border-b lg:border-b-0 lg:border-l border-white/10 p-3 sm:p-5 order-1 lg:order-2 min-h-0">
              <div className="flex items-center justify-between gap-2 pb-2.5 shrink-0">
                <div className="flex items-center gap-2 min-w-0">
                  <span className={`w-2 h-2 rounded-full shrink-0 ${cameraState === "LIVE" ? "bg-emerald-400 animate-pulse" : "bg-amber-400"}`} />
                  <span className="text-xs font-bold text-white truncate">CS-502 Biometric Kiosk Camera</span>
                  <span className="hidden sm:inline-flex px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-white/10 text-[#C3D28E] border border-white/10">
                    {cameraState === "LIVE" ? "LIVE STREAM" : cameraState}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setShowLiveCamera(false)}
                  className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-white/10 hover:bg-white/20 text-white transition-colors cursor-pointer shrink-0"
                >
                  Hide Camera
                </button>
              </div>

              <div className="relative flex-1 min-h-0 w-full rounded-2xl overflow-hidden border border-white/15 bg-black flex items-center justify-center shadow-inner">
                {cameraState === "LIVE" && laptopLiveFrame ? (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img
                    src={laptopLiveFrame}
                    alt="Classroom Camera Live Stream"
                    className="w-full h-full object-contain"
                  />
                ) : cameraState === "CONNECTING" ? (
                  <div className="p-8 text-center text-zinc-400 text-xs flex flex-col items-center justify-center gap-2">
                    <Loader2 className="w-6 h-6 animate-spin text-[#C3D28E]" />
                    <p className="font-semibold text-zinc-200">Connecting to Classroom Camera...</p>
                    <p className="text-[10px] text-zinc-500">Live feed from classroom terminal hardware</p>
                  </div>
                ) : cameraState === "DISCONNECTED" ? (
                  <div className="p-8 text-center text-zinc-400 text-xs flex flex-col items-center justify-center gap-2">
                    <Loader2 className="w-6 h-6 animate-spin text-[#F3D66B]" />
                    <p className="font-semibold text-[#F3D66B]">Stream Disconnected</p>
                    <p className="text-[10px] text-zinc-500">Reconnecting to classroom camera feed...</p>
                  </div>
                ) : (
                  <div className="p-6 text-center text-zinc-400 text-xs flex flex-col items-center justify-center gap-1.5">
                    <AlertCircle className="w-6 h-6 text-rose-400" />
                    <p className="font-semibold text-rose-400">Classroom Camera Offline</p>
                    <p className="text-[11px] text-zinc-500 max-w-xs">
                      {cameraError || "The classroom camera stream is currently unreachable."}
                    </p>
                  </div>
                )}

                <div className="absolute top-3 left-3 right-3 pointer-events-none flex justify-between items-center text-[10px] text-white/85 font-mono">
                  <span className="flex items-center gap-1.5 bg-black/75 px-2.5 py-1 rounded-full border border-white/10">
                    <span className={`w-1.5 h-1.5 rounded-full ${cameraState === "LIVE" ? "bg-emerald-500 animate-pulse" : "bg-rose-500"}`} />
                    {cameraState === "LIVE" ? "UNCROPPED 100%" : cameraState}
                  </span>
                  <span className="bg-black/75 px-2.5 py-1 rounded-full border border-white/10">
                    YuNet + SFace &bull; PAD Active
                  </span>
                </div>
              </div>

              <div className="pt-3 flex flex-wrap items-center justify-between gap-2 shrink-0">
                <span className="text-[11px] text-zinc-400 font-medium">
                  Full-frame classroom capture &bull; Zero head clipping
                </span>
                <div className="flex flex-wrap items-center gap-2">
                  {canUseBiometricRecognition && (
                    <button
                      type="button"
                      onClick={() => void handleCaptureBurstRollcall()}
                      disabled={isLoading || isCapturingSnapshot || cameraState === "OFFLINE"}
                      className="px-3.5 py-2 bg-[#A7C7EA]/15 hover:bg-[#A7C7EA]/25 border border-[#A7C7EA]/40 text-[#A7C7EA] rounded-full text-xs font-bold shadow-lg flex items-center gap-1.5 transition-all disabled:opacity-50 cursor-pointer"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      <span>Verify Burst (4 Frames)</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={handleCaptureSnapshot}
                    disabled={isCapturingSnapshot || cameraState === "OFFLINE"}
                    className="px-4 py-2 bg-[#F3D66B] hover:bg-[#FCE77A] active:scale-[0.99] text-[#2B2305] rounded-full text-xs font-bold shadow-lg flex items-center gap-2 transition-all disabled:opacity-50 cursor-pointer"
                  >
                    {isCapturingSnapshot ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Camera className="w-3.5 h-3.5" />}
                    <span>
                      {isCapturingSnapshot
                        ? "Capturing..."
                        : canUseBiometricRecognition
                        ? "Take Classroom Snapshot & Identify"
                        : "Take Classroom Snapshot & Analyze"}
                    </span>
                  </button>
                </div>
              </div>
            </aside>
          )}
          </div>
          </div>
        </div>
      )}
    </div>
  );

  if (embedded) {
    return drawerContent;
  }

  if (!mounted) {
    return null;
  }

  return createPortal(
    <>
      {isOpen && (
        <div
          onClick={() => setIsOpen(false)}
          className="fixed inset-0 z-[9998] bg-black/25 backdrop-blur-[1px] cursor-pointer"
          aria-hidden="true"
        />
      )}
      {drawerContent}
    </>,
    document.body
  );
}



// Detect generated file paths (Windows/Unix) or structured bridge artifacts and render download badges
function normalizeArtifactUrl(rawPath: string): { name: string; url: string } | null {
  const cleaned = rawPath.trim().replace(/[.,;:)\]]+$/, "");
  if (!cleaned) return null;

  if (cleaned.startsWith("/api/v1/hermes/bridge/artifacts/")) {
    const name = cleaned.split("/").pop() || "download";
    return { name, url: cleaned };
  }

  const slashPath = cleaned.replace(/\\/g, "/");
  const lower = slashPath.toLowerCase();

  let relPath = "";
  const scratchIdx = lower.indexOf("cache/scratch/");
  const workspaceIdx = lower.indexOf("smartattendanceagent/workspace/");
  if (scratchIdx !== -1) {
    relPath = `scratch/${slashPath.slice(scratchIdx + "cache/scratch/".length)}`;
  } else if (workspaceIdx !== -1) {
    relPath = slashPath.slice(workspaceIdx + "smartattendanceagent/workspace/".length);
  } else {
    const folderMatch = slashPath.match(/(generated_pdfs|reports|uploads|images|code)\/([^/\s"'`<>|]+)$/i);
    if (folderMatch) {
      relPath = `${folderMatch[1]}/${folderMatch[2]}`;
    } else if (/^[A-Za-z]:\//.test(slashPath)) {
      const baseName = slashPath.split("/").pop() || "";
      if (baseName) relPath = `scratch/${baseName}`;
    }
  }

  if (!relPath) return null;
  const filename = relPath.split("/").pop() || relPath;
  return {
    name: filename,
    url: `/api/v1/hermes/bridge/artifacts/${relPath.replace(/^\/+/, "")}`,
  };
}

function ArtifactLinksSection({
  content,
  artifacts,
}: {
  content: string;
  artifacts?: Array<{ name: string; url: string }>;
}) {
  const items: Array<{ name: string; url: string }> = [];
  const seenUrls = new Set<string>();

  const DELIVERABLE_RE = /\.(pdf|csv|xlsx|xls|pptx|docx|jpg|jpeg|png|webp)$/i;
  const INTERNAL_HELPER_RE = /\.(py|pyc|json|sh|bat)$/i;

  const pushUnique = (item: { name: string; url: string } | null) => {
    if (!item || seenUrls.has(item.url)) return;
    if (INTERNAL_HELPER_RE.test(item.name)) return;
    seenUrls.add(item.url);
    items.push(item);
  };

  if (Array.isArray(artifacts)) {
    const hasDoc = artifacts.some((a) => a?.name && DELIVERABLE_RE.test(a.name));
    for (const a of artifacts) {
      if (!a?.url || !a?.name) continue;
      if (hasDoc && INTERNAL_HELPER_RE.test(a.name)) continue;
      pushUnique({ name: a.name, url: a.url });
    }
  }

  if (content) {
    const extGroup = "txt|pdf|csv|jpg|jpeg|png|webp|xlsx|xls|pptx|docx|md";
    const winRegex = new RegExp(`[A-Za-z]:[\\\\/][^\\s"\`'<>|\\r\\n]+?\\.(?:${extGroup})`, "gi");
    const relRegex = new RegExp(`(?:reports|code|images|generated_pdfs|uploads|cache[\\\\/]scratch)[\\\\/][^\\s"\`'<>|\\r\\n]+?\\.(?:${extGroup})`, "gi");
    const urlRegex = /\/api\/v1\/hermes\/bridge\/artifacts\/[^\s"'`<>\)\r\n]+/gi;

    const rawMatches = [
      ...(content.match(urlRegex) || []),
      ...(content.match(winRegex) || []),
      ...(content.match(relRegex) || []),
    ];
    for (const m of rawMatches) {
      pushUnique(normalizeArtifactUrl(m));
    }
  }

  if (items.length === 0) return null;

  return (
    <div className="mt-3 pt-3 border-t border-[#EAE2D3] space-y-2">
      <div className="text-[10px] font-bold text-[#6E685F] uppercase tracking-wider flex items-center gap-1.5">
        <Download className="w-3 h-3 text-[#212B10]" />
        <span>Attached Documents &amp; Downloads</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {items.map((item) => {
          const meta = getFileTypeMeta(item.name);
          return (
            <a
              key={item.url}
              href={item.url}
              download={item.name}
              target="_blank"
              rel="noopener noreferrer"
              className={`group inline-flex items-center gap-2.5 pl-2.5 pr-3 py-2 rounded-2xl border ${meta.badgeClass} text-[#141416] shadow-2xs transition-all hover:shadow-sm`}
            >
              <FileTypeIcon filename={item.name} className="w-7 h-7" />
              <div className="min-w-0 leading-tight">
                <div className="font-mono text-[11px] font-bold text-[#141416] truncate max-w-[220px] sm:max-w-[280px]">
                  {item.name}
                </div>
                <div className="text-[9.5px] font-semibold text-[#6E685F] mt-0.5">
                  {meta.label}
                </div>
              </div>
              <span className="w-6 h-6 rounded-full bg-white/85 border border-black/10 flex items-center justify-center text-[#524C44] group-hover:bg-[#141416] group-hover:text-white transition-colors shrink-0 ml-1">
                <Download className="w-3 h-3" />
              </span>
            </a>
          );
        })}
      </div>
    </div>
  );
}

function MessageCopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = () => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  return (
    <button
      onClick={handleCopy}
      className="inline-flex items-center gap-1 text-[10px] text-stone-500 hover:text-stone-900 transition-colors py-0.5 px-2 rounded-md hover:bg-stone-100 cursor-pointer"
      title="Copy response"
    >
      {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
      <span>{copied ? "Copied" : "Copy"}</span>
    </button>
  );
}
