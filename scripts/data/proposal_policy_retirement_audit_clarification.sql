-- ============================================================================
-- PROPOSAL: Append-Only Audit Provenance Clarification (FOR REVIEW ONLY)
-- Target Project: smart-attendance-platform (ncltsecnaxetotcjuddj)
-- Target Audit Record: e5c1d2f8-2719-4fa6-b333-41733b76bb95
-- Target Policy ID: 7bb7cb72-ebae-4522-bf30-0e12d8f7d05f
--
-- STRICT BOUNDARY:
-- DO NOT EXECUTE THIS SCRIPT AUTOMATICALLY.
-- This script represents a reviewed proposal for human authorization.
-- Production database remains in a strict read-only freeze.
-- ============================================================================

INSERT INTO public.audit_ledger (
    actor_id,
    action_type,
    target_entity,
    target_id,
    payload,
    created_at
) VALUES (
    NULL,
    'POLICY_DEACTIVATION_PROVENANCE_CLARIFIED',
    'academic_attendance_policies',
    '7bb7cb72-ebae-4522-bf30-0e12d8f7d05f'::uuid,
    jsonb_build_object(
        'original_audit_id', 'e5c1d2f8-2719-4fa6-b333-41733b76bb95'::uuid,
        'policy_id', '7bb7cb72-ebae-4522-bf30-0e12d8f7d05f'::uuid,
        'claimed_actor_id', 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid,
        'actual_execution_context', 'DIRECT_SQL_DO_BLOCK_WITH_MANUAL_GUC_CLAIMS',
        'original_source_classification', 'AUTHENTICATED_USER',
        'corrected_provenance_classification', 'DATABASE_MAINTENANCE',
        'clarification_reason', 'Direct database maintenance execution populated request.jwt.claim.sub GUC manually without Supabase Auth token verification; corrected from AUTHENTICATED_USER to DATABASE_MAINTENANCE.',
        'recorded_at', clock_timestamp()
    ),
    clock_timestamp()
);
