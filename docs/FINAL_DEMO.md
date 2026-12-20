# CodeDNA End-to-End MVP Demonstration

This guide covers both the **automated 16-step demonstration** (using an isolated temporary database) and the **live interactive walkthrough** with the FastAPI gateway + React dashboard.

## Option A: Automated 16-Step E2E Script (Isolated Temp DB)

```powershell
cd "c:\Users\Teja\Code DNA\backend"
.\venv\Scripts\python.exe scripts\e2e_demo.py
```

This verifies all 16 lifecycle steps end-to-end without touching `backend/codedna.db`:
1. Admin authentication (`GET /tools`).
2. Agent registration (`POST /tasks`) & one-time token issuance.
3. `ALLOW` policy creation (`POST /policies`).
4. Authorized execution (`list_notes` -> `ALLOW`).
5. `DENY` policy creation & blocked execution (`BLOCK`).
6. `REQUIRE_APPROVAL` policy creation -> `PENDING_APPROVAL` (`202`).
7. Human approval (`POST /approvals/{id}/approve`).
8. Single-use approved execution (`ALLOW`) & replay rejection (`BLOCK`).
9. Agent revocation (`POST /tasks/{id}/revoke`) & post-revocation rejection (`BLOCK`).
10. Complete audit history verification (`GET /audit-logs`).

## Option B: Live Demo With the React Dashboard

1. **Start the Backend Gateway:**
   ```powershell
   cd "c:\Users\Teja\Code DNA\backend"
   $env:CODEDNA_ADMIN_KEY = "<YOUR_ADMIN_KEY>"
   .\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Start the Frontend Dashboard:**
   ```powershell
   cd "c:\Users\Teja\Code DNA\frontend\dashboard"
   npm run dev
   ```
3. Open `http://localhost:5173`, enter `<YOUR_ADMIN_KEY>`, and either walk through the UI manually or run the script against the live server to watch every metric, approval, and audit log update live:
   ```powershell
   cd "c:\Users\Teja\Code DNA\backend"
   .\venv\Scripts\python.exe scripts\e2e_demo.py --live http://127.0.0.1:8000 --admin-key "<YOUR_ADMIN_KEY>"
   ```
