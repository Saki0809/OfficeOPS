# OfficeOps AI

**One Voice. Every Department. One Intelligent Workplace.**

OfficeOps AI is a voice-first agentic AI enterprise operations platform built with **React + Vite + Tailwind CSS**, **FastAPI**, **Sarvam AI (STT/LLM/TTS)**, **Supabase PostgreSQL (with SQLite dev fallback)**, and a live **`psutil` device monitoring agent**.

## Architecture
`Employee Voice` → `React Voice Interface` → `FastAPI` → `Sarvam STT (saaras:v4)` → `OfficeOps Supervisor Agent (sarvam-105b-conversations)` → `Context Retrieval + Controlled Tool Registry` → `Supabase / SQLite DB` → `Sarvam TTS (bulbul:v3)` → `Employee Hears Response`.

## Verified Sarvam AI Endpoints
- **STT:** `POST https://api.sarvam.ai/speech-to-text` (`model=saaras:v4`, `mode=codemix|transcribe`)
- **LLM:** `POST https://api.sarvam.ai/v1/chat/completions` (`model=sarvam-105b-conversations`, OpenAI-compatible `tools` & `tool_choice`) — *note: `sarvam-m` is deprecated.*
- **TTS:** `POST https://api.sarvam.ai/text-to-speech` (`model=bulbul:v3`, speakers `shubh` / `priya` supporting `en-IN` and `te-IN`)

## Project Structure
```
OfficeOps/
├── backend/          FastAPI API, Supervisor Agent, tools, Sarvam & DB services, pytest
├── frontend/         React + Vite + Tailwind CSS + Lucide + Recharts (14 pages)
├── monitoring/       Python psutil live device heartbeat agent
└── database/         Supabase PostgreSQL schema.sql, policies.sql (RLS), seed.sql
```

## Quick Start (Zero-Config Local Dev Mode)

### 1. Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate      # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs: `http://localhost:8000/docs`

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
App URL: `http://localhost:5173`

### 3. Live Device Monitoring Agent
```bash
cd monitoring
pip install -r requirements.txt
python device_monitor.py --api-url http://localhost:8000 --device-id DEV-SAKETH-LAP101 --interval 10
```

## Database Setup (Supabase Production)
1. Create a Supabase project.
2. Run SQL scripts in order inside the Supabase SQL Editor:
   - `database/schema.sql` (21 tables, indexes, triggers, full-text search, atomic allocation RPC, Realtime)
   - `database/policies.sql` (Row Level Security for employee, technician, hr, admin)
   - `database/seed.sql` (Demo seed data powering all 3 demos)
3. Copy `backend/.env.example` → `backend/.env` and set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_ANON_KEY`, and `SARVAM_API_KEY`.
4. Copy `frontend/.env.example` → `frontend/.env` and set `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, and `VITE_API_BASE_URL`.

## Demo Personas (Quick Login)
- **Employee:** `saketh@officeops.ai` (assigned laptop `LAP-101` at 92.1% RAM + 1 prior slow-performance ticket)
- **HR Manager:** `priya.hr@officeops.ai` (Demo 2: onboard 5 devs → 4 laptops available → 1 shortage PR)
- **IT Technician:** `ravi.it@officeops.ai`
- **Admin:** `admin@officeops.ai`

## Testing
```bash
cd backend
pytest -v
```

## Deployment
- **Database:** Supabase PostgreSQL (scripts in `database/`)
- **Backend (Render):** Root directory `backend`, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, set env vars from `.env.example`.
- **Frontend (Vercel):** Root directory `frontend`, build `npm run build`, output `dist`, set `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.
