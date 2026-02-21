# Development Setup

Follow these steps in order on Windows (PowerShell).

## 1) Install Python

1. Install Python 3.11+ from: https://www.python.org/downloads/
2. During install, enable `Add python.exe to PATH`.
3. Verify:

```powershell
python --version
```

## 2) Install Node.js

1. Install Node.js 20+ (LTS): https://nodejs.org/
2. Verify:

```powershell
node --version
npm --version
```

## 3) Open project folder

```powershell
cd "C:\Users\stefa\Desktop\Perfeto v2"
```

## 4) Create and activate virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If activation is blocked, run once:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## 5) Install backend dependencies

```powershell
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
```

## 6) Install frontend dependencies

```powershell
npm install
```

## 7) Run backend (dev)

Open terminal 1 in the project folder (with virtual env active):

```powershell
npm run dev:backend
```

Backend URL: `http://localhost:8000`

## 8) Run frontend (dev)

Open terminal 2 in the project folder:

```powershell
npm run dev
```

Frontend URL: `http://localhost:5173`

## 9) Login

- URL: `http://localhost:5173`
- Default admin email: `admin@perfeto.local`
- Default admin password: `Admin123!`
