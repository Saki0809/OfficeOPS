# OfficeOps EVA Integration Gateway (Port 8002)

Isolated, authenticated FastAPI gateway that bridges **Sarvam EVA managed voice agent** to the internal **Gemini Supervisor** (`http://127.0.0.1:8001/api/agent/chat`).

Only port **8002** should be exposed via ngrok/tunnel — never expose the main backend (`:8000`) or the supervisor (`:8001`).

## Start Locally
```powershell
cd eva_gateway
python -m uvicorn app.main:app --host 127.0.0.1 --port 8002
```

## Expose via ngrok (Hackathon Demo)
```powershell
ngrok http 8002
```

## Sarvam Dashboard API Tool Config
- **Method:** `POST`
- **URL:** `https://<ngrok-url>/api/eva/supervisor`
- **Headers:**
  - `Content-Type: application/json`
  - `X-OfficeOps-Token: <value from eva_gateway/.env>`
- **Body:**
```json
{
  "employee_id": "{{employee_id}}",
  "session_id": "{{interaction_id}}",
  "message": "{{message}}",
  "language": "auto",
  "channel": "voice"
}
```
