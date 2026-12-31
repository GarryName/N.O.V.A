# NOVA — Intelligent System Observatory

A local-first system monitoring and diagnostics platform with an AI-assisted explanation layer.  
Built from the **NOVA Project Design Document** (Portfolio planning edition).

## What NOVA does

- **Collects** CPU, memory, disk, network throughput, process, uptime, and platform metrics at a configurable interval.
- **Matches Windows CPU usage** to Task Manager's processor utility counter; other platforms use psutil's system CPU percentage.
- **Stores** time-series samples and alert events in SQLite (single-user), applies retention, and exports metrics as CSV or JSON.
- **Displays** live status cards, sparkline charts, a process explorer, and history in a browser dashboard.
- **Alerts** on threshold breaches (CPU/memory/disk) with persistent rules, sustained-condition checks, acknowledgement, and deduplication.
- **Diagnoses** observed metrics with rule-based, evidence-grounded troubleshooting suggestions (no AI required).
- **Optional AI** explanation layer (you supply your own API key; opt-in only). Rule-based explanations work offline.

## Quick start (Windows)

1. Download the repository and open `run_nova.bat` (or run the commands below).
2. The backend installs its Python dependencies and starts FastAPI on `http://127.0.0.1:8765`.
3. Open `http://127.0.0.1:8765` in your browser — the dashboard loads automatically.

Manual:
```powershell
cd N.O.V.A
cd backend
python -m pip install -r requirements.txt
python run.py
```

## Project layout

```
N.O.V.A/
├── run_nova.bat                 # Windows launcher
├── nova.config.json             # Configuration (interval, retention, AI, port)
├── .env.example                 # Optional AI-provider environment template
├── LICENSE
├── README.md
├── backend/
│   ├── run.py                   # Uvicorn entry point
│   ├── requirements.txt         # Python dependencies
│   └── app/
│       ├── __init__.py
│       ├── config.py            # Config loading (JSON + NOVA_* env vars)
│       ├── database.py          # SQLite/SQLAlchemy session
│       ├── models.py            # SystemSnapshot, Alert, ProcessSample
│       ├── schemas.py           # Pydantic API schemas
│       ├── collector.py         # psutil metrics collector
│       ├── alerting.py          # Rule-based alerting engine
│       ├── diagnostics.py       # Rule-based diagnostics assistant
│       └── api/
│           ├── __init__.py
│           ├── metrics.py       # REST endpoints (metrics, alerts, rules, processes)
│           └── ws.py            # WebSocket live-metrics stream
├── frontend/
│   ├── index.html               # Dashboard shell
│   ├── app.css                  # Styles
│   ├── app.js                   # Zero-dependency frontend (WS + REST)
│   ├── nova-logo.svg            # Full brand lockup
│   └── nova-mark.svg            # App icon and favicon
```

## Configuration

Edit `nova.config.json` (or set `NOVA_*` environment variables). Remote AI is
disabled by default. To enable it, opt in through Settings and add your chosen
provider's key to a local `.env` file using `.env.example` as a template.
Never commit `.env` or API keys.

| Key | Meaning | Default |
|---|---|---|
| `sample_interval_seconds` | Collector sample period | 5 |
| `retention_days` | How long to keep samples | 30 |
| `db_path` | SQLite database file | `nova.db` |
| `local_first` | Run entirely offline (no telemetry leaves machine) | `true` |
| `redact_process_names` | Replace process names with a generic label before storage/display | `false` |
| `ai_enabled` | Allow remote AI explanations | `false` |
| `ai_provider` | Selected AI provider | `nvidia` |
| `ai_model` | Selected AI model | Configured model |
| `alert_dedup_window_seconds` | Minimum seconds between repeat alerts | 300 |
| `host` / `port` | Backend bind address | `127.0.0.1:8765` |

## API endpoints

- `GET /health` — service health
- `GET /api/metrics/latest` — latest snapshot
- `GET /api/metrics/history?limit=120` — historical snapshots
- `GET /api/metrics/export?format=csv|json` — download retained metrics
- `GET /api/diagnostics` — rule-based findings
- `GET /api/processes` — top processes
- `GET /api/alerts` — list alerts
- `POST /api/alerts/{id}/acknowledge` — acknowledge an alert
- `GET /api/alerts/rules`, `POST /api/alerts/rules` — manage alert rules
- `WS /api/ws/metrics` — live metric stream

## Verify the installation

```powershell
cd N.O.V.A
cd backend
python run.py
```

Then open `http://127.0.0.1:8765/health` to verify the server is running.

## What's included

- Collector, FastAPI backend, SQLite time-series storage, WebSocket live stream
- Dashboard with live charts, saved history, process explorer, and CSV/JSON export
- Alerting engine (persistent threshold rules + sustained + dedup + acknowledge)
- Diagnostics assistant (rule-based, evidence-grounded)
- Optional AI explanations and process-name redaction
- Default alert rules: High CPU (>85%), High Memory (>90%), High Disk (>90%)

This repository is the runnable source distribution. It does not include a
packaged Windows executable.

## Privacy

NOVA is local-first by default. Remote AI requests are only made after you
opt in and configure a provider key. Process names can be redacted via settings.
# N.O.V.A
