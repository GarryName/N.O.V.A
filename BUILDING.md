# Building NOVA from Source

## Prerequisites

- Python 3.10 or later
- pip
- Windows, macOS, or Linux

## Run from a clone

```powershell
git clone https://github.com/GarryName/N.O.V.A.git
cd N.O.V.A
.\run_nova.bat
```

The backend starts at `http://127.0.0.1:8765`. Open that address to use the
dashboard.

## Manual installation

```powershell
cd backend
python -m pip install -r requirements.txt
python run.py
```

## Configuration and privacy

Edit the root `nova.config.json` to configure the sample interval, retention,
AI provider, port, and other settings. Remote AI is disabled by default. To
use it, enable AI in Settings, copy `.env.example` to `.env`, and add a key for
your selected provider. Keep `.env` private; it is ignored by Git.

NOVA stores metrics locally in SQLite. No telemetry is sent to a remote service
unless you opt in to remote AI explanations.

## Repository layout

```
N.O.V.A/
├── backend/
│   ├── run.py                  # Entry point
│   ├── requirements.txt        # Dependencies
│   └── app/                    # FastAPI backend source
├── frontend/                   # Dashboard (HTML/JS/CSS)
├── nova.config.json            # Default configuration
├── .env.example                # Environment variable template
└── run_nova.bat                # Windows launcher
```

This source distribution does not include packaged Windows executables or
PyInstaller build scripts.
