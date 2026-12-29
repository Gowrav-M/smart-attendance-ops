# Contributing

Contributions, bug reports, and documentation fixes are welcome.

## Local Setup

1. Clone the repository and install Python dependencies with `uv`:
   ```bash
   uv sync --all-groups
   ```
2. Install frontend dependencies:
   ```bash
   cd web && npm install
   ```
3. Copy `.env.example` to `.env` and `web/.env.local.example` to `web/.env.local`, then supply your own Supabase project URL, anon key, and random HMAC secrets.

## Before Opening a Pull Request

- Keep changes focused and small.
- Never commit real student photos, ID scans, `.env*` files, local `.db` files, or credentials.
- Run Python checks and tests:
  ```bash
  uv run ruff check app tests
  uv run pytest tests/test_attendance_recorder.py tests/test_cloud_sync_client.py tests/test_presentation_attack_detection.py -q
  ```
- Run frontend typecheck, unit tests, and build:
  ```bash
  cd web
  npx tsc --noEmit
  npm run build
  ```
- Note what you tested and include any new environment variable in `.env.example` or `web/.env.local.example`.

## Reporting Bugs

Open an issue with steps to reproduce, expected vs actual behavior, OS/Python/Node versions, and sanitized logs (strip tokens, emails, and student data).
