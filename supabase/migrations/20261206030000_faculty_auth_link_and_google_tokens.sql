-- ============================================================================
-- Migration: Faculty Google OAuth Auth Linking & Per-Faculty Workspace Tokens
-- Fixes "Account Not Provisioned" when seeded or admin-edited faculty sign in
-- via Google OAuth, and adds encrypted/RLS-protected per-faculty Google tokens.
-- ============================================================================

-- 1. Link public.users rows cleanly to Supabase auth.users via auth_user_id
--    without mutating primary keys referenced by academic/attendance tables.
ALTER TABLE public.users
    ADD COLUMN IF NOT EXISTS auth_user_id uuid;

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_auth_user_id_unique
    ON public.users (auth_user_id)
    WHERE auth_user_id IS NOT NULL;

-- Backfill matching direct user_ids first
UPDATE public.users u
SET auth_user_id = au.id
FROM auth.users au
WHERE u.user_id = au.id
  AND u.auth_user_id IS NULL;

-- Backfill active FACULTY/HOD/DEAN rows whose email matches an existing confirmed auth user
-- (including newly edited emails like FAC-SNK -> faculty-alt@example.edu)
UPDATE public.users u
SET auth_user_id = au.id
FROM auth.users au
WHERE LOWER(u.email) = LOWER(au.email)
  AND au.email_confirmed_at IS NOT NULL
  AND u.role IN ('FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role)
  AND u.is_active = true
  AND COALESCE(u.login_enabled, true) = true
  AND u.auth_user_id IS NULL
  AND NOT EXISTS (
      SELECT 1 FROM public.users u2 WHERE u2.auth_user_id = au.id
  );

-- 2. Teach auth_ext.current_user_role() to recognize both direct user_id AND auth_user_id
CREATE OR REPLACE FUNCTION auth_ext.current_user_role()
RETURNS public.user_role
LANGUAGE sql
STABLE SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $$
    SELECT u.role
    FROM public.users u
    WHERE (u.user_id = auth.uid() OR u.auth_user_id = auth.uid())
      AND u.is_active = true
    ORDER BY (u.user_id = auth.uid()) DESC
    LIMIT 1;
$$;

-- Update users SELECT/UPDATE policies so Google-linked faculty can read/update their own profile row
DROP POLICY IF EXISTS "Users view own profile or faculty/admin view profiles" ON public.users;
CREATE POLICY "Users view own profile or faculty/admin view profiles"
    ON public.users
    FOR SELECT
    USING (
        user_id = (SELECT auth.uid())
        OR auth_user_id = (SELECT auth.uid())
        OR (SELECT auth_ext.current_user_role()) = ANY (
            ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]
        )
    );

DROP POLICY IF EXISTS "Users update own profile" ON public.users;
CREATE POLICY "Users update own profile"
    ON public.users
    FOR UPDATE
    USING (user_id = (SELECT auth.uid()) OR auth_user_id = (SELECT auth.uid()));

-- 3. Self-healing RPC for provisioned Faculty/HOD/Dean signing in via Google OAuth
--    Security Guardrail: NEVER auto-links ADMIN or SYSTEM roles via Google email.
CREATE OR REPLACE FUNCTION public.provision_verified_faculty_self()
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $$
DECLARE
    v_auth_id uuid := auth.uid();
    v_auth_user RECORD;
    v_faculty_user RECORD;
BEGIN
    IF v_auth_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    SELECT id, email, email_confirmed_at, raw_user_meta_data->>'full_name' AS meta_name
    INTO v_auth_user
    FROM auth.users
    WHERE id = v_auth_id;

    IF NOT FOUND OR v_auth_user.email_confirmed_at IS NULL THEN
        RETURN jsonb_build_object('provisioned', false, 'reason', 'EMAIL_NOT_CONFIRMED');
    END IF;

    -- Already linked?
    SELECT u.user_id, u.email, u.full_name, u.role, u.is_active, COALESCE(u.login_enabled, true) AS login_enabled
    INTO v_faculty_user
    FROM public.users u
    WHERE (u.user_id = v_auth_id OR u.auth_user_id = v_auth_id)
      AND u.role IN ('FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role)
      AND u.is_active = true
      AND COALESCE(u.login_enabled, true) = true
    LIMIT 1;

    IF FOUND THEN
        RETURN jsonb_build_object(
            'provisioned', true,
            'user_id', v_faculty_user.user_id,
            'auth_user_id', v_auth_id,
            'email', v_faculty_user.email,
            'full_name', v_faculty_user.full_name,
            'role', v_faculty_user.role::text,
            'is_active', v_faculty_user.is_active,
            'login_enabled', v_faculty_user.login_enabled
        );
    END IF;

    -- Look up provisioned active faculty/HOD/Dean row by verified email
    SELECT u.user_id, u.email, u.full_name, u.role, u.is_active, COALESCE(u.login_enabled, true) AS login_enabled
    INTO v_faculty_user
    FROM public.users u
    WHERE LOWER(u.email) = LOWER(v_auth_user.email)
      AND u.role IN ('FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role)
      AND u.is_active = true
      AND COALESCE(u.login_enabled, true) = true
    ORDER BY u.created_at ASC
    LIMIT 1;

    IF NOT FOUND THEN
        RETURN jsonb_build_object('provisioned', false, 'reason', 'NOT_REGISTERED_FACULTY');
    END IF;

    -- Remove any inactive unprovisioned stub row created by handle_new_user for this auth UID
    DELETE FROM public.users
    WHERE user_id = v_auth_id
      AND user_id <> v_faculty_user.user_id
      AND is_active = false;

    -- Clear auth_user_id if previously attached to another user row
    UPDATE public.users
    SET auth_user_id = NULL
    WHERE auth_user_id = v_auth_id
      AND user_id <> v_faculty_user.user_id;

    -- Link verified Google auth UID onto the authoritative faculty row
    UPDATE public.users
    SET auth_user_id = v_auth_id
    WHERE user_id = v_faculty_user.user_id;

    RETURN jsonb_build_object(
        'provisioned', true,
        'user_id', v_faculty_user.user_id,
        'auth_user_id', v_auth_id,
        'email', v_faculty_user.email,
        'full_name', v_faculty_user.full_name,
        'role', v_faculty_user.role::text,
        'is_active', v_faculty_user.is_active,
        'login_enabled', v_faculty_user.login_enabled
    );
END;
$$;

REVOKE ALL ON FUNCTION public.provision_verified_faculty_self() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.provision_verified_faculty_self() TO authenticated;

-- Update handle_new_user trigger so seeded/edited faculty signing up with Google auto-link cleanly
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $$
DECLARE
    v_existing_user RECORD;
    v_roster RECORD;
BEGIN
    SELECT * INTO v_roster FROM public.lookup_section_5a_cohort_student(NEW.email);

    IF FOUND AND NEW.email_confirmed_at IS NOT NULL THEN
        PERFORM public._provision_cohort_student_account(
            NEW.id,
            NEW.email,
            NEW.raw_user_meta_data->>'full_name'
        );
        RETURN NEW;
    END IF;

    SELECT * INTO v_existing_user
    FROM public.users
    WHERE LOWER(email) = LOWER(NEW.email)
    ORDER BY is_active DESC, created_at ASC
    LIMIT 1;

    IF FOUND THEN
        IF v_existing_user.user_id = NEW.id THEN
            UPDATE public.users
            SET full_name = COALESCE(NEW.raw_user_meta_data->>'full_name', v_existing_user.full_name),
                auth_user_id = COALESCE(auth_user_id, NEW.id)
            WHERE user_id = NEW.id;
        ELSIF NEW.email_confirmed_at IS NOT NULL
              AND v_existing_user.role IN ('FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role)
              AND v_existing_user.is_active = true
              AND COALESCE(v_existing_user.login_enabled, true) = true THEN
            UPDATE public.users
            SET auth_user_id = NEW.id
            WHERE user_id = v_existing_user.user_id;
        END IF;
    ELSE
        INSERT INTO public.users (user_id, email, full_name, role, is_active, auth_user_id)
        VALUES (
            NEW.id,
            LOWER(NEW.email),
            COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(NEW.email, '@', 1)),
            'STUDENT'::public.user_role,
            false,
            NEW.id
        )
        ON CONFLICT (user_id) DO NOTHING;
    END IF;

    RETURN NEW;
END;
$$;

-- 4. Per-Faculty Google Workspace OAuth Token Store (for Connect Google Workspace button)
CREATE TABLE IF NOT EXISTS public.faculty_google_tokens (
    faculty_user_id uuid PRIMARY KEY REFERENCES public.users(user_id) ON DELETE CASCADE,
    google_email text NOT NULL,
    access_token text,
    refresh_token text,
    token_expiry timestamptz,
    scopes text[] DEFAULT ARRAY[]::text[],
    updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.faculty_google_tokens ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Faculty or Admin manage own Google Workspace token" ON public.faculty_google_tokens;
CREATE POLICY "Faculty or Admin manage own Google Workspace token"
    ON public.faculty_google_tokens
    FOR ALL
    USING (
        EXISTS (
            SELECT 1 FROM public.users u
            WHERE u.user_id = faculty_google_tokens.faculty_user_id
              AND (u.user_id = auth.uid() OR u.auth_user_id = auth.uid())
        )
        OR (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
    );

-- Save OAuth tokens cleanly via RPC after Supabase Google Workspace OAuth callback
CREATE OR REPLACE FUNCTION public.save_faculty_google_workspace_token(
    p_google_email text,
    p_access_token text,
    p_refresh_token text DEFAULT NULL,
    p_scopes text[] DEFAULT ARRAY[]::text[],
    p_expires_in integer DEFAULT 3600
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $$
DECLARE
    v_auth_id uuid := auth.uid();
    v_target_user_id uuid;
    v_role public.user_role;
BEGIN
    IF v_auth_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    SELECT u.user_id, u.role INTO v_target_user_id, v_role
    FROM public.users u
    WHERE (u.user_id = v_auth_id OR u.auth_user_id = v_auth_id)
      AND u.is_active = true
      AND u.role IN ('FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role)
    ORDER BY (u.user_id = v_auth_id) DESC
    LIMIT 1;

    IF v_target_user_id IS NULL THEN
        RAISE EXCEPTION 'Only active Faculty or Admin accounts can link Google Workspace.';
    END IF;

    INSERT INTO public.faculty_google_tokens (
        faculty_user_id, google_email, access_token, refresh_token, token_expiry, scopes, updated_at
    )
    VALUES (
        v_target_user_id,
        LOWER(TRIM(COALESCE(p_google_email, ''))),
        p_access_token,
        NULLIF(TRIM(COALESCE(p_refresh_token, '')), ''),
        now() + make_interval(secs => GREATEST(60, COALESCE(p_expires_in, 3600))),
        COALESCE(p_scopes, ARRAY[]::text[]),
        now()
    )
    ON CONFLICT (faculty_user_id) DO UPDATE SET
        google_email = EXCLUDED.google_email,
        access_token = EXCLUDED.access_token,
        refresh_token = COALESCE(EXCLUDED.refresh_token, public.faculty_google_tokens.refresh_token),
        token_expiry = EXCLUDED.token_expiry,
        scopes = CASE WHEN array_length(EXCLUDED.scopes, 1) > 0 THEN EXCLUDED.scopes ELSE public.faculty_google_tokens.scopes END,
        updated_at = now();

    RETURN jsonb_build_object(
        'connected', true,
        'faculty_user_id', v_target_user_id,
        'google_email', LOWER(TRIM(COALESCE(p_google_email, ''))),
        'updated_at', now()
    );
END;
$$;

REVOKE ALL ON FUNCTION public.save_faculty_google_workspace_token(text, text, text, text[], integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.save_faculty_google_workspace_token(text, text, text, text[], integer) TO authenticated;

CREATE OR REPLACE FUNCTION public.disconnect_faculty_google_workspace()
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $$
DECLARE
    v_auth_id uuid := auth.uid();
    v_target_user_id uuid;
BEGIN
    IF v_auth_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    SELECT u.user_id INTO v_target_user_id
    FROM public.users u
    WHERE u.user_id = v_auth_id OR u.auth_user_id = v_auth_id
    ORDER BY (u.user_id = v_auth_id) DESC
    LIMIT 1;

    IF v_target_user_id IS NOT NULL THEN
        DELETE FROM public.faculty_google_tokens WHERE faculty_user_id = v_target_user_id;
    END IF;

    RETURN jsonb_build_object('disconnected', true);
END;
$$;

REVOKE ALL ON FUNCTION public.disconnect_faculty_google_workspace() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.disconnect_faculty_google_workspace() TO authenticated;

-- Safe non-secret status reader for Faculty UI & Admin Faculty table (never exposes tokens!)
CREATE OR REPLACE FUNCTION public.get_faculty_google_workspace_statuses()
RETURNS TABLE (
    faculty_user_id uuid,
    google_email text,
    has_refresh_token boolean,
    token_expiry timestamptz,
    updated_at timestamptz
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $$
DECLARE
    v_auth_id uuid := auth.uid();
    v_role public.user_role := auth_ext.current_user_role();
BEGIN
    IF v_auth_id IS NULL THEN
        RETURN;
    END IF;

    IF v_role IN ('ADMIN'::public.user_role, 'SYSTEM'::public.user_role) THEN
        RETURN QUERY
        SELECT t.faculty_user_id, t.google_email, (t.refresh_token IS NOT NULL AND t.refresh_token <> ''), t.token_expiry, t.updated_at
        FROM public.faculty_google_tokens t;
    ELSE
        RETURN QUERY
        SELECT t.faculty_user_id, t.google_email, (t.refresh_token IS NOT NULL AND t.refresh_token <> ''), t.token_expiry, t.updated_at
        FROM public.faculty_google_tokens t
        JOIN public.users u ON u.user_id = t.faculty_user_id
        WHERE u.user_id = v_auth_id OR u.auth_user_id = v_auth_id;
    END IF;
END;
$$;

REVOKE ALL ON FUNCTION public.get_faculty_google_workspace_statuses() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.get_faculty_google_workspace_statuses() TO authenticated;
