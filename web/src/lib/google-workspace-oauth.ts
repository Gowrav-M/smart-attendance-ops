import { supabase } from "./supabase";

export const GOOGLE_WORKSPACE_SCOPES = [
  "https://www.googleapis.com/auth/drive",
  "https://www.googleapis.com/auth/spreadsheets",
  "https://www.googleapis.com/auth/documents",
  "https://www.googleapis.com/auth/presentations",
  "https://www.googleapis.com/auth/calendar",
  "https://www.googleapis.com/auth/forms.body",
  "https://www.googleapis.com/auth/gmail.modify",
  "https://www.googleapis.com/auth/gmail.send",
].join(" ");

export interface FacultyGoogleWorkspaceStatus {
  faculty_user_id: string;
  google_email: string;
  has_refresh_token: boolean;
  token_expiry: string | null;
  updated_at: string | null;
}

export async function connectGoogleWorkspaceOAuth(returnPath = "/faculty", loginHint?: string): Promise<void> {
  if (typeof window === "undefined") return;
  const safePath = returnPath.startsWith("/") ? returnPath : "/faculty";
  const callbackUrl = `${window.location.origin}/auth/callback?gworkspace_connect=true&redirect=${encodeURIComponent(safePath)}`;

  const queryParams: Record<string, string> = {
    access_type: "offline",
    prompt: "consent",
  };
  if (loginHint && loginHint.trim()) {
    queryParams.login_hint = loginHint.trim().toLowerCase();
  }

  const { error } = await supabase.auth.signInWithOAuth({
    provider: "google",
    options: {
      redirectTo: callbackUrl,
      scopes: GOOGLE_WORKSPACE_SCOPES,
      queryParams,
    },
  });

  if (error) {
    throw new Error(error.message || "Failed to start Google Workspace authorization.");
  }
}

export async function disconnectGoogleWorkspaceOAuth(): Promise<boolean> {
  const { data, error } = await supabase.rpc("disconnect_faculty_google_workspace");
  if (error) {
    throw new Error(error.message || "Failed to disconnect Google Workspace.");
  }
  return Boolean(data);
}

export async function fetchGoogleWorkspaceStatuses(): Promise<FacultyGoogleWorkspaceStatus[]> {
  const { data, error } = await supabase.rpc("get_faculty_google_workspace_statuses");
  if (error || !Array.isArray(data)) {
    return [];
  }
  return data as FacultyGoogleWorkspaceStatus[];
}
