# CodeDNA — Demo Runbook

## 1. Prerequisites
- Python 3.12 (`backend\venv\Scripts\python.exe`)
- Node.js 24+ & npm (`frontend\dashboard`)

## 2. Start the System (Two Terminals)

### Terminal 1 — FastAPI Security Gateway
```powershell
cd "c:\Users\Teja\Code DNA\backend"
$env:CODEDNA_ADMIN_KEY = "<YOUR_ADMIN_KEY>"
.\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### Terminal 2 — React AI Security Control Center
```powershell
cd "c:\Users\Teja\Code DNA\frontend\dashboard"
npm run dev
```
Open `http://localhost:5173` and enter `<YOUR_ADMIN_KEY>` to unlock the dashboard.

## 3. Repeatable 16-Step Security Demonstration

Run against an isolated temporary database (never touches `backend/codedna.db`):
```powershell
cd "c:\Users\Teja\Code DNA\backend"
.\venv\Scripts\python.exe scripts\e2e_demo.py
```

Or run against the live gateway to watch Agents, Policies, Approvals, and Audit Logs update in the React dashboard:
```powershell
cd "c:\Users\Teja\Code DNA\backend"
.\venv\Scripts\python.exe scripts\e2e_demo.py --live http://127.0.0.1:8000 --admin-key "<YOUR_ADMIN_KEY>"
```

## 4. Full Automated Verification
```powershell
# Backend
cd "c:\Users\Teja\Code DNA\backend"
.\venv\Scripts\python.exe -m compileall app sdk
.\venv\Scripts\python.exe -m pytest -q

# Frontend
cd "c:\Users\Teja\Code DNA\frontend\dashboard"
npm test
npm run build
```
