# OfficeOps AI — Supervisor Agent

Standalone **Python + FastAPI + Gemini** Supervisor Agent service for **OfficeOps AI**, a voice-first enterprise operations platform built for a 24-hour hackathon.

Understands employee requests in **English**, **Telugu (తెలుగు)**, and **Tenglish**, routes them across **IT Support**, **HR**, **Asset Management**, and **Inventory**, enforces Python-side confirmation on every write operation, and delegates all database operations to the teammate's FastAPI backend (**no direct Supabase dependency**).

> **MVP Status:** This is a **stable, secure hackathon-ready MVP** — it is **not production-ready** until real authentication, live backend integration, and persistent multi-worker session storage are added.

---

## Architecture

```mermaid
flowchart LR
    Caller["Voice Agent / Test Client"] -->|"POST /api/agent/chat"| API["FastAPI App<br/>(app/main.py)"]
    API -->|"Validate payload"| Schemas["Pydantic v2 Schemas<br/>(app/schemas.py)"]
    API -->|"Per-session asyncio.Lock"| Agent["SupervisorAgent<br/>(app/agent.py)"]
    Agent <-->|"History & Pending Action<br/>(TTL, isolated by emp+sess)"| Store["SessionStore<br/>(app/session_store.py)"]
    Agent <-->|"Reasoning & Function Calling<br/>(EN / TE / Tenglish)"| Gemini["Gemini API<br/>(google-genai)"]
    Agent -->|"Validate + Confirmation Gate"| Tools["Tool Registry<br/>(app/tools.py)"]
    Tools -->|"Standardized {ok,status,data,error}"| Client["BackendClient<br/>(app/backend_client.py)"]
    Client -->|"USE_MOCK_BACKEND=false"| Backend["Teammate's FastAPI Backend<br/>(owns Supabase)"]
    Client -.->|"USE_MOCK_BACKEND=true"| Mock["Isolated Mock Store"]
```

---

## Folder Structure

```text
supervisor/
├── .env.example              # Environment configuration template
├── .gitignore
├── requirements.txt          # Minimal deps (no Supabase)
├── README.md
├── app/
│   ├── __init__.py
│   ├── main.py               # FastAPI app, CORS, error handlers, /health, /api/agent/chat
│   ├── config.py             # Settings via pydantic-settings
│   ├── schemas.py            # Request/response models & enums
│   ├── prompts.py            # Grounded multilingual system prompt (EN/TE/Tenglish)
│   ├── session_store.py      # In-memory TTL session store keyed by (employee_id, session_id)
│   ├── backend_client.py     # Async httpx client + mock mode + configurable endpoint paths
│   ├── tools.py              # Gemini FunctionDeclarations, strict validation & confirmation gate
│   └── agent.py              # SupervisorAgent, locking, confirmation classifier, Gemini loop
└── tests/
    ├── test_api.py
    ├── test_backend_client.py
    ├── test_stage3.py
    ├── test_stage4_agent.py
    └── test_stage5_hardening.py
```

---

## Setup & Installation

Requires **Python 3.12+**.

```powershell
cd supervisor
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set your Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
USE_MOCK_BACKEND=true
BACKEND_BASE_URL=http://localhost:8001
```

> Without `GEMINI_API_KEY`, `GET /health` still returns `200 OK` (`gemini_configured: false`), while `POST /api/agent/chat` returns HTTP `503` (`gemini_not_configured`).

---

## Running the Service

> **Important (Single-Worker Constraint):** Sessions and pending confirmations are stored in memory inside one Python process. Always run with **`--workers 1`**.

```powershell
cd supervisor
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

For local development with auto-reload:

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### Swagger / OpenAPI Documentation
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- Health check: `http://127.0.0.1:8000/health`

---

## Sample Requests & Responses

### 1. English — Read Request (HR Leave Balance)
```json
// POST /api/agent/chat
{
  "employee_id": "EMP001",
  "session_id": "sess-en-1",
  "message": "How many casual leaves do I have left?",
  "language": "en",
  "channel": "web"
}
```
```json
{
  "session_id": "sess-en-1",
  "reply": "You have 8 casual, 6 sick, and 12 earned leaves remaining.",
  "domain": "hr",
  "language": "en",
  "actions": [
    {
      "tool": "get_leave_balance",
      "arguments": {},
      "status": "confirmed",
      "result": { "employee_id": "EMP001", "balances": { "casual": 8, "sick": 6, "earned": 12 } },
      "error": null
    }
  ],
  "requires_confirmation": false
}
```

### 2. Tenglish — Write Request + Confirmation Flow (IT Support)
**Turn 1 (staged — nothing written yet):**
```json
{
  "employee_id": "EMP001",
  "session_id": "sess-te-1",
  "message": "Naa laptop WiFi connect avvatledu, high priority ticket raise cheyyandi.",
  "language": "tenglish",
  "channel": "voice"
}
```
```json
{
  "session_id": "sess-te-1",
  "reply": "Please confirm: Create high-priority network IT ticket: 'Laptop WiFi not connecting'. Proceed cheyyala? 'avunu' (yes) leda 'vaddu' (no) ani cheppandi.",
  "domain": "it_support",
  "language": "tenglish",
  "actions": [
    {
      "tool": "create_it_ticket",
      "arguments": { "issue": "Laptop WiFi not connecting", "category": "network", "priority": "high" },
      "status": "pending_confirmation",
      "result": null,
      "error": null
    }
  ],
  "requires_confirmation": true
}
```
**Turn 2 (`avunu cheyyandi` → executed with preserved `Idempotency-Key`):**
```json
{
  "employee_id": "EMP001",
  "session_id": "sess-te-1",
  "message": "avunu cheyyandi",
  "language": "tenglish",
  "channel": "voice"
}
```
```json
{
  "session_id": "sess-te-1",
  "reply": "Done! Backend lo confirm ayindi: Create high-priority network IT ticket: 'Laptop WiFi not connecting' (ID: IT-1002).",
  "domain": "it_support",
  "language": "tenglish",
  "actions": [
    {
      "tool": "create_it_ticket",
      "arguments": { "issue": "Laptop WiFi not connecting", "category": "network", "priority": "high" },
      "status": "confirmed",
      "result": { "ticket_id": "IT-1002", "status": "open" },
      "error": null
    }
  ],
  "requires_confirmation": false
}
```

### 3. Telugu Script — Cancel Pending Request
```json
{
  "employee_id": "EMP001",
  "session_id": "sess-telugu-1",
  "message": "వద్దు",
  "language": "te",
  "channel": "voice"
}
```
```json
{
  "session_id": "sess-telugu-1",
  "reply": "సరే, ఈ అభ్యర్థనను రద్దు చేశాను: Submit casual leave from 2027-01-10 to 2027-01-11. ఎటువంటి మార్పు చేయలేదు.",
  "domain": "hr",
  "language": "te",
  "actions": [
    {
      "tool": "submit_leave_request",
      "arguments": { "leave_type": "casual", "start_date": "2027-01-10", "end_date": "2027-01-11", "reason": "Personal" },
      "status": "skipped",
      "result": null,
      "error": null
    }
  ],
  "requires_confirmation": false
}
```

---

## Placeholder Backend Endpoint Contracts

All backend paths are centralized in `DEFAULT_ENDPOINTS` inside [`app/backend_client.py`](app/backend_client.py). Swap them there (or pass a custom `BackendEndpoints`) once your teammate shares the final API paths.

| Domain | Method | Path | Request Body / Query | Expected Success Response (JSON) |
| :--- | :--- | :--- | :--- | :--- |
| IT Support | `POST` | `/api/it/tickets` | `{employee_id, issue, category, priority}` + `Idempotency-Key` | `200`/`201` `{ticket_id, status, ...}` |
| IT Support | `GET` | `/api/it/tickets` | `?employee_id=...` | `200` `{employee_id, tickets: [...]}` or `[...]` |
| IT Support | `GET` | `/api/it/tickets/{ticket_id}` | `?employee_id=...` | `200` `{ticket_id, status, ...}` |
| HR | `GET` | `/api/hr/leaves/balance/{employee_id}` | Path param | `200` `{employee_id, balances: {casual, sick, earned}}` |
| HR | `POST` | `/api/hr/leaves` | `{employee_id, leave_type, start_date, end_date, reason}` + `Idempotency-Key` | `200`/`201` `{request_id, status, ...}` |
| HR | `GET` | `/api/hr/policies` | `?topic=...` | `200` `{topic, title, summary}` |
| Asset Mgmt | `GET` | `/api/assets/employee/{employee_id}` | Path param | `200` `{employee_id, assets: [...]}` or `[...]` |
| Asset Mgmt | `POST` | `/api/assets/requests` | `{employee_id, asset_type, request_type, reason}` + `Idempotency-Key` | `200`/`201` `{request_id, status, ...}` |
| Inventory | `GET` | `/api/inventory/stock` | `?item=...` | `200` `{item_name, available, unit, ...}` |
| Inventory | `POST` | `/api/inventory/requests` | `{employee_id, item_name, quantity, reason}` + `Idempotency-Key` | `200`/`201` `{request_id, status, remaining_stock, ...}` |

**Contract rules:**
- `POST` writes include an `Idempotency-Key` header; the Supervisor **never auto-retries writes** on timeout or `5xx`.
- Empty `204` bodies, non-JSON bodies, JSON scalars, and HTTP `200` bodies containing `{"ok": false}` or `{"success": false}` are treated as failures — never claimed as succeeded.

---

## Security & Operational Notes

- **`employee_id` is NOT authentication:** The request field `employee_id` is accepted for hackathon convenience only. Before production use, verify an auth token (JWT/OIDC/gateway header) in FastAPI middleware or dependency injection and inject the trusted `employee_id` server-side — never trust a client-supplied ID.
- **No LLM employee impersonation:** `employee_id` is excluded from all Gemini tool schemas and rejected by `extra="forbid"` if the model attempts to supply it.
- **Python-enforced write confirmation:** Every write tool is blocked by `dispatch_tool(..., confirmed=False)` until the employee sends a clear confirmation (`yes`/`avunu`/`అవును`). Conditional/ambiguous text stays pending.
- **Concurrency safety:** A ref-counted per-`(employee_id, session_id)` `asyncio.Lock` serializes concurrent requests to the same session, and `pop_pending_action()` clears pending state atomically.
- **Safe logging & errors:** Exception handlers log only HTTP method/path and exception class names (never API keys, authorization headers, or request payloads).
- **CORS:** When `CORS_ORIGINS=["*"]`, `allow_credentials` is automatically forced to `False`. Set explicit origins in `.env` for authenticated browser clients.
- **Zero Supabase access:** All persistence is isolated inside the teammate's backend API.

---

## Running Tests

```powershell
cd supervisor
.\.venv\Scripts\python.exe -m pytest -v
```
