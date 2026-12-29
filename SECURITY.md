# Security Policy

## Reporting a Vulnerability

If you find a security issue, credential leak, RLS bypass, or biometric privacy flaw in this repository, please open a private security advisory on GitHub instead of filing a public issue:

`https://github.com/Gowrav-M/smart-attendance-ops/security/advisories/new`

Include reproduction steps, affected file paths, and impact. I will acknowledge reports within 48 hours and work on a patch before public disclosure.

## Design Boundaries

This system enforces four core security rules:

1. **Biometric vectors never leave the edge machine.**
   `app/services/cloud_sync_client.py` runs every outbound payload through a key firewall that raises `BiometricPrivacyViolationError` if a frame, crop, or raw embedding vector appears in a cloud sync payload.
2. **Templates are encrypted at rest and decrypted only in RAM.**
   Face embeddings (`float32[128]`) are encrypted with `AES-256-GCM` using keys derived via `HKDF-SHA256` and wrapped by Windows DPAPI (`app/core/dpapi.py`, `app/core/security/__init__.py`).
3. **Edge-to-cloud ingestion is authenticated.**
   The local SQLite WAL outbox signs attendance events with `HMAC-SHA256`. The Supabase Edge Function `edge-attendance-receiver` validates signatures and rejects forged or tampered records.
4. **Role and privilege separation.**
   Database access runs through 37 PostgreSQL Row Level Security (RLS) migrations. Admin routes require verified Supabase JWTs checked against `public.users` (`app/core/admin_auth.py`), and Google OAuth logins are explicitly blocked from linking to `ADMIN` or `SYSTEM` accounts.

## Public Repository Hygiene

- All classmate records, emails, and demo dashboards in this public repository use anonymized fixtures (`Student 01` .. `Student 63`, `@example.edu`).
- Real ID scans, face samples, generated IA-1 reports, and local `.env` files are excluded via `.gitignore`.
- No production service-role keys, OAuth client secrets, or live admin passwords are stored in source control.
- Copy `.env.example` and `web/.env.local.example` when configuring your own deployment, and generate fresh secrets for `SERVER_HMAC_MASTER_KEY`, `EDGE_DEVICE_SECRET`, and `ADMIN_TEST_PASSWORD`.

## Supported Versions

Only the latest commit on `main` receives security fixes.
