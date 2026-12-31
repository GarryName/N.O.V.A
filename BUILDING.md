# Building NOVA from Source

NOVA is a Python-based system observability tool. This document explains how to
build and run it from source.

## Prerequisites

- Python 3.8 to 3.13 (PyInstaller does **not** support Python 3.14+)
- pip (Python package installer)
- Windows, macOS, or Linux

## Quick Start (Windows)

```powershell
# Clone the repository
git clone https://github.com/your-org/N.O.V.A.git
cd N.O.V.A

# Run the launcher
.\nova\run_nova.bat
```

The backend will start on http://127.0.0.1:8765. Open that URL in your browser.

## Manual Installation

```powershell
cd C:\path\to\N.O.V.A\nova\backend
python -m pip install -r requirements.txt
python run.py
```

## Configuration

Edit `nova/nova.config.json` to change the sample interval, retention period,
AI provider, port, and other settings. Copy `.env.example` to `.env` and add
your AI provider API key if you want AI explanations.

## Building the .exe (Windows)

NOVA can be packaged as a standalone Windows executable using PyInstaller:

```powershell
pip install pyinstaller
cd dist/exe
.\build_exe.ps1
```

This produces `dist/exe/dist/NOVA.exe`.

> **Python version:** PyInstaller does not support Python 3.14+. Use Python 3.8–3.13 to build. Create a clean venv, install only NOVA's dependencies, then run the build script. The built `.exe` runs on any Windows machine — no Python installation needed on the target.

## Building for PyPI

```powershell
cd dist/pypi
python -m pip install build
python -m build
```

This produces distributable wheels in `dist/pypi/dist/`.

## Project Structure

```
N.O.V.A/
├── nova/
│   ├── backend/
│   │   ├── run.py              # Entry point
│   │   ├── requirements.txt    # Python dependencies
│   │   └── app/                # FastAPI backend source
│   ├── frontend/               # Dashboard (HTML/JS/CSS)
│   ├── nova.config.json        # Default configuration
│   ├── README.md               # Documentation
│   └── run_nova.bat            # Windows launcher
├── dist/
│   ├── github/                 # GitHub release source
│   ├── pypi/                   # PyPI package
│   ├── exe/                    # Windows .exe build
│   └── powershell/             # PowerShell installer