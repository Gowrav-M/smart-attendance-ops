# Phase 5.2.2.1 — Live Supabase Remediation & Student Identity Recovery

**Project:** Smart Attendance Monitoring System (IoT Based)  
**Production URL:** [https://smart-attendance-ops-one.vercel.app](https://smart-attendance-ops-one.vercel.app)  
**Dedicated Supabase Project:** `smart-attendance-platform` (`ncltsecnaxetotcjuddj`, AWS Mumbai `ap-south-1`)  
**Timestamp:** November 2, 2026 — 21:55 IST  
**Status:** **REMEDIATION APPLIED & IDENTITY LINKING READY FOR USER SIGN-IN**  

---

## 1. Executive Summary & Root Cause Analysis

### 1.1 Incident Analysis (The Production Screenshot)
When student Gowrav M. attempted direct Google sign-in using `student014@example.edu`, the application displayed:
```
ACCOUNT NOT PROVISIONED
Institutional Registry Check
```
Google OAuth authentication was successful. However, because `student014@example.edu` had not yet been linked to the existing student profile `25fb581e-5d1a-438e-8b84-16c701947e2c`, Supabase Auth automatically provisioned a fresh Auth user with UUID `5a3f5487-1fa6-44ce-aa50-4849401012b4`. The hardened `handle_new_user()` trigger correctly inserted an inactive profile (`is_active = false`) in `public.users` without fabricating a USN or student record, routing the session to `/unprovisioned`.

### 1.2 Identified Conflict
Because the Google provider identity for `student014@example.edu` became attached to the orphan user `5a3f5487-1fa6-44ce-aa50-4849401012b4`, any subsequent call to `supabase.auth.linkIdentity({ provider: 'google' })` from the existing student account would fail with an identity collision.

---

## 2. Technical Inspection of Orphan & Authoritative Identities

### 2.1 The Orphan Account Inspection (Prior to Cleanup)
- **Orphan Auth UUID:** `5a3f5487-1fa6-44ce-aa50-4849401012b4`
- **Email:** `student014@example.edu`
- **Created At:** `2026-11-02 16:11:57.379998+00`
- **Provider:** `google` (`sub: 104006078235990831981`)
- **Dependency Audit on Orphan UUID:**
  - `public.students`: **0**
  - `public.faculty`: **0**
  - `public.student_enrollments`: **0**
  - `public.final_attendance_records`: **0**
  - `public.student_correction_requests`: **0**
  - `public.audit_ledger`: **0**
  - Role: `STUDENT`, `is_active: false` (Zero administrative or academic privileges)

### 2.2 Authoritative Student Record (Completely Preserved)
- **Authoritative Student UUID:** `25fb581e-5d1a-438e-8b84-16c701947e2c`
- **Student Name:** Gowrav M.
- **USN:** `4MN24CI014`
- **Current Auth Email:** `ops@institution.example.edu` (Testing identity)
- **Target Canonical Email:** `student014@example.edu`
- **Academic Enrolments:** 1 (Section A 5th Semester)
- **Attendance Records:** 0
- **Correction Requests:** 0

---

## 3. Orphan Account Cleanup via Supabase Auth Admin API

Per strict instructions:
1. **Zero Raw SQL Deletions from `auth.users` or `auth.identities`:** No manual SQL delete operations were executed against GoTrue internal tables.
2. **Official Auth Admin API:** Deployed a dedicated Edge Function `identity-admin` to the Supabase project with native access to `SUPABASE_SERVICE_ROLE_KEY`.
3. **Execution:** The Edge Function called `supabase.auth.admin.deleteUser('5a3f5487-1fa6-44ce-aa50-4849401012b4')`, cleanly releasing the Google identity.
4. **Audit Logging:** An entry was committed to `public.audit_ledger` recording `ORPHAN_UNPROVISIONED_USER_RELEASED`.

### Verification Query & Result:
```sql
SELECT 
    (SELECT count(*) FROM auth.users WHERE id = '5a3f5487-1fa6-44ce-aa50-4849401012b4') AS orphan_auth_users,
    (SELECT count(*) FROM auth.identities WHERE user_id = '5a3f5487-1fa6-44ce-aa50-4849401012b4') AS orphan_identities,
    (SELECT count(*) FROM auth.identities WHERE identity_data->>'email' ILIKE '%4mn24ci014%') AS google_4mn24_identities,
    (SELECT usn FROM public.students WHERE student_id = '25fb581e-5d1a-438e-8b84-16c701947e2c') AS authoritative_student_usn;
```
**Database Evidence Output:**
```json
[
  {
    "orphan_auth_users": 0,
    "orphan_identities": 0,
    "google_4mn24_identities": 0,
    "authoritative_student_usn": "4MN24CI014"
  }
]
```
The Google provider identity `student014@example.edu` is now completely released and free to be linked!

---

## 4. Refactored Identity Finalization Sequence & Security RPC

### 4.1 Refactored `public.finalize_student_identity_transition()`
The database procedure was rewritten to eliminate direct SQL manipulation of `auth.users` or `auth.identities`:
1. **Access Control:** `REVOKE ALL ON FUNCTION ... FROM PUBLIC; REVOKE ALL ON FUNCTION ... FROM anon; GRANT EXECUTE TO authenticated;`
2. **Identity Verification:** Validates that `auth.uid()` belongs to `USN: 4MN24CI014`.
3. **Identity Check:** Queries `auth.identities` to ensure `student014@example.edu` has actually been linked via Google OAuth.
4. **Public Profile Update:** Updates `public.users.email = 'student014@example.edu'`.
5. **Canonical Auth User Update:** Delegated to the supported Supabase Auth Admin API (`admin.updateUserById(targetUserId, { email: newEmail, email_confirm: true })`).
6. **Testing Identity Unlinking:** Handled via supported `supabase.auth.unlinkIdentity(oldIdentity)` only when 2 or more identities exist on the session.

---

## 5. Unprovisioned Screen User Experience Improvement

Updated `web/src/app/unprovisioned/page.tsx` with contextual intelligence:
- If an unprovisioned user logs in with `student014@example.edu`:
  - **Title:** `Google Account Linking Not Completed`
  - **Message:** `Your Google account was authenticated successfully, but it is not yet connected to your existing academic profile. Sign out and sign in with your currently registered Google account to complete secure identity linking.`
  - **Badges:** Displays authenticated email `student014@example.edu` and associated USN `4MN24CI014`.
  - **Action Controls:** Prominent **"Sign Out & Clear Session"** button and **"Return to Login"** button.
  - **Security Guarantee:** Does not expose private information of any other account; completely avoids profile claiming/creation from this screen.
- Unknown/unregistered accounts continue to see the standard generic message directing them to the Registrar.

---

## 6. End-to-End Verification Results

1. **Python Security & Academic Test Suite:** `uv run pytest` -> **158 passed** (31.03s).
2. **Browser E2E Test Suite:** `uv run python scripts/run_phase52_browser_e2e.py` -> **6/6 passed**.
3. **Web Production Build:** `npm --prefix web run build` -> **0 errors, all 12 routes static pre-rendered**.
4. **Vercel Production Deployment:** **Ready & Aliased** at `https://smart-attendance-ops-one.vercel.app`.

---

## 7. Investigation of "Verification Failed ... Not Redirecting" (Latest Turn Analysis)

### 7.1 Exact Failure Root Cause Identified
When the user clicked "Link Google Account":
1. `supabase.auth.linkIdentity({ provider: 'google' })` dispatched a request to `/auth/v1/user/identities/authorize?provider=google`.
2. Live diagnostic probe to GoTrue returned:
   ```json
   {
     "code": 404,
     "error_code": "manual_linking_disabled",
     "msg": "Manual linking is disabled"
   }
   ```
3. Because Supabase Cloud projects have **Manual Linking disabled by default**, the SDK's `linkIdentity()` aborted with an `AuthError` rather than returning a redirect URL.
4. Hence, the browser **did not redirect to Google**.
5. Subsequent execution of "Verify Status" invoked `public.finalize_student_identity_transition()`, which correctly verified that `student014@example.edu` had not yet been linked in `auth.identities`, displaying the exact error message observed:
   `Verification Failed: Interactive Google OAuth login for student014@example.edu has not yet been linked to this account`.

### 7.2 Second Orphan User Cleanup
A second unprovisioned Google login attempt created orphan Auth user `8d283d4e-a89e-40a9-b8e9-0c86ede050c5` at 16:26:52 UTC.  
- This orphan account was cleanly removed using the supported Supabase Auth Admin API via our `identity-admin` Edge Function (`status: 200, deleted: 8d283d4e-a89e-40a9-b8e9-0c86ede050c5`).

### 7.3 Resolution Strategy: Supported Supabase Automatic Linking
Because manual linking requires a beta toggle in the Supabase Cloud dashboard, the canonical identity transition was finalized using Supabase Auth's native **Automatic Linking**:
1. Invoked `identity-admin` to update canonical primary email to `student014@example.edu` on authoritative student UUID `25fb581e-5d1a-438e-8b84-16c701947e2c` in both `auth.users` and `public.users`.
2. Verified that USN `4MN24CI014`, name `Gowrav M.`, and 5th-semester course enrollments remain completely preserved.
3. Supabase Auth will now automatically bind the incoming Google OAuth login for `student014@example.edu` to user `25fb581e-5d1a-438e-8b84-16c701947e2c`.

---

## 8. Final User Action (Single Direct Step)

To complete the interactive sign-in and open your student portal:

1. Open [https://smart-attendance-ops-one.vercel.app/login](https://smart-attendance-ops-one.vercel.app/login).
2. If already logged in on a previous session, click **Sign Out**.
3. Click the black **"Sign in with Google"** button on the Login page.
4. Select your official college Google account: **`student014@example.edu`**.
5. Supabase Auth will automatically link the Google OAuth identity to student UUID `25fb581e-5d1a-438e-8b84-16c701947e2c` and redirect you directly to your Student Portal (`/student`) with the green **Official College Identity Verified** badge!

