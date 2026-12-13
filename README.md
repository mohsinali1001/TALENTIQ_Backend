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
