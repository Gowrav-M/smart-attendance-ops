"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import { MotionConfig } from "framer-motion";
import { UserProfile, UserRole, formatDepartmentLabel, formatDepartmentName } from "./types";
import { supabase } from "./supabase";
import { deriveUsnFromEmail, isRecognizedCollegeStudent, getCollegeStudentRecord } from "./vtu-usn";

interface AuthContextType {
  user: UserProfile | null;
  role: UserRole | null;
  isLoading: boolean;
  isCloudConnected: boolean;
  isUnprovisioned: boolean;
  unprovisionedEmail: string | null;
  signInWithEmail: (email: string, pass: string) => Promise<{ success: boolean; error?: string; role?: UserRole }>;
  resetPassword: (email: string) => Promise<{ success: boolean; error?: string }>;
  signOut: () => Promise<void>;
  refreshUserProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  role: null,
  isLoading: true,
  isCloudConnected: false,
  isUnprovisioned: false,
  unprovisionedEmail: null,
  signInWithEmail: async () => ({ success: false }),
  resetPassword: async () => ({ success: false }),
  signOut: async () => {},
  refreshUserProfile: async () => {},
});

export function persistSessionCookie(session: { access_token?: string; refresh_token?: string; expires_in?: number } | null) {
  if (typeof document === "undefined") return;
  const secureAttr = typeof window !== "undefined" && window.location.protocol === "https:" ? "; secure" : "";
  if (session?.access_token) {
    const maxAge = session.expires_in || 3600;
    document.cookie = `sb-access-token=${encodeURIComponent(session.access_token)}; path=/; max-age=${maxAge}; SameSite=Lax${secureAttr}`;
    if (session.refresh_token) {
      document.cookie = `sb-refresh-token=${encodeURIComponent(session.refresh_token)}; path=/; max-age=${maxAge * 24}; SameSite=Lax${secureAttr}`;
    }
  } else {
    document.cookie = `sb-access-token=; path=/; max-age=0; SameSite=Lax${secureAttr}`;
    document.cookie = `sb-refresh-token=; path=/; max-age=0; SameSite=Lax${secureAttr}`;
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [role, setRole] = useState<UserRole | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isCloudConnected, setIsCloudConnected] = useState(false);
  const [isUnprovisioned, setIsUnprovisioned] = useState(false);
  const [unprovisionedEmail, setUnprovisionedEmail] = useState<string | null>(null);

  const fetchProfile = useCallback(async (userId: string, email: string): Promise<UserProfile | null> => {
    try {
      // 1. Fetch authoritative role and profile from public.users by user_id or linked Google auth_user_id
      const { data: initialUser } = await supabase
        .from("users")
        .select("user_id, email, full_name, role, phone_number, is_active, login_enabled")
        .or(`user_id.eq.${userId},auth_user_id.eq.${userId}`)
        .maybeSingle();

      let dbUser = initialUser as (typeof initialUser & { login_enabled?: boolean }) | null;

      // Fallback: If not found by user_id, check email for verified students or explicitly provisioned/allowlisted faculty.
      // Strict Security Guardrail: Never auto-link ADMINISTRATOR via Google OAuth.
      const cleanEmail = email.toLowerCase().trim();
      const derivedUsn = deriveUsnFromEmail(cleanEmail);
      const isCollegeStudent = derivedUsn ? isRecognizedCollegeStudent(derivedUsn) : false;

      const demoFacultyAllowlist = (
        process.env.NEXT_PUBLIC_DEMO_FACULTY_EMAIL ||
        process.env.NEXT_PUBLIC_DEMO_FACULTY_GMAIL ||
        ""
      )
        .toLowerCase()
        .split(",")
        .map((e) => e.trim())
        .filter(Boolean);

      const isDemoFaculty =
        Boolean(cleanEmail) && demoFacultyAllowlist.includes(cleanEmail);

      if (!dbUser && cleanEmail) {
        const { data: emailUser } = await supabase
          .from("users")
          .select("user_id, email, full_name, role, phone_number, is_active, login_enabled")
          .eq("email", cleanEmail)
          .maybeSingle();

        if (emailUser) {
          if (emailUser.role === "ADMIN" || emailUser.role === "SYSTEM") {
            console.warn(`Blocked Google OAuth linking for privileged admin role: ${emailUser.role} (${email})`);
            return null;
          }
          if (
            emailUser.role === "FACULTY" ||
            emailUser.role === "STUDENT" ||
            emailUser.role === "HOD" ||
            emailUser.role === "DEAN"
          ) {
            dbUser = emailUser;
          }
        } else {
          try {
            const { data: provFac } = await supabase.rpc("provision_verified_faculty_self");
            const facObj = provFac as {
              provisioned?: boolean;
              user_id?: string;
              email?: string;
              full_name?: string;
              role?: string;
              is_active?: boolean;
              login_enabled?: boolean;
            } | null;
            if (facObj?.provisioned && facObj.user_id) {
              dbUser = {
                user_id: facObj.user_id,
                email: facObj.email || cleanEmail,
                full_name: facObj.full_name || "Faculty Member",
                role: (facObj.role as UserProfile["role"]) || "FACULTY",
                phone_number: null,
                is_active: facObj.is_active !== false,
                login_enabled: facObj.login_enabled !== false,
              };
            }
          } catch {
            // Non-blocking fallback for provisioned faculty members
          }
        }

        if (!dbUser && isDemoFaculty) {
          dbUser = {
            user_id: userId || "a65daeba-27c2-4795-9c1c-3522aa66dacf",
            email: cleanEmail,
            full_name: "Faculty Coordinator",
            role: "FACULTY",
            phone_number: null,
            is_active: true,
            login_enabled: true,
          };
        } else if (isCollegeStudent && derivedUsn) {
          const studentInfo = getCollegeStudentRecord(derivedUsn);
          const studentName = studentInfo?.name || derivedUsn;
          try {
            await supabase.rpc("provision_verified_student_self");
          } catch {
            // Non-blocking fallback for verified roster members
          }
          dbUser = {
            user_id: userId,
            email: cleanEmail,
            full_name: studentName,
            role: "STUDENT",
            phone_number: null,
            is_active: true,
            login_enabled: true,
          };
        }
      } else if (dbUser && isDemoFaculty && dbUser.role !== "ADMIN" && dbUser.role !== "SYSTEM") {
        dbUser.role = "FACULTY";
        dbUser.is_active = true;
      }

      if (dbUser && isCollegeStudent && derivedUsn && dbUser.role !== "ADMIN" && dbUser.role !== "SYSTEM") {
        // Respect Admin's explicit login_enabled = false even for college emails
        if (dbUser.login_enabled === false) {
          return null;
        }
        if (!dbUser.is_active) {
          try {
            await supabase.rpc("provision_verified_student_self");
          } catch {
            // Non-blocking fallback for verified roster members
          }
        }
        const studentInfo = getCollegeStudentRecord(derivedUsn);
        if (studentInfo?.name && (!dbUser.full_name || dbUser.full_name === derivedUsn)) {
          dbUser.full_name = studentInfo.name;
        }
        dbUser.role = "STUDENT";
        dbUser.is_active = true;
      }

      if (!dbUser || !dbUser.is_active || dbUser.login_enabled === false) {
        return null;
      }

      const assignedRole = dbUser.role as UserRole;
      let usn: string | undefined;
      let employeeCode: string | undefined;
      let deptCode = "CSE (AI & ML)";
      let deptName = "Computer Science & Engineering (AI & ML)";
      let semester: number | undefined;
      let section: string | undefined;

      // 2. Fetch role-specific academic metadata
      if (assignedRole === "STUDENT") {
        const { data: stuData } = await supabase
          .from("students")
          .select("usn, current_semester, department_id, departments(code, name)")
          .eq("student_id", dbUser.user_id)
          .maybeSingle();

        if (stuData) {
          usn = stuData.usn;
          semester = stuData.current_semester;
          const dept = stuData.departments as unknown as { code?: string; name?: string } | null;
          deptCode = formatDepartmentLabel(dept?.code);
          deptName = formatDepartmentName(dept?.name);
        }

        if (!usn && derivedUsn) {
          usn = derivedUsn;
          semester = 5;
          deptCode = "CSE (AI & ML)";
          deptName = "Computer Science & Engineering (AI & ML)";
        }

        // Fetch section if enrolled
        const { data: enrollData } = await supabase
          .from("student_enrollments")
          .select("class_sections(name)")
          .eq("student_id", dbUser.user_id)
          .limit(1)
          .maybeSingle();

        if (enrollData?.class_sections) {
          const sec = enrollData.class_sections as unknown as { name?: string };
          section = sec.name;
        }
      } else if (
        assignedRole === "FACULTY" ||
        assignedRole === "HOD" ||
        assignedRole === "DEAN"
      ) {
        const { data: facData } = await supabase
          .from("faculty")
          .select("employee_code, designation, department_id, departments(code, name)")
          .eq("faculty_id", dbUser.user_id)
          .maybeSingle();

        if (facData) {
          employeeCode = facData.employee_code;
          const dept = facData.departments as unknown as { code?: string; name?: string } | null;
          deptCode = formatDepartmentLabel(dept?.code);
          deptName = formatDepartmentName(dept?.name);
        }
      }

      const profile: UserProfile = {
        id: dbUser.user_id,
        email: dbUser.email || email,
        fullName: dbUser.full_name || email.split("@")[0],
        role: assignedRole,
        usn,
        employeeCode,
        departmentCode: deptCode,
        departmentName: deptName,
        semester,
        section,
      };

      return profile;
    } catch (e) {
      console.error("Error fetching user profile:", e);
      return null;
    }
  }, []);

  // Monitor auth state changes & initial session restoration
  useEffect(() => {
    let isMounted = true;

    async function initSession() {
      try {
        // Test connectivity
        const { error: pingError } = await supabase.from("departments").select("code").limit(1);
        if (isMounted) setIsCloudConnected(!pingError);

        const {
          data: { session },
        } = await supabase.auth.getSession();
        if (session?.user && isMounted) {
          persistSessionCookie(session);
          const profile = await fetchProfile(session.user.id, session.user.email || "");
          if (isMounted) {
            if (profile) {
              setUser(profile);
              setRole(profile.role);
              setIsUnprovisioned(false);
              setUnprovisionedEmail(null);
            } else {
              setUser(null);
              setRole(null);
              setIsUnprovisioned(true);
              setUnprovisionedEmail(session.user.email || null);
            }
          }
        } else if (isMounted) {
          persistSessionCookie(null);
          setUser(null);
          setRole(null);
          setIsUnprovisioned(false);
          setUnprovisionedEmail(null);
        }
      } catch (err) {
        console.error("Auth init error:", err);
      } finally {
        if (isMounted) setIsLoading(false);
      }
    }

    initSession();

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange(async (_event, session) => {
      if (session?.user) {
        persistSessionCookie(session);
        const profile = await fetchProfile(session.user.id, session.user.email || "");
        if (isMounted) {
          if (profile) {
            setUser(profile);
            setRole(profile.role);
            setIsUnprovisioned(false);
            setUnprovisionedEmail(null);
          } else {
            setUser(null);
            setRole(null);
            setIsUnprovisioned(true);
            setUnprovisionedEmail(session.user.email || null);
          }
          setIsLoading(false);
        }
      } else {
        persistSessionCookie(null);
        if (isMounted) {
          setUser(null);
          setRole(null);
          setIsUnprovisioned(false);
          setUnprovisionedEmail(null);
          setIsLoading(false);
        }
      }
    });

    return () => {
      isMounted = false;
      subscription.unsubscribe();
    };
  }, [fetchProfile]);

  const refreshUserProfile = async () => {
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (session?.user) {
      persistSessionCookie(session);
      const profile = await fetchProfile(session.user.id, session.user.email || "");
      if (profile) {
        setUser(profile);
        setRole(profile.role);
        setIsUnprovisioned(false);
        setUnprovisionedEmail(null);
      } else {
        setUser(null);
        setRole(null);
        setIsUnprovisioned(true);
        setUnprovisionedEmail(session.user.email || null);
      }
    }
  };

  const signInWithEmail = async (email: string, pass: string) => {
    setIsLoading(true);
    try {
      const { data, error } = await supabase.auth.signInWithPassword({
        email,
        password: pass,
      });

      if (error) {
        setIsLoading(false);
        return { success: false, error: error.message };
      }

      if (data.user && data.session) {
        persistSessionCookie(data.session);
        const profile = await fetchProfile(data.user.id, data.user.email || email);
        if (profile) {
          setUser(profile);
          setRole(profile.role);
          setIsUnprovisioned(false);
          setUnprovisionedEmail(null);
          setIsLoading(false);
          return { success: true, role: profile.role };
        } else {
          setUser(null);
          setRole(null);
          setIsUnprovisioned(true);
          setUnprovisionedEmail(data.user.email || email);
          setIsLoading(false);
          return { success: false, error: "Account is not enrolled in the university registry." };
        }
      }

      setIsLoading(false);
      return { success: false, error: "No user returned from authentication." };
    } catch (err: unknown) {
      setIsLoading(false);
      return { success: false, error: err instanceof Error ? err.message : "Authentication error" };
    }
  };

  const resetPassword = async (email: string) => {
    try {
      const { error } = await supabase.auth.resetPasswordForEmail(email, {
        redirectTo: typeof window !== "undefined" ? `${window.location.origin}/login?reset=true` : undefined,
      });
      if (error) return { success: false, error: error.message };
      return { success: true };
    } catch (err: unknown) {
      return { success: false, error: err instanceof Error ? err.message : "Password reset failed" };
    }
  };

  const signOut = async () => {
    try {
      await supabase.auth.signOut();
    } catch {
      // Ignore
    }
    persistSessionCookie(null);
    setUser(null);
    setRole(null);
    setIsUnprovisioned(false);
    setUnprovisionedEmail(null);
  };

  return (
    <MotionConfig reducedMotion="user">
      <AuthContext.Provider
        value={{
          user,
          role,
          isLoading,
          isCloudConnected,
          isUnprovisioned,
          unprovisionedEmail,
          signInWithEmail,
          resetPassword,
          signOut,
          refreshUserProfile,
        }}
      >
        {children}
      </AuthContext.Provider>
    </MotionConfig>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
