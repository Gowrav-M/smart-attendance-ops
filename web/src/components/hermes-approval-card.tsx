"use client";

import React, { useState } from "react";
import {
  CheckCircle2,
  XCircle,
  Loader2,
  ShieldCheck,
  Camera,
  Users,
  AlertTriangle,
  Sparkles,
} from "lucide-react";

export interface ApprovalActionCardData {
  card_type?: string;
  action_kind?: "CONFLICT_RESOLUTION" | "DISPUTE_ADJUDICATION" | "ATTENDANCE_PROPOSAL";
  target_id?: string;
  session_id?: string | null;
  student_id?: string | null;
  student_usn?: string;
  student_name?: string;
  subject_code?: string;
  session_date?: string | null;
  current_status?: string;
  proposed_status?: string;
  reason?: string;
  evidence_reference?: string | null;
  status?: string;
}

export interface VisionRollcallCardData {
  card_type?: string;
  frames_analyzed?: number;
  frame_urls?: string[];
  preview_b64?: string | null;
  session_id?: string | null;
  course_code?: string;
  subject_name?: string | null;
  target_date?: string;
  total_enrolled?: number;
  attendance_modified?: boolean;
  auto_marked_usns?: string[];
  already_present_cloud?: Array<Record<string, unknown>>;
  seen_in_burst_needs_stage?: Array<Record<string, unknown>>;
  missing_from_class_count?: number;
  missing_from_class_sample?: Array<Record<string, unknown>>;
  flagged_faces?: Array<Record<string, unknown>>;
  enrolled_gallery_count?: number;
  message?: string;
}

interface HermesApprovalCardProps {
  card: Record<string, unknown>;
  userRole: string;
  userId: string;
  accessToken?: string | null;
  onActionCompleted?: (summary: string) => void;
}

export function HermesApprovalCard({
  card,
  userRole,
  userId,
  accessToken,
  onActionCompleted,
}: HermesApprovalCardProps) {
  const cardType = String(card.card_type || "");
  const [statusOverride, setStatusOverride] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const initialStageList = Array.isArray(card.seen_in_burst_needs_stage)
    ? (card.seen_in_burst_needs_stage as Array<Record<string, unknown>>)
    : [];
  const initialAutoMarked = Array.isArray(card.auto_marked_usns)
    ? (card.auto_marked_usns as string[])
    : [];
  const [rollcallTab, setRollcallTab] = useState<"stage" | "present" | "missing" | "flagged">(
    initialStageList.length > 0 ? "stage" : initialAutoMarked.length > 0 ? "present" : "stage"
  );
  const [selectedUsns, setSelectedUsns] = useState<string[]>(
    initialStageList.map((s) => String(s.student_usn || "")).filter(Boolean)
  );
  const [stagedSuccessMsg, setStagedSuccessMsg] = useState<string | null>(null);

  const authHeaders: Record<string, string> = {
    "Content-Type": "application/json",
    ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
  };

  if (cardType === "APPROVAL_PROPOSAL_CARD") {
    const data = card as ApprovalActionCardData;
    const currentStatus = statusOverride || data.status || "PENDING";
    const isResolved = currentStatus !== "PENDING" && currentStatus !== "PROPOSED";

    const handleDecision = async (approved: boolean) => {
      if (!data.target_id) return;
      setBusy(true);
      setErrorMsg(null);
      try {
        const res = await fetch("/api/v1/hermes/actions/approve", {
          method: "POST",
          headers: authHeaders,
          body: JSON.stringify({
            action_kind: data.action_kind || "ATTENDANCE_PROPOSAL",
            target_id: data.target_id,
            session_id: data.session_id,
            student_id: data.student_id,
            student_usn: data.student_usn,
            current_status: data.current_status,
            proposed_status: data.proposed_status || "PRESENT",
            reason: data.reason,
            approved,
            reviewer_user_id: userId,
            role: userRole,
          }),
        });
        const payload = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(payload.detail || payload.error || "Approval action failed");
        }
        const finalSt = payload.final_status || (approved ? "APPROVED" : "REJECTED");
        setStatusOverride(finalSt);
        onActionCompleted?.(
          `${data.student_name || data.student_usn} (${data.action_kind}) -> ${finalSt}`
        );
      } catch (err: unknown) {
        setErrorMsg(err instanceof Error ? err.message : "Failed to update record.");
      } finally {
        setBusy(false);
      }
    };

    return (
      <div className="space-y-2.5 bg-[#18181D] border border-amber-500/35 p-3.5 rounded-xl">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-1.5 text-xs font-bold text-[#F3D66B]">
            <ShieldCheck className="w-4 h-4 shrink-0" />
            <span>
              {data.action_kind === "CONFLICT_RESOLUTION"
                ? "Kiosk Conflict Triage"
                : data.action_kind === "DISPUTE_ADJUDICATION"
                ? "Student Leave / Dispute"
                : "Attendance Correction Proposal"}
            </span>
          </div>
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
              currentStatus === "APPROVED" || currentStatus === "RESOLVED_ACCEPTED"
                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/35"
                : currentStatus === "REJECTED" || currentStatus === "RESOLVED_REJECTED"
                ? "bg-rose-500/15 text-rose-300 border-rose-500/35"
                : "bg-amber-500/15 text-[#F3D66B] border-amber-500/35"
            }`}
          >
            {currentStatus}
          </span>
        </div>

        <div className="text-[11px] text-slate-300 space-y-1">
          <div className="flex items-center justify-between gap-2">
            <span>
              <strong className="text-white">{data.student_name || "Student"}</strong>{" "}
              <span className="font-mono text-slate-400">({data.student_usn || data.student_id})</span>
            </span>
            {data.subject_code && (
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white/5 text-slate-300 border border-white/10">
                {data.subject_code} {data.session_date ? `• ${data.session_date}` : ""}
              </span>
            )}
          </div>
          <div>
            Transition:{" "}
            <strong className="font-mono text-emerald-400">
              {data.current_status || "ABSENT"} ➔ {data.proposed_status || "PRESENT"}
            </strong>
          </div>
          {data.reason && (
            <div className="text-slate-300 bg-black/30 px-2.5 py-1.5 rounded-lg border border-white/5">
              {data.reason}
            </div>
          )}
          {data.evidence_reference && (
            <div className="text-[10px] font-mono text-slate-400 truncate">
              Evidence: {data.evidence_reference}
            </div>
          )}
        </div>

        {errorMsg && (
          <div className="text-[11px] text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-lg px-2.5 py-1.5">
            {errorMsg}
          </div>
        )}

        {!isResolved && (
          <div className="pt-2 border-t border-white/10 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => void handleDecision(false)}
              disabled={busy}
              className="px-3 py-1.5 rounded-full text-[11px] font-bold text-rose-300 bg-rose-500/15 border border-rose-500/30 hover:bg-rose-500/25 transition-colors flex items-center gap-1 disabled:opacity-50 cursor-pointer"
            >
              <XCircle className="w-3.5 h-3.5" />
              <span>Reject</span>
            </button>
            <button
              type="button"
              onClick={() => void handleDecision(true)}
              disabled={busy}
              className="px-3.5 py-1.5 rounded-full text-[11px] font-bold text-[#141416] bg-[#C3D28E] hover:bg-[#D5E3A2] transition-colors flex items-center gap-1 disabled:opacity-50 cursor-pointer"
            >
              {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
              <span>1-Click Approve</span>
            </button>
          </div>
        )}
      </div>
    );
  }

  if (cardType === "VISION_ROLLCALL_CARD") {
    const v = card as VisionRollcallCardData;
    const presentList = Array.isArray(v.already_present_cloud) ? v.already_present_cloud : [];
    const stageList = initialStageList;
    const missingList = Array.isArray(v.missing_from_class_sample) ? v.missing_from_class_sample : [];
    const flaggedList = Array.isArray(v.flagged_faces) ? v.flagged_faces : [];

    const toggleUsn = (usn: string) => {
      setSelectedUsns((prev) =>
        prev.includes(usn) ? prev.filter((item) => item !== usn) : [...prev, usn]
      );
    };

    const handleStageSelected = async (applyDirect: boolean) => {
      if (selectedUsns.length === 0) return;
      setBusy(true);
      setErrorMsg(null);
      try {
        const picked = stageList.filter((s) => selectedUsns.includes(String(s.student_usn || "")));
        const res = await fetch("/api/v1/hermes/actions/approve", {
          method: "POST",
          headers: authHeaders,
          body: JSON.stringify({
            action_kind: "VISION_ROLLCALL_STAGE",
            session_id: v.session_id,
            course_code: v.course_code,
            apply_direct: applyDirect,
            reviewer_user_id: userId,
            role: userRole,
            students: picked.map((s) => ({
              student_usn: s.student_usn,
              student_id: s.student_uuid || s.student_id,
              current_status: s.current_status || "UNRECORDED",
              proposed_status: "PRESENT",
              similarity_score: s.similarity_score,
              frame_hits: s.frame_hits,
            })),
          }),
        });
        const payload = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(payload.detail || payload.error || "Failed to stage burst attendance");
        }
        const msg = applyDirect
          ? `Confirmed ${payload.updated_count || picked.length} student(s) Present via Faculty Override.`
          : `Staged ${payload.updated_count || picked.length} proposal(s) for approval.`;
        setStagedSuccessMsg(msg);
        onActionCompleted?.(msg);
      } catch (err: unknown) {
        setErrorMsg(err instanceof Error ? err.message : "Failed to submit roll-call stage");
      } finally {
        setBusy(false);
      }
    };

    return (
      <div className="space-y-3 bg-[#18181D] border border-[#A7C7EA]/35 p-3.5 rounded-xl">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 text-xs font-bold text-[#A7C7EA]">
            <Camera className="w-4 h-4 shrink-0" />
            <span>
              Multi-Frame Burst Roll-Call ({v.frames_analyzed || 4} frames) &bull; {v.course_code || "Active Class"}
            </span>
          </div>
          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#C3D28E]/15 text-[#C3D28E] border border-[#C3D28E]/30">
            {v.target_date || "Today"} &bull; {v.attendance_modified ? "Auto-Approved Live" : "Live Biometric Audit"}
          </span>
        </div>

        {Array.isArray(v.auto_marked_usns) && v.auto_marked_usns.length > 0 && (
          <div className="p-2 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-[11px] font-bold text-emerald-300 flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>
              Auto-approved {v.auto_marked_usns.length} biometric match(es) directly into live attendance ({v.auto_marked_usns.join(", ")}).
            </span>
          </div>
        )}

        {/* Summary Counters */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
          <button
            type="button"
            onClick={() => setRollcallTab("stage")}
            className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
              rollcallTab === "stage"
                ? "bg-[#F3D66B]/15 border-[#F3D66B]/50 text-[#F3D66B]"
                : "bg-black/30 border-white/10 text-slate-300"
            }`}
          >
            <div className="text-[10px] uppercase font-bold opacity-80">Ready to Mark</div>
            <div className="text-base font-black">{stageList.length}</div>
          </button>
          <button
            type="button"
            onClick={() => setRollcallTab("present")}
            className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
              rollcallTab === "present"
                ? "bg-emerald-500/15 border-emerald-400/50 text-emerald-300"
                : "bg-black/30 border-white/10 text-slate-300"
            }`}
          >
            <div className="text-[10px] uppercase font-bold opacity-80">Cloud Present</div>
            <div className="text-base font-black">{presentList.length}</div>
          </button>
          <button
            type="button"
            onClick={() => setRollcallTab("missing")}
            className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
              rollcallTab === "missing"
                ? "bg-rose-500/15 border-rose-400/50 text-rose-300"
                : "bg-black/30 border-white/10 text-slate-300"
            }`}
          >
            <div className="text-[10px] uppercase font-bold opacity-80">Missing Roster</div>
            <div className="text-base font-black">{v.missing_from_class_count ?? missingList.length}</div>
          </button>
          <button
            type="button"
            onClick={() => setRollcallTab("flagged")}
            className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
              rollcallTab === "flagged"
                ? "bg-amber-500/15 border-amber-400/50 text-amber-300"
                : "bg-black/30 border-white/10 text-slate-300"
            }`}
          >
            <div className="text-[10px] uppercase font-bold opacity-80">Flagged Faces</div>
            <div className="text-base font-black">{flaggedList.length}</div>
          </button>
        </div>

        {/* Active Tab List */}
        {rollcallTab === "stage" && (
          <div className="space-y-1.5">
            {stageList.length === 0 ? (
              <div className="text-[11px] text-slate-400 p-2.5 bg-black/25 rounded-lg border border-white/5">
                All burst-matched enrolled students are already Present in Supabase or none matched the {v.enrolled_gallery_count ?? 0}-profile gallery.
              </div>
            ) : (
              stageList.map((st) => {
                const usn = String(st.student_usn || "");
                const checked = selectedUsns.includes(usn);
                return (
                  <label
                    key={usn}
                    className="flex items-center justify-between gap-2 p-2 rounded-lg bg-black/35 border border-white/10 text-[11px] cursor-pointer hover:bg-white/[0.04]"
                  >
                    <div className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleUsn(usn)}
                        className="accent-[#C3D28E]"
                      />
                      <span className="font-bold text-white">{String(st.student_name)}</span>
                      <span className="font-mono text-slate-400">({usn})</span>
                    </div>
                    <div className="flex items-center gap-1.5 text-[10px] font-mono">
                      <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300">
                        {String(st.frame_hits || 1)}/{String(st.frames_total || v.frames_analyzed || 4)} hits
                      </span>
                      <span className="text-slate-400">sim {String(st.similarity_score || "")}</span>
                    </div>
                  </label>
                );
              })
            )}
          </div>
        )}

        {rollcallTab === "present" && (
          <div className="max-h-36 overflow-y-auto space-y-1 text-[11px]">
            {presentList.length === 0 ? (
              <div className="text-slate-400 p-2">No students marked Present yet for this session.</div>
            ) : (
              presentList.slice(0, 30).map((st, idx) => (
                <div key={idx} className="flex items-center justify-between px-2.5 py-1.5 rounded bg-black/25 border border-white/5">
                  <span className="text-white font-medium">
                    {String(st.student_name)} <span className="font-mono text-slate-400">({String(st.student_usn)})</span>
                  </span>
                  <span className="text-[10px] text-emerald-400 font-mono">
                    {Boolean(st.seen_in_burst) ? "Cloud + Burst" : String(st.current_status || "PRESENT")}
                  </span>
                </div>
              ))
            )}
          </div>
        )}

        {rollcallTab === "missing" && (
          <div className="max-h-36 overflow-y-auto space-y-1 text-[11px]">
            {missingList.length === 0 ? (
              <div className="text-slate-400 p-2">No missing students.</div>
            ) : (
              missingList.map((st, idx) => (
                <div key={idx} className="flex items-center justify-between px-2.5 py-1.5 rounded bg-black/25 border border-white/5">
                  <span className="text-slate-200 flex items-center gap-1.5">
                    <Users className="w-3 h-3 text-rose-400" />
                    {String(st.student_name)} <span className="font-mono text-slate-400">({String(st.student_usn)})</span>
                  </span>
                  <span className="text-[10px] font-mono text-rose-300">{String(st.current_status || "UNRECORDED")}</span>
                </div>
              ))
            )}
          </div>
        )}

        {rollcallTab === "flagged" && (
          <div className="max-h-36 overflow-y-auto space-y-1 text-[11px]">
            {flaggedList.length === 0 ? (
              <div className="text-slate-400 p-2">No ambiguous or spoof-flagged faces detected across frames.</div>
            ) : (
              flaggedList.map((f, idx) => (
                <div key={idx} className="flex items-center justify-between px-2.5 py-1.5 rounded bg-amber-500/10 border border-amber-500/20">
                  <span className="text-amber-200 flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                    Frame #{String(f.frame_index)}: {String(f.student_name || f.match_outcome)}
                  </span>
                  <span className="text-[10px] font-mono text-amber-300">{String(f.liveness_outcome)}</span>
                </div>
              ))
            )}
          </div>
        )}

        {errorMsg && (
          <div className="text-[11px] text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-lg px-2.5 py-1.5">
            {errorMsg}
          </div>
        )}

        {stagedSuccessMsg ? (
          <div className="p-2 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-[11px] font-bold text-emerald-300 flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{stagedSuccessMsg}</span>
          </div>
        ) : stageList.length > 0 ? (
          <div className="pt-2 border-t border-white/10 flex flex-wrap items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => void handleStageSelected(false)}
              disabled={busy || selectedUsns.length === 0}
              className="px-3 py-1.5 rounded-full text-[11px] font-bold text-[#F3D66B] bg-[#F3D66B]/15 border border-[#F3D66B]/35 hover:bg-[#F3D66B]/25 transition-colors disabled:opacity-50 cursor-pointer"
            >
              Stage Selected as Proposal ({selectedUsns.length})
            </button>
            <button
              type="button"
              onClick={() => void handleStageSelected(true)}
              disabled={busy || selectedUsns.length === 0}
              className="px-3.5 py-1.5 rounded-full text-[11px] font-bold text-[#141416] bg-[#C3D28E] hover:bg-[#D5E3A2] transition-colors flex items-center gap-1 disabled:opacity-50 cursor-pointer"
            >
              {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              <span>1-Click Approve Present ({selectedUsns.length})</span>
            </button>
          </div>
        ) : null}
      </div>
    );
  }

  return null;
}
