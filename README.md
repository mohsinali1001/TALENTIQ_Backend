# TalentIQ Backend (FastAPI)

## Setup & Run
1. Create and activate a virtual environment:
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Configure environment variables:
   ```powershell
   copy .env.example .env
   # Fill in SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_JWT_SECRET
   ```
4. Start the API server:
   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```
5. Run tests:
   ```powershell
   pytest -v
   ```

## Seed Initial Admin Account

The `scripts/seed_admin.py` utility idempotently creates (or promotes) a Supabase Auth user and sets `role = 'admin'` and `account_status = 'active'` in `public.profiles` using `SUPABASE_SERVICE_ROLE_KEY`.

1. Ensure `.env` has `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and JWT settings configured.
2. Set the initial password in your PowerShell session via `TALENTIQ_ADMIN_SEED_PASSWORD` (never hardcode it in files) and run:
   ```powershell
   $env:TALENTIQ_ADMIN_SEED_PASSWORD = "<choose-initial-password>"
   .\.venv\Scripts\python.exe scripts\seed_admin.py --email "<admin-email>"
   Remove-Item Env:TALENTIQ_ADMIN_SEED_PASSWORD
   ```
3. Optional flags/variables:
   - `TALENTIQ_ADMIN_SEED_EMAIL` (alternative to `--email`)
   - `TALENTIQ_ADMIN_SEED_NAME` or `--full-name` (defaults to `TalentIQ Admin`)
   - `--sync-password` (updates password if the Auth account already exists)
