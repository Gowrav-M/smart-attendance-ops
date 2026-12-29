import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "jsr:@supabase/supabase-js@2";

const CORS_HEADERS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

function jsonResponse(body: Record<string, unknown>, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...CORS_HEADERS, "Content-Type": "application/json" },
  });
}

const SESSION_FACULTY_ACTIONS = new Set([
  "list_lecture_sessions",
  "schedule_lecture_session",
  "update_lecture_session",
  "cancel_lecture_session",
]);

async function requireInstitutionalActor(
  req: Request,
  supabaseUrl: string,
  anonKey: string,
  serviceClient: ReturnType<typeof createClient>,
  allowedRoles: string[]
): Promise<{ actorId: string; role: string } | Response> {
  const authHeader = req.headers.get("Authorization") ?? "";
  const token = authHeader.startsWith("Bearer ") ? authHeader.slice(7).trim() : "";
  if (!token) {
    return jsonResponse({ error: "Authorization Bearer token required." }, 401);
  }

  const userClient = createClient(supabaseUrl, anonKey || serviceClient.supabaseKey, {
    global: { headers: { Authorization: `Bearer ${token}` } },
  });
  const { data: authData, error: authErr } = await userClient.auth.getUser(token);
  if (authErr || !authData?.user) {
    return jsonResponse({ error: "Invalid or expired caller JWT." }, 401);
  }

  const { data: profile, error: profErr } = await serviceClient
    .from("users")
    .select("user_id, role, is_active")
    .or(`user_id.eq.${authData.user.id},auth_user_id.eq.${authData.user.id}`)
    .maybeSingle();

  if (profErr || !profile || !profile.is_active) {
    return jsonResponse({ error: "Active institutional user profile not found." }, 403);
  }
  const roleUpper = String(profile.role).toUpperCase();
  if (!allowedRoles.includes(roleUpper)) {
    return jsonResponse(
      { error: `Forbidden: Requires one of [${allowedRoles.join(", ")}] to invoke this action.` },
      403
    );
  }

  return { actorId: profile.user_id, role: roleUpper };
}

function getTodayIstDate(): string {
  return new Date(Date.now() + 5.5 * 3600 * 1000).toISOString().slice(0, 10);
}

function computeSessionStatusForWindow(sessionDate: string, startTime: string, endTime: string): "SCHEDULED" | "IN_PROGRESS" | "COMPLETED" {
  const nowIst = new Date(Date.now() + 5.5 * 3600 * 1000);
  const todayIst = nowIst.toISOString().slice(0, 10);
  const nowHms = nowIst.toISOString().slice(11, 19);
  if (sessionDate < todayIst) return "COMPLETED";
  if (sessionDate > todayIst) return "SCHEDULED";
  if (nowHms >= endTime) return "COMPLETED";
  if (nowHms >= startTime) return "IN_PROGRESS";
  return "SCHEDULED";
}

function normalizeTime(value: unknown): string {
  const raw = String(value || "").trim();
  if (/^\d{2}:\d{2}$/.test(raw)) return `${raw}:00`;
  if (/^\d{2}:\d{2}:\d{2}$/.test(raw)) return raw;
  return "";
}

async function ensureEmailAvailable(
  supabase: ReturnType<typeof createClient>,
  email: string,
  excludeUserId: string,
  actorId: string
): Promise<string | null> {
  const { data: conflict } = await supabase
    .from("users")
    .select("user_id, full_name, role, is_active")
    .eq("email", email)
    .neq("user_id", excludeUserId)
    .maybeSingle();

  if (!conflict) return null;

  if (conflict.is_active === false) {
    const [{ data: stu }, { data: fac }, { count: auditCnt }] = await Promise.all([
      supabase.from("students").select("student_id").eq("student_id", conflict.user_id).maybeSingle(),
      supabase.from("faculty").select("faculty_id").eq("faculty_id", conflict.user_id).maybeSingle(),
      supabase.from("audit_ledger").select("audit_id", { count: "exact", head: true }).eq("actor_id", conflict.user_id),
    ]);

    if (!stu && !fac && (auditCnt || 0) === 0) {
      await supabase.auth.admin.deleteUser(conflict.user_id).catch(() => {});
      await supabase.from("users").delete().eq("user_id", conflict.user_id);
      await supabase.from("audit_ledger").insert({
        actor_id: actorId,
        action_type: "ORPHAN_UNPROVISIONED_USER_RELEASED",
        target_entity: "auth.users",
        target_id: conflict.user_id,
        payload: { released_email: email, reason: "Auto-released unprovisioned inactive user on email reassignment." },
      });
      return null;
    }
  }

  return `Email ${email} is already used by ${conflict.full_name || "another account"} (${conflict.role}).`;
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: CORS_HEADERS });
  }

  const supabaseUrl = Deno.env.get("SUPABASE_URL") ?? "";
  const anonKey = Deno.env.get("SUPABASE_ANON_KEY") ?? "";
  const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "";
  const supabase = createClient(supabaseUrl, serviceRoleKey);

  try {
    const payload = await req.json();
    const { action, orphanUserId, targetUserId, newEmail } = payload;
    const allowedRoles = SESSION_FACULTY_ACTIONS.has(String(action || ""))
      ? ["ADMIN", "SYSTEM", "FACULTY"]
      : ["ADMIN", "SYSTEM"];

    const actor = await requireInstitutionalActor(req, supabaseUrl, anonKey, supabase, allowedRoles);
    if (actor instanceof Response) {
      return actor;
    }

    // -------------------------------------------------------------------------
    // 1. Legacy & Canonical User Utilities
    // -------------------------------------------------------------------------
    if (action === "delete_orphan_user") {
      if (!orphanUserId) {
        return jsonResponse({ error: "orphanUserId is required" }, 400);
      }

      const { data: userData } = await supabase
        .from("users")
        .select("user_id, email, role, is_active")
        .eq("user_id", orphanUserId)
        .maybeSingle();

      const { data: stuData } = await supabase
        .from("students")
        .select("student_id")
        .eq("student_id", orphanUserId)
        .maybeSingle();

      if (stuData) {
        return jsonResponse({ error: "Cannot delete user with an active student profile." }, 403);
      }
      if (userData && userData.is_active === true) {
        return jsonResponse({ error: "Cannot delete an active user." }, 403);
      }

      const { error: delError } = await supabase.auth.admin.deleteUser(orphanUserId);
      if (delError) {
        return jsonResponse({ error: delError.message }, 500);
      }

      await supabase.from("users").delete().eq("user_id", orphanUserId);
      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "ORPHAN_UNPROVISIONED_USER_RELEASED",
        target_entity: "auth.users",
        target_id: orphanUserId,
        payload: {
          released_email: userData?.email || "",
          reason: "Released unprovisioned identity via verified admin action",
        },
      });

      return jsonResponse({ success: true, deleted: orphanUserId });
    }

    if (action === "update_canonical_email") {
      if (!targetUserId || !newEmail) {
        return jsonResponse({ error: "targetUserId and newEmail are required" }, 400);
      }

      const cleanEmail = String(newEmail).toLowerCase().trim();
      const { data: updateData, error: updateError } = await supabase.auth.admin.updateUserById(
        targetUserId,
        { email: cleanEmail, email_confirm: true }
      );
      if (updateError) {
        return jsonResponse({ error: updateError.message }, 500);
      }

      await supabase.from("users").update({ email: cleanEmail }).eq("user_id", targetUserId);
      return jsonResponse({ success: true, user: updateData.user });
    }

    if (action === "update_user_account") {
      const userId = String(payload.userId || payload.targetUserId || "").trim();
      const fullName = String(payload.fullName || "").trim();
      const email = String(payload.email || "").toLowerCase().trim();
      const customPassword = String(payload.password || "").trim();
      const hasIsActive = typeof payload.isActive === "boolean";
      const loginActive = payload.isActive === true;

      if (!userId || !fullName || !email) {
        return jsonResponse({ error: "userId, fullName, and email are required" }, 400);
      }
      if (customPassword && customPassword.length < 6) {
        return jsonResponse({ error: "Password must be at least 6 characters." }, 400);
      }

      const emailConflictErr = await ensureEmailAvailable(supabase, email, userId, actor.actorId);
      if (emailConflictErr) {
        return jsonResponse({ error: emailConflictErr }, 409);
      }

      const authUpdates: Record<string, unknown> = {
        email,
        email_confirm: true,
        user_metadata: { full_name: fullName },
      };
      if (customPassword) authUpdates.password = customPassword;
      if (hasIsActive && userId !== actor.actorId) {
        authUpdates.ban_duration = loginActive ? "none" : "876000h";
      }

      const { error: authErr } = await supabase.auth.admin.updateUserById(userId, authUpdates);
      if (authErr && !authErr.message.toLowerCase().includes("not found")) {
        return jsonResponse({ error: authErr.message }, 400);
      }

      const userFields: Record<string, unknown> = { email, full_name: fullName };
      if (hasIsActive && userId !== actor.actorId) {
        userFields.is_active = loginActive;
      }

      const { error: userErr } = await supabase.from("users").update(userFields).eq("user_id", userId);
      if (userErr) {
        return jsonResponse({ error: userErr.message }, 400);
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "UPDATE_USER_ACCOUNT",
        target_entity: "users",
        target_id: userId,
        payload: { email, full_name: fullName, password_updated: Boolean(customPassword) },
      });

      return jsonResponse({ success: true, user_id: userId, email, full_name: fullName });
    }

    // -------------------------------------------------------------------------
    // 2. Student CRUD (Add, Edit Details/Email, Safe Remove)
    // -------------------------------------------------------------------------
    if (action === "create_student") {
      const usn = String(payload.usn || "").toUpperCase().trim();
      const fullName = String(payload.fullName || payload.full_name || "").trim();
      const email = String(payload.email || "").toLowerCase().trim();
      const semester = Number(payload.semester || 5);

      if (!usn || !fullName || !email) {
        return jsonResponse({ error: "usn, fullName, and email are required" }, 400);
      }

      const [{ data: dep }, { data: sec }, { data: ay }] = await Promise.all([
        supabase.from("departments").select("department_id").limit(1).single(),
        supabase.from("class_sections").select("section_id").eq("name", "5A").limit(1).maybeSingle(),
        supabase.from("academic_years").select("academic_year_id").eq("is_current", true).limit(1).maybeSingle(),
      ]);
      if (!dep) {
        return jsonResponse({ error: "No academic department configured." }, 400);
      }

      const { data: existingStu } = await supabase
        .from("students")
        .select("student_id, is_active, users (email, is_active)")
        .eq("usn", usn)
        .maybeSingle();

      if (existingStu) {
        if ((existingStu as { is_active?: boolean }).is_active !== false) {
          return jsonResponse({ error: `Student with USN ${usn} already exists.` }, 409);
        }

        // Reactivate previously removed student
        const studentId = existingStu.student_id;
        const { error: authReactErr } = await supabase.auth.admin.updateUserById(studentId, {
          email,
          email_confirm: true,
          ban_duration: "none",
          user_metadata: { full_name: fullName, role: "STUDENT", usn },
        });
        if (authReactErr) {
          return jsonResponse({ error: authReactErr.message }, 400);
        }

        await supabase.from("users").update({ email, full_name: fullName, is_active: true, login_enabled: true }).eq("user_id", studentId);
        await supabase.from("students").update({ current_semester: semester, is_active: true }).eq("student_id", studentId);
        if (sec?.section_id && ay?.academic_year_id) {
          await supabase.from("student_enrollments").upsert(
            { student_id: studentId, section_id: sec.section_id, academic_year_id: ay.academic_year_id },
            { onConflict: "student_id,section_id,academic_year_id", ignoreDuplicates: true }
          );
        }
        await supabase.from("audit_ledger").insert({
          actor_id: actor.actorId,
          action_type: "REACTIVATE_STUDENT",
          target_entity: "students",
          target_id: studentId,
          payload: { usn, full_name: fullName, email, semester },
        });
        return jsonResponse({ success: true, student_id: studentId, usn, email, full_name: fullName });
      }

      let resolvedUserId: string | undefined;
      const { data: existingProfile } = await supabase
        .from("users")
        .select("user_id, is_active")
        .eq("email", email)
        .maybeSingle();

      if (existingProfile?.user_id) {
        if (existingProfile.is_active) {
          return jsonResponse({ error: `Email ${email} is already registered to another active user.` }, 409);
        }
        resolvedUserId = existingProfile.user_id;
        await supabase.auth.admin.updateUserById(resolvedUserId, {
          email,
          email_confirm: true,
          ban_duration: "none",
          user_metadata: { full_name: fullName, role: "STUDENT", usn },
        }).catch(() => {});
        await supabase
          .from("users")
          .update({ full_name: fullName, role: "STUDENT", is_active: true, login_enabled: true })
          .eq("user_id", resolvedUserId);
      } else {
        const tempPassword = payload.password || `Mit@${usn}#${crypto.randomUUID().slice(0, 8)}`;
        const { data: createdAuth, error: authCreateErr } = await supabase.auth.admin.createUser({
          email,
          password: tempPassword,
          email_confirm: true,
          user_metadata: { full_name: fullName, role: "STUDENT", usn },
        });
        if (authCreateErr || !createdAuth.user) {
          return jsonResponse({ error: authCreateErr?.message || "Failed to create Auth user" }, 400);
        }
        resolvedUserId = createdAuth.user.id;

        const { error: userErr } = await supabase.from("users").upsert({
          user_id: resolvedUserId,
          email,
          full_name: fullName,
          role: "STUDENT",
          is_active: true,
          login_enabled: true,
        });
        if (userErr) {
          return jsonResponse({ error: userErr.message }, 500);
        }
      }

      const { error: stuErr } = await supabase.from("students").insert({
        student_id: resolvedUserId,
        usn,
        department_id: dep.department_id,
        current_semester: semester,
        is_active: true,
      });
      if (stuErr) {
        return jsonResponse({ error: stuErr.message }, 400);
      }

      if (sec?.section_id && ay?.academic_year_id) {
        await supabase.from("student_enrollments").upsert(
          {
            student_id: resolvedUserId,
            section_id: sec.section_id,
            academic_year_id: ay.academic_year_id,
          },
          { onConflict: "student_id,section_id,academic_year_id", ignoreDuplicates: true }
        );
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "REGISTER_STUDENT",
        target_entity: "students",
        target_id: resolvedUserId,
        payload: { usn, full_name: fullName, email, semester },
      });

      return jsonResponse({ success: true, student_id: resolvedUserId, usn, email, full_name: fullName });
    }

    if (action === "update_student") {
      const studentId = String(payload.studentId || payload.student_id || "").trim();
      const usn = String(payload.usn || "").toUpperCase().trim();
      const fullName = String(payload.fullName || payload.full_name || "").trim();
      const email = String(payload.email || "").toLowerCase().trim();
      const semester = Number(payload.semester || 5);
      const customPassword = String(payload.password || "").trim();
      const loginActive = payload.isActive !== false;

      if (!studentId || !usn || !fullName || !email) {
        return jsonResponse({ error: "studentId, usn, fullName, and email are required" }, 400);
      }
      if (customPassword && customPassword.length < 6) {
        return jsonResponse({ error: "Password must be at least 6 characters." }, 400);
      }

      const { data: conflictUsn } = await supabase
        .from("students")
        .select("student_id")
        .eq("usn", usn)
        .neq("student_id", studentId)
        .maybeSingle();
      if (conflictUsn) {
        return jsonResponse({ error: `USN ${usn} is already assigned to another student.` }, 409);
      }

      const emailConflictErr = await ensureEmailAvailable(supabase, email, studentId, actor.actorId);
      if (emailConflictErr) {
        return jsonResponse({ error: emailConflictErr }, 409);
      }

      const authUpdates: Record<string, unknown> = {
        email,
        email_confirm: true,
        user_metadata: { full_name: fullName, role: "STUDENT", usn },
      };
      if (customPassword) authUpdates.password = customPassword;
      if (typeof payload.isActive === "boolean") {
        authUpdates.ban_duration = loginActive ? "none" : "876000h";
      }

      const { error: authErr } = await supabase.auth.admin.updateUserById(studentId, authUpdates);
      if (authErr && !authErr.message.toLowerCase().includes("not found")) {
        return jsonResponse({ error: authErr.message }, 400);
      }

      const userFields: Record<string, unknown> = { email, full_name: fullName };
      if (typeof payload.isActive === "boolean") {
        // Toggle ONLY portal login access; keep student enrolled & kiosk attendance active
        userFields.login_enabled = loginActive;
        userFields.is_active = true;
      }

      const { error: userUpdateErr } = await supabase
        .from("users")
        .update(userFields)
        .eq("user_id", studentId);
      if (userUpdateErr) {
        return jsonResponse({ error: userUpdateErr.message }, 400);
      }

      const { error: stuUpdateErr } = await supabase
        .from("students")
        .update({ usn, current_semester: semester })
        .eq("student_id", studentId);
      if (stuUpdateErr) {
        return jsonResponse({ error: stuUpdateErr.message }, 400);
      }

      // Sync student_biometrics USN/name if a record exists
      await supabase
        .from("student_biometrics")
        .update({ student_name: fullName, usn })
        .eq("student_id", studentId);

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "UPDATE_STUDENT",
        target_entity: "students",
        target_id: studentId,
        payload: { usn, full_name: fullName, email, semester },
      });

      return jsonResponse({ success: true, student_id: studentId, usn, email, full_name: fullName, semester });
    }

    if (action === "remove_student") {
      const studentId = String(payload.studentId || payload.student_id || "").trim();
      if (!studentId) {
        return jsonResponse({ error: "studentId is required" }, 400);
      }

      const { data: existingStu } = await supabase
        .from("students")
        .select("student_id, usn")
        .eq("student_id", studentId)
        .maybeSingle();
      if (!existingStu) {
        return jsonResponse({ error: "Student record not found." }, 404);
      }

      await supabase.from("students").update({ is_active: false }).eq("student_id", studentId);
      await supabase.from("users").update({ is_active: false, login_enabled: false }).eq("user_id", studentId);
      await supabase.from("student_enrollments").delete().eq("student_id", studentId);
      await supabase.from("student_biometrics").update({ is_active: false }).eq("usn", existingStu.usn);
      await supabase.auth.admin.updateUserById(studentId, { ban_duration: "876000h" }).catch(() => {});

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "REMOVE_STUDENT",
        target_entity: "students",
        target_id: studentId,
        payload: { usn: existingStu.usn, reason: "Deactivated cleanly by Admin; attendance history preserved." },
      });

      return jsonResponse({ success: true, student_id: studentId, usn: existingStu.usn });
    }

    // -------------------------------------------------------------------------
    // 3. Faculty CRUD (Add, Edit Details/Email, Safe Remove / Reassign)
    // -------------------------------------------------------------------------
    if (action === "create_faculty") {
      const employeeCode = String(payload.employeeCode || payload.employee_code || "").toUpperCase().trim();
      const fullName = String(payload.fullName || payload.full_name || "").trim();
      const email = String(payload.email || "").toLowerCase().trim();
      const designation = String(payload.designation || "Assistant Professor").trim();

      if (!employeeCode || !fullName || !email) {
        return jsonResponse({ error: "employeeCode, fullName, and email are required" }, 400);
      }

      const { data: dep } = await supabase.from("departments").select("department_id").limit(1).single();
      if (!dep) {
        return jsonResponse({ error: "No academic department configured." }, 400);
      }

      const { data: existingFac } = await supabase
        .from("faculty")
        .select("faculty_id, is_active")
        .eq("employee_code", employeeCode)
        .maybeSingle();

      if (existingFac) {
        if (existingFac.is_active !== false) {
          return jsonResponse({ error: `Faculty with employee code ${employeeCode} already exists.` }, 409);
        }
        const facultyId = existingFac.faculty_id;
        await supabase.auth.admin.updateUserById(facultyId, {
          email,
          email_confirm: true,
          ban_duration: "none",
          user_metadata: { full_name: fullName, role: "FACULTY", employee_code: employeeCode },
        }).catch(() => {});
        await supabase.from("users").update({ email, full_name: fullName, is_active: true, login_enabled: true }).eq("user_id", facultyId);
        await supabase.from("faculty").update({ designation, is_active: true }).eq("faculty_id", facultyId);
        await supabase.from("audit_ledger").insert({
          actor_id: actor.actorId,
          action_type: "REACTIVATE_FACULTY",
          target_entity: "faculty",
          target_id: facultyId,
          payload: { employee_code: employeeCode, full_name: fullName, email, designation },
        });
        return jsonResponse({ success: true, faculty_id: facultyId, employee_code: employeeCode, email, full_name: fullName });
      }

      let resolvedUserId: string | undefined;
      const { data: existingProfile } = await supabase
        .from("users")
        .select("user_id, is_active")
        .eq("email", email)
        .maybeSingle();

      if (existingProfile?.user_id) {
        resolvedUserId = existingProfile.user_id;
        await supabase.from("users").update({ full_name: fullName, is_active: true, login_enabled: true }).eq("user_id", resolvedUserId);
      } else {
        const tempPassword = payload.password || `Mit@${employeeCode}#${crypto.randomUUID().slice(0, 8)}`;
        const { data: createdAuth, error: authCreateErr } = await supabase.auth.admin.createUser({
          email,
          password: tempPassword,
          email_confirm: true,
          user_metadata: { full_name: fullName, role: "FACULTY", employee_code: employeeCode },
        });
        if (authCreateErr || !createdAuth.user) {
          return jsonResponse({ error: authCreateErr?.message || "Failed to create Auth user" }, 400);
        }
        resolvedUserId = createdAuth.user.id;

        const { error: userErr } = await supabase.from("users").upsert({
          user_id: resolvedUserId,
          email,
          full_name: fullName,
          role: "FACULTY",
          is_active: true,
          login_enabled: true,
        });
        if (userErr) {
          return jsonResponse({ error: userErr.message }, 500);
        }
      }

      const { error: facErr } = await supabase.from("faculty").insert({
        faculty_id: resolvedUserId,
        employee_code: employeeCode,
        department_id: dep.department_id,
        designation,
        is_active: true,
      });
      if (facErr) {
        return jsonResponse({ error: facErr.message }, 400);
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "REGISTER_FACULTY",
        target_entity: "faculty",
        target_id: resolvedUserId,
        payload: { employee_code: employeeCode, full_name: fullName, email, designation },
      });

      return jsonResponse({
        success: true,
        faculty_id: resolvedUserId,
        employee_code: employeeCode,
        email,
        full_name: fullName,
        designation,
      });
    }

    if (action === "update_faculty") {
      const facultyId = String(payload.facultyId || payload.faculty_id || "").trim();
      const employeeCode = String(payload.employeeCode || payload.employee_code || "").toUpperCase().trim();
      const fullName = String(payload.fullName || payload.full_name || "").trim();
      const email = String(payload.email || "").toLowerCase().trim();
      const designation = String(payload.designation || "Assistant Professor").trim();
      const customPassword = String(payload.password || "").trim();
      const hasIsActive = typeof payload.isActive === "boolean";
      const loginActive = payload.isActive === true;

      if (!facultyId || !employeeCode || !fullName || !email) {
        return jsonResponse({ error: "facultyId, employeeCode, fullName, and email are required" }, 400);
      }
      if (customPassword && customPassword.length < 6) {
        return jsonResponse({ error: "Password must be at least 6 characters." }, 400);
      }

      const { data: conflictCode } = await supabase
        .from("faculty")
        .select("faculty_id")
        .eq("employee_code", employeeCode)
        .neq("faculty_id", facultyId)
        .maybeSingle();
      if (conflictCode) {
        return jsonResponse({ error: `Employee code ${employeeCode} belongs to another faculty member.` }, 409);
      }

      const emailConflictErr = await ensureEmailAvailable(supabase, email, facultyId, actor.actorId);
      if (emailConflictErr) {
        return jsonResponse({ error: emailConflictErr }, 409);
      }

      const { data: currentUserRow } = await supabase
        .from("users")
        .select("role, email")
        .eq("user_id", facultyId)
        .maybeSingle();
      const currentRole = String(currentUserRow?.role || "FACULTY").toUpperCase();
      const prevEmail = String(currentUserRow?.email || "").toLowerCase().trim();
      const emailChanged = prevEmail !== "" && prevEmail !== email;
      const isPrivilegedAdmin = currentRole === "ADMIN" || currentRole === "SYSTEM";

      const authUpdates: Record<string, unknown> = {
        email,
        email_confirm: true,
        user_metadata: { full_name: fullName, employee_code: employeeCode, role: isPrivilegedAdmin ? currentRole : "FACULTY" },
      };
      if (customPassword) authUpdates.password = customPassword;
      if (hasIsActive && !isPrivilegedAdmin) {
        authUpdates.ban_duration = loginActive ? "none" : "876000h";
      }

      const { error: authErr } = await supabase.auth.admin.updateUserById(facultyId, authUpdates);
      if (authErr && !authErr.message.toLowerCase().includes("not found")) {
        return jsonResponse({ error: authErr.message }, 400);
      }

      const userFields: Record<string, unknown> = { email, full_name: fullName };
      if (emailChanged) {
        userFields.auth_user_id = null;
      }
      if (!isPrivilegedAdmin) {
        userFields.role = "FACULTY";
      }
      if (hasIsActive && !isPrivilegedAdmin) {
        userFields.login_enabled = loginActive;
        userFields.is_active = loginActive;
      }

      const { error: userErr } = await supabase
        .from("users")
        .update(userFields)
        .eq("user_id", facultyId);
      if (userErr) {
        return jsonResponse({ error: userErr.message }, 400);
      }
      if (emailChanged) {
        await supabase.from("faculty_google_tokens").delete().eq("faculty_user_id", facultyId);
      }

      const { error: facErr } = await supabase
        .from("faculty")
        .update({ employee_code: employeeCode, designation })
        .eq("faculty_id", facultyId);
      if (facErr) {
        return jsonResponse({ error: facErr.message }, 400);
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "UPDATE_FACULTY",
        target_entity: "faculty",
        target_id: facultyId,
        payload: { employee_code: employeeCode, full_name: fullName, email, designation },
      });

      return jsonResponse({ success: true, faculty_id: facultyId, employee_code: employeeCode, email, full_name: fullName, designation });
    }

    if (action === "remove_faculty") {
      const facultyId = String(payload.facultyId || payload.faculty_id || "").trim();
      const replacementFacultyId = String(payload.replacementFacultyId || "").trim();
      if (!facultyId) {
        return jsonResponse({ error: "facultyId is required" }, 400);
      }

      const { data: existingFac } = await supabase
        .from("faculty")
        .select("faculty_id, employee_code, users (role)")
        .eq("faculty_id", facultyId)
        .maybeSingle();
      if (!existingFac) {
        return jsonResponse({ error: "Faculty record not found." }, 404);
      }

      const { data: assignedOfferings } = await supabase
        .from("course_offerings")
        .select("offering_id, subjects (code, name)")
        .eq("primary_faculty_id", facultyId)
        .eq("is_active", true)
        .eq("is_fixture", false);

      if (assignedOfferings && assignedOfferings.length > 0) {
        if (!replacementFacultyId || replacementFacultyId === facultyId) {
          return jsonResponse(
            {
              error: `Faculty member is assigned to ${assignedOfferings.length} active subject(s). Select a replacement faculty member first.`,
              requiresReassignment: true,
              assignedOfferingsCount: assignedOfferings.length,
            },
            409
          );
        }

        const { data: replFac } = await supabase
          .from("faculty")
          .select("faculty_id, is_active")
          .eq("faculty_id", replacementFacultyId)
          .maybeSingle();
        if (!replFac || replFac.is_active === false) {
          return jsonResponse({ error: "Selected replacement faculty is not active." }, 400);
        }

        const { error: reassignErr } = await supabase
          .from("course_offerings")
          .update({ primary_faculty_id: replacementFacultyId })
          .eq("primary_faculty_id", facultyId)
          .eq("is_active", true);
        if (reassignErr) {
          return jsonResponse({ error: reassignErr.message }, 400);
        }
      }

      await supabase.from("faculty").update({ is_active: false }).eq("faculty_id", facultyId);

      const userRole = String((existingFac.users as unknown as { role?: string } | null)?.role || "").toUpperCase();
      if (userRole === "FACULTY") {
        await supabase.from("users").update({ is_active: false }).eq("user_id", facultyId);
        await supabase.auth.admin.updateUserById(facultyId, { ban_duration: "876000h" }).catch(() => {});
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "REMOVE_FACULTY",
        target_entity: "faculty",
        target_id: facultyId,
        payload: {
          employee_code: existingFac.employee_code,
          reassigned_to: replacementFacultyId || null,
          reassigned_subjects_count: assignedOfferings?.length || 0,
        },
      });

      return jsonResponse({ success: true, faculty_id: facultyId, employee_code: existingFac.employee_code });
    }

    // -------------------------------------------------------------------------
    // 4. Subjects & Course Offerings CRUD
    // -------------------------------------------------------------------------
    if (action === "create_subject_offering") {
      const code = String(payload.code || "").toUpperCase().trim();
      const name = String(payload.name || "").trim();
      const credits = Number(payload.credits || 3);
      const minAttendance = Number(payload.minAttendance ?? 85);
      const facultyId = String(payload.facultyId || "").trim();
      let sectionId = String(payload.sectionId || "").trim();

      if (!code || !name || !facultyId) {
        return jsonResponse({ error: "code, name, and facultyId are required" }, 400);
      }

      const [{ data: dep }, { data: ay }] = await Promise.all([
        supabase.from("departments").select("department_id").limit(1).single(),
        supabase.from("academic_years").select("academic_year_id").eq("is_current", true).limit(1).maybeSingle(),
      ]);
      if (!dep || !ay) {
        return jsonResponse({ error: "Active department or academic year missing." }, 400);
      }

      if (!sectionId) {
        const { data: defSec } = await supabase.from("class_sections").select("section_id").limit(1).maybeSingle();
        sectionId = defSec?.section_id || "";
      }
      if (!sectionId) {
        return jsonResponse({ error: "No active class section found." }, 400);
      }

      let subjectId = "";
      const { data: existingSub } = await supabase
        .from("subjects")
        .select("subject_id, is_active")
        .eq("department_id", dep.department_id)
        .eq("code", code)
        .maybeSingle();

      if (existingSub) {
        subjectId = existingSub.subject_id;
        const { error: subReactErr } = await supabase
          .from("subjects")
          .update({
            name,
            credits,
            min_attendance_percentage: minAttendance,
            is_active: true,
            is_fixture: false,
          })
          .eq("subject_id", subjectId);
        if (subReactErr) {
          return jsonResponse({ error: subReactErr.message }, 400);
        }
      } else {
        const { data: newSub, error: subErr } = await supabase
          .from("subjects")
          .insert({
            department_id: dep.department_id,
            code,
            name,
            credits,
            min_attendance_percentage: minAttendance,
            is_active: true,
            is_fixture: false,
          })
          .select("subject_id")
          .single();
        if (subErr || !newSub) {
          return jsonResponse({ error: subErr?.message || "Failed to create subject" }, 400);
        }
        subjectId = newSub.subject_id;
      }

      const { data: existingOff } = await supabase
        .from("course_offerings")
        .select("offering_id, is_active")
        .eq("subject_id", subjectId)
        .eq("section_id", sectionId)
        .eq("academic_year_id", ay.academic_year_id)
        .maybeSingle();

      let offeringId = "";
      if (existingOff) {
        if (existingOff.is_active) {
          return jsonResponse({ error: `Subject ${code} is already offered in this section.` }, 409);
        }
        offeringId = existingOff.offering_id;
        await supabase
          .from("course_offerings")
          .update({ primary_faculty_id: facultyId, is_active: true, is_fixture: false })
          .eq("offering_id", offeringId);
      } else {
        const { data: newOff, error: offErr } = await supabase
          .from("course_offerings")
          .insert({
            subject_id: subjectId,
            section_id: sectionId,
            primary_faculty_id: facultyId,
            academic_year_id: ay.academic_year_id,
            is_active: true,
            is_fixture: false,
          })
          .select("offering_id")
          .single();
        if (offErr || !newOff) {
          return jsonResponse({ error: offErr?.message || "Failed to create course offering" }, 400);
        }
        offeringId = newOff.offering_id;
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "CREATE_SUBJECT_OFFERING",
        target_entity: "course_offerings",
        target_id: offeringId,
        payload: { code, name, credits, min_attendance: minAttendance, faculty_id: facultyId, section_id: sectionId },
      });

      return jsonResponse({ success: true, subject_id: subjectId, offering_id: offeringId, code, name });
    }

    if (action === "update_subject_offering") {
      const offeringId = String(payload.offeringId || "").trim();
      const code = String(payload.code || "").toUpperCase().trim();
      const name = String(payload.name || "").trim();
      const credits = Number(payload.credits || 3);
      const minAttendance = Number(payload.minAttendance ?? 85);
      const facultyId = String(payload.facultyId || "").trim();
      const sectionId = String(payload.sectionId || "").trim();

      if (!offeringId || !code || !name || !facultyId) {
        return jsonResponse({ error: "offeringId, code, name, and facultyId are required" }, 400);
      }

      const { data: offRow, error: offFetchErr } = await supabase
        .from("course_offerings")
        .select("offering_id, subject_id")
        .eq("offering_id", offeringId)
        .maybeSingle();
      if (offFetchErr || !offRow) {
        return jsonResponse({ error: "Course offering not found." }, 404);
      }

      const { error: subErr } = await supabase
        .from("subjects")
        .update({
          code,
          name,
          credits,
          min_attendance_percentage: minAttendance,
        })
        .eq("subject_id", offRow.subject_id);
      if (subErr) {
        return jsonResponse({ error: subErr.message }, 400);
      }

      const updateFields: Record<string, unknown> = { primary_faculty_id: facultyId };
      if (sectionId) updateFields.section_id = sectionId;

      const { error: offUpdErr } = await supabase
        .from("course_offerings")
        .update(updateFields)
        .eq("offering_id", offeringId);
      if (offUpdErr) {
        return jsonResponse({ error: offUpdErr.message }, 400);
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "UPDATE_SUBJECT_OFFERING",
        target_entity: "course_offerings",
        target_id: offeringId,
        payload: { code, name, credits, min_attendance: minAttendance, faculty_id: facultyId },
      });

      return jsonResponse({ success: true, offering_id: offeringId, code, name });
    }

    if (action === "remove_subject_offering") {
      const offeringId = String(payload.offeringId || "").trim();
      if (!offeringId) {
        return jsonResponse({ error: "offeringId is required" }, 400);
      }

      const { data: offRow } = await supabase
        .from("course_offerings")
        .select("offering_id, subject_id, subjects (code, name)")
        .eq("offering_id", offeringId)
        .maybeSingle();
      if (!offRow) {
        return jsonResponse({ error: "Subject offering not found." }, 404);
      }

      await supabase.from("course_offerings").update({ is_active: false }).eq("offering_id", offeringId);
      await supabase.from("timetable_slots").update({ is_active: false }).eq("offering_id", offeringId);

      const { count: remainingActive } = await supabase
        .from("course_offerings")
        .select("offering_id", { count: "exact", head: true })
        .eq("subject_id", offRow.subject_id)
        .eq("is_active", true);

      if ((remainingActive || 0) === 0) {
        await supabase.from("subjects").update({ is_active: false }).eq("subject_id", offRow.subject_id);
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "REMOVE_SUBJECT_OFFERING",
        target_entity: "course_offerings",
        target_id: offeringId,
        payload: { subject_id: offRow.subject_id, subject: offRow.subjects },
      });

      return jsonResponse({ success: true, offering_id: offeringId });
    }

    // -------------------------------------------------------------------------
    // 5. Timetable Slots CRUD
    // -------------------------------------------------------------------------
    if (action === "create_timetable_slot") {
      const offeringId = String(payload.offeringId || "").trim();
      let classroomId = String(payload.classroomId || "").trim();
      const dayOfWeek = Number(payload.dayOfWeek || 1);
      const startTime = normalizeTime(payload.startTime);
      const endTime = normalizeTime(payload.endTime);

      if (!offeringId || !startTime || !endTime || dayOfWeek < 1 || dayOfWeek > 7) {
        return jsonResponse({ error: "Valid offeringId, dayOfWeek (1-7), startTime, and endTime are required." }, 400);
      }
      if (endTime <= startTime) {
        return jsonResponse({ error: "End time must be after start time." }, 400);
      }

      if (!classroomId) {
        const { data: defRoom } = await supabase.from("classrooms").select("classroom_id").eq("is_active", true).limit(1).maybeSingle();
        classroomId = defRoom?.classroom_id || "";
      }
      if (!classroomId) {
        return jsonResponse({ error: "No active classroom available." }, 400);
      }

      const { data: inserted, error: insErr } = await supabase
        .from("timetable_slots")
        .insert({
          offering_id: offeringId,
          classroom_id: classroomId,
          day_of_week: dayOfWeek,
          start_time: startTime,
          end_time: endTime,
          is_active: true,
        })
        .select("slot_id")
        .single();
      if (insErr || !inserted) {
        return jsonResponse({ error: insErr?.message || "Failed to create timetable slot" }, 400);
      }

      await supabase.rpc("sync_and_finalize_live_sessions").catch(() => {});

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "CREATE_TIMETABLE_SLOT",
        target_entity: "timetable_slots",
        target_id: inserted.slot_id,
        payload: { offering_id: offeringId, classroom_id: classroomId, day_of_week: dayOfWeek, start_time: startTime, end_time: endTime },
      });

      return jsonResponse({ success: true, slot_id: inserted.slot_id });
    }

    if (action === "update_timetable_slot") {
      const slotId = String(payload.slotId || "").trim();
      const offeringId = String(payload.offeringId || "").trim();
      const classroomId = String(payload.classroomId || "").trim();
      const dayOfWeek = Number(payload.dayOfWeek || 1);
      const startTime = normalizeTime(payload.startTime);
      const endTime = normalizeTime(payload.endTime);

      if (!slotId || !offeringId || !classroomId || !startTime || !endTime || dayOfWeek < 1 || dayOfWeek > 7) {
        return jsonResponse({ error: "slotId, offeringId, classroomId, dayOfWeek, startTime, and endTime are required." }, 400);
      }
      if (endTime <= startTime) {
        return jsonResponse({ error: "End time must be after start time." }, 400);
      }

      const { error: updErr } = await supabase
        .from("timetable_slots")
        .update({
          offering_id: offeringId,
          classroom_id: classroomId,
          day_of_week: dayOfWeek,
          start_time: startTime,
          end_time: endTime,
        })
        .eq("slot_id", slotId);
      if (updErr) {
        return jsonResponse({ error: updErr.message }, 400);
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "UPDATE_TIMETABLE_SLOT",
        target_entity: "timetable_slots",
        target_id: slotId,
        payload: { offering_id: offeringId, classroom_id: classroomId, day_of_week: dayOfWeek, start_time: startTime, end_time: endTime },
      });

      return jsonResponse({ success: true, slot_id: slotId });
    }

    if (action === "remove_timetable_slot") {
      const slotId = String(payload.slotId || "").trim();
      if (!slotId) {
        return jsonResponse({ error: "slotId is required" }, 400);
      }

      const { error: delErr } = await supabase
        .from("timetable_slots")
        .update({ is_active: false })
        .eq("slot_id", slotId);
      if (delErr) {
        return jsonResponse({ error: delErr.message }, 400);
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "REMOVE_TIMETABLE_SLOT",
        target_entity: "timetable_slots",
        target_id: slotId,
        payload: { slot_id: slotId },
      });

      return jsonResponse({ success: true, slot_id: slotId });
    }

    // -------------------------------------------------------------------------
    // 6. Dated Lecture Sessions (Extra Classes, Weekends, Faculty Substitutions)
    // -------------------------------------------------------------------------
    if (action === "list_lecture_sessions") {
      const sessionDate = String(payload.sessionDate || "").trim();
      const startDate = String(payload.startDate || "").trim();
      const endDate = String(payload.endDate || "").trim();
      const offeringId = String(payload.offeringId || "").trim();
      const includeCancelled = Boolean(payload.includeCancelled ?? false);
      const limit = Math.min(200, Math.max(1, Number(payload.limit || 100)));

      if (sessionDate && sessionDate <= getTodayIstDate()) {
        await supabase.rpc("sync_and_finalize_live_sessions", { p_target_date: sessionDate });
      } else if (!sessionDate && !startDate && !endDate) {
        await supabase.rpc("sync_and_finalize_live_sessions");
      }

      let query = supabase
        .from("lecture_sessions")
        .select(`
          session_id,
          slot_id,
          offering_id,
          classroom_id,
          session_date,
          scheduled_start,
          scheduled_end,
          status,
          actual_faculty_id,
          created_at,
          course_offerings (
            offering_id,
            subjects (code, name),
            class_sections (name)
          ),
          faculty (
            faculty_id,
            users (full_name, email)
          ),
          classrooms (room_number, building)
        `)
        .order("session_date", { ascending: false })
        .order("scheduled_start", { ascending: true })
        .limit(limit);

      if (sessionDate) query = query.eq("session_date", sessionDate);
      if (startDate) query = query.gte("session_date", startDate);
      if (endDate) query = query.lte("session_date", endDate);
      if (offeringId) query = query.eq("offering_id", offeringId);
      if (!includeCancelled) query = query.neq("status", "CANCELLED");

      const { data: rows, error: listErr } = await query;
      if (listErr) {
        return jsonResponse({ error: listErr.message }, 400);
      }

      const sessions = (rows || [])
        .filter((r) => {
          const co = r.course_offerings as unknown as { subjects?: { code?: string } } | null;
          const code = String(co?.subjects?.code || "").toUpperCase();
          return !code.startsWith("21CS");
        })
        .map((r) => {
          const co = r.course_offerings as unknown as {
            subjects?: { code?: string; name?: string };
            class_sections?: { name?: string };
          } | null;
          const fac = r.faculty as unknown as { users?: { full_name?: string; email?: string } } | null;
          const room = r.classrooms as unknown as { room_number?: string; building?: string } | null;
          return {
            sessionId: r.session_id,
            slotId: r.slot_id,
            isManual: r.slot_id === null,
            offeringId: r.offering_id,
            subjectCode: co?.subjects?.code || "SUB",
            subjectName: co?.subjects?.name || "Subject",
            sectionName: co?.class_sections?.name || "5A",
            facultyId: r.actual_faculty_id || "",
            facultyName: fac?.users?.full_name || "Department Faculty",
            classroomId: r.classroom_id,
            roomNumber: room?.room_number || "CS-502",
            sessionDate: r.session_date,
            scheduledStart: r.scheduled_start,
            scheduledEnd: r.scheduled_end,
            status: r.status,
          };
        });

      return jsonResponse({ success: true, sessions });
    }

    if (action === "schedule_lecture_session") {
      let offeringId = String(payload.offeringId || "").trim();
      const subjectCode = String(payload.subjectCode || "").trim().toUpperCase().replace(/\s+/g, "");
      let facultyId = String(payload.facultyId || "").trim();
      let classroomId = String(payload.classroomId || "").trim();
      const sessionDate = String(payload.sessionDate || getTodayIstDate()).trim();
      const startTime = normalizeTime(payload.startTime);
      const endTime = normalizeTime(payload.endTime);
      const replaceConflicting = payload.replaceConflicting !== false;
      const allowParallel = Boolean(payload.allowParallel ?? false);

      if (!/^\d{4}-\d{2}-\d{2}$/.test(sessionDate) || !startTime || !endTime) {
        return jsonResponse({ error: "Valid sessionDate (YYYY-MM-DD), startTime, and endTime are required." }, 400);
      }
      if (endTime <= startTime) {
        return jsonResponse({ error: "End time must be after start time." }, 400);
      }

      if (!offeringId && subjectCode) {
        const { data: activeOffs } = await supabase
          .from("course_offerings")
          .select("offering_id, primary_faculty_id, subjects!inner(code)")
          .eq("is_active", true)
          .eq("is_fixture", false);
        const matchOff = (activeOffs || []).find((o) => {
          const sObj = o.subjects as unknown as { code?: string };
          return String(sObj?.code || "").toUpperCase().replace(/\s+/g, "") === subjectCode;
        });
        if (matchOff) {
          offeringId = matchOff.offering_id;
          if (!facultyId && matchOff.primary_faculty_id) facultyId = matchOff.primary_faculty_id;
        }
      }

      if (!offeringId) {
        return jsonResponse({ error: "Valid offeringId or active subjectCode is required." }, 400);
      }

      const { data: targetOffering } = await supabase
        .from("course_offerings")
        .select("offering_id, primary_faculty_id, subjects(code, name)")
        .eq("offering_id", offeringId)
        .maybeSingle();
      if (!targetOffering) {
        return jsonResponse({ error: "Selected course offering not found." }, 404);
      }
      if (!facultyId) {
        facultyId = targetOffering.primary_faculty_id || "";
      }
      if (!classroomId) {
        const { data: defRoom } = await supabase.from("classrooms").select("classroom_id").eq("is_active", true).limit(1).maybeSingle();
        classroomId = defRoom?.classroom_id || "";
      }
      if (!classroomId) {
        return jsonResponse({ error: "No active classroom available." }, 400);
      }

      if (sessionDate <= getTodayIstDate()) {
        await supabase.rpc("sync_and_finalize_live_sessions", { p_target_date: sessionDate });
      }

      const schedStart = `${sessionDate} ${startTime}+05:30`;
      const schedEnd = `${sessionDate} ${endTime}+05:30`;
      const schedStartIso = new Date(`${sessionDate}T${startTime}+05:30`).toISOString();
      const schedEndIso = new Date(`${sessionDate}T${endTime}+05:30`).toISOString();
      const reqStatus = String(payload.status || "").trim().toUpperCase();
      const nextStatus = ["SCHEDULED", "IN_PROGRESS", "COMPLETED"].includes(reqStatus)
        ? reqStatus
        : computeSessionStatusForWindow(sessionDate, startTime, endTime);

      const { data: sameDayRows } = await supabase
        .from("lecture_sessions")
        .select("session_id, offering_id, classroom_id, scheduled_start, scheduled_end, status, course_offerings(subjects(code, name))")
        .eq("session_date", sessionDate)
        .neq("status", "CANCELLED");

      const exactExisting = (sameDayRows || []).find(
        (r) =>
          r.offering_id === offeringId &&
          new Date(String(r.scheduled_start)).toISOString() === schedStartIso
      );
      if (exactExisting) {
        const { error: updErr } = await supabase
          .from("lecture_sessions")
          .update({
            actual_faculty_id: facultyId || null,
            classroom_id: classroomId,
            scheduled_end: schedEnd,
            status: nextStatus,
          })
          .eq("session_id", exactExisting.session_id);
        if (updErr) return jsonResponse({ error: updErr.message }, 400);

        await supabase.from("audit_ledger").insert({
          actor_id: actor.actorId,
          action_type: "SCHEDULE_LECTURE_SESSION",
          target_entity: "lecture_sessions",
          target_id: exactExisting.session_id,
          payload: { mode: "updated_existing", offering_id: offeringId, faculty_id: facultyId, session_date: sessionDate, start_time: startTime, end_time: endTime, status: nextStatus },
        });
        return jsonResponse({ success: true, session_id: exactExisting.session_id, updated: true, replaced_session_ids: [], status: nextStatus });
      }

      const overlaps = (sameDayRows || []).filter((r) => {
        if (r.classroom_id !== classroomId) return false;
        const rStart = new Date(String(r.scheduled_start)).toISOString();
        const rEnd = new Date(String(r.scheduled_end)).toISOString();
        return rStart < schedEndIso && rEnd > schedStartIso;
      });

      const replacedIds: string[] = [];
      if (overlaps.length > 0 && !allowParallel) {
        if (!replaceConflicting) {
          return jsonResponse({ error: "CONFLICTING_SESSION", conflicts: overlaps }, 409);
        }
        for (const c of overlaps) {
          await supabase.from("lecture_sessions").update({ status: "CANCELLED" }).eq("session_id", c.session_id);
          replacedIds.push(String(c.session_id));
        }
      }

      const { data: insertedSess, error: insErr } = await supabase
        .from("lecture_sessions")
        .insert({
          slot_id: null,
          offering_id: offeringId,
          classroom_id: classroomId,
          session_date: sessionDate,
          scheduled_start: schedStart,
          scheduled_end: schedEnd,
          status: nextStatus,
          actual_faculty_id: facultyId || null,
        })
        .select("session_id")
        .single();

      if (insErr || !insertedSess) {
        return jsonResponse({ error: insErr?.message || "Failed to schedule class session." }, 400);
      }

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "SCHEDULE_LECTURE_SESSION",
        target_entity: "lecture_sessions",
        target_id: insertedSess.session_id,
        payload: {
          offering_id: offeringId,
          faculty_id: facultyId,
          classroom_id: classroomId,
          session_date: sessionDate,
          start_time: startTime,
          end_time: endTime,
          status: nextStatus,
          replaced_session_ids: replacedIds,
          allow_parallel: allowParallel,
        },
      });

      return jsonResponse({
        success: true,
        session_id: insertedSess.session_id,
        status: nextStatus,
        replaced_session_ids: replacedIds,
      });
    }

    if (action === "update_lecture_session") {
      const sessionId = String(payload.sessionId || "").trim();
      if (!sessionId) return jsonResponse({ error: "sessionId is required" }, 400);

      const { data: existing } = await supabase
        .from("lecture_sessions")
        .select("session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status")
        .eq("session_id", sessionId)
        .maybeSingle();
      if (!existing) return jsonResponse({ error: "Lecture session not found." }, 404);

      const updates: Record<string, unknown> = {};
      if (payload.offeringId) updates.offering_id = String(payload.offeringId).trim();
      if (payload.facultyId !== undefined) updates.actual_faculty_id = payload.facultyId ? String(payload.facultyId).trim() : null;
      if (payload.classroomId) updates.classroom_id = String(payload.classroomId).trim();
      if (payload.status && ["SCHEDULED", "IN_PROGRESS", "COMPLETED", "CANCELLED"].includes(String(payload.status).toUpperCase())) {
        updates.status = String(payload.status).toUpperCase();
      }
      const nextDate = String(payload.sessionDate || existing.session_date).trim();
      const nextStart = normalizeTime(payload.startTime);
      const nextEnd = normalizeTime(payload.endTime);
      if (payload.sessionDate) updates.session_date = nextDate;
      if (nextStart) updates.scheduled_start = `${nextDate} ${nextStart}+05:30`;
      if (nextEnd) updates.scheduled_end = `${nextDate} ${nextEnd}+05:30`;

      const { error: updErr } = await supabase.from("lecture_sessions").update(updates).eq("session_id", sessionId);
      if (updErr) return jsonResponse({ error: updErr.message }, 400);

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "UPDATE_LECTURE_SESSION",
        target_entity: "lecture_sessions",
        target_id: sessionId,
        payload: updates,
      });

      return jsonResponse({ success: true, session_id: sessionId });
    }

    if (action === "cancel_lecture_session") {
      const sessionId = String(payload.sessionId || "").trim();
      const confirmWithAttendance = Boolean(payload.confirmWithAttendance ?? false);
      if (!sessionId) return jsonResponse({ error: "sessionId is required" }, 400);

      const { count: attCount } = await supabase
        .from("final_attendance_records")
        .select("record_id", { count: "exact", head: true })
        .eq("session_id", sessionId)
        .in("status", ["PRESENT", "LATE", "EXCUSED"]);

      if ((attCount || 0) > 0 && !confirmWithAttendance) {
        return jsonResponse(
          {
            error: "CONFIRMATION_REQUIRED",
            requiresConfirmation: true,
            attendanceCount: attCount,
            message: `This session already has ${attCount} non-absent attendance record(s). Confirm cancellation explicitly to proceed.`,
          },
          409
        );
      }

      const { error: cancelErr } = await supabase
        .from("lecture_sessions")
        .update({ status: "CANCELLED" })
        .eq("session_id", sessionId);
      if (cancelErr) return jsonResponse({ error: cancelErr.message }, 400);

      await supabase.from("audit_ledger").insert({
        actor_id: actor.actorId,
        action_type: "CANCEL_LECTURE_SESSION",
        target_entity: "lecture_sessions",
        target_id: sessionId,
        payload: { session_id: sessionId, had_attendance_count: attCount || 0 },
      });

      return jsonResponse({ success: true, session_id: sessionId });
    }

    // -------------------------------------------------------------------------
    // 7. Admin Directory Overview (for Admin Portal & Verified Admin Agent)
    // -------------------------------------------------------------------------
    if (action === "admin_overview_directory") {
      const auditLimit = Math.min(100, Math.max(1, Number(payload.limit || 25)));
      const [stuRes, facRes, offRes, slotRes, roomRes, bioRes, auditRes] = await Promise.all([
        supabase
          .from("students")
          .select("student_id, usn, current_semester, is_active, users!inner(full_name, email, is_active)")
          .eq("is_active", true)
          .order("usn", { ascending: true }),
        supabase
          .from("faculty")
          .select("faculty_id, employee_code, designation, is_active, users!inner(full_name, email, is_active)")
          .order("employee_code", { ascending: true }),
        supabase
          .from("course_offerings")
          .select("offering_id, primary_faculty_id, section_id, subjects(code, name, credits, min_attendance_percentage), class_sections(name), faculty:faculty!course_offerings_primary_faculty_id_fkey(users(full_name))")
          .eq("is_active", true)
          .eq("is_fixture", false),
        supabase
          .from("timetable_slots")
          .select("slot_id, day_of_week, start_time, end_time, offering_id, classroom_id, course_offerings(subjects(code, name)), classrooms(room_number)")
          .eq("is_active", true)
          .order("day_of_week", { ascending: true })
          .order("start_time", { ascending: true }),
        supabase
          .from("classrooms")
          .select("classroom_id, room_number, building")
          .eq("is_active", true),
        supabase
          .from("student_biometrics")
          .select("usn, student_name, student_email, enrolled_poses_count, is_active, enrolled_at"),
        supabase
          .from("audit_ledger")
          .select("audit_id, action_type, target_entity, target_id, created_at, payload")
          .order("created_at", { ascending: false })
          .limit(auditLimit),
      ]);

      return jsonResponse({
        success: true,
        students: (stuRes.data || []).filter((s) => !String(s.usn || "").startsWith("1MS21CS")),
        faculty: facRes.data || [],
        offerings: offRes.data || [],
        timetable_slots: slotRes.data || [],
        classrooms: roomRes.data || [],
        biometrics: bioRes.data || [],
        recent_audits: auditRes.data || [],
      });
    }

    return jsonResponse({ error: `Unsupported action: ${action}` }, 400);
  } catch (err) {
    return jsonResponse({ error: err instanceof Error ? err.message : "Unknown identity-admin error" }, 500);
  }
});
