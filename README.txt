RAW KILLER GAMING — SHORTS STUDIO
=================================

A local-first gameplay clipping application for turning long gaming recordings into short vertical videos.

PROJECT STATUS
--------------
The current working build is the Forza/racing-focused clipper. Universal game detection and genre-specific highlight detection are planned upgrades, not capabilities to assume are already implemented. Update this file when those features have actually been added and tested.

CURRENT CAPABILITIES
--------------------
- Upload a gameplay recording through the local web interface.
- Analyze racing-focused highlight candidates.
- Generate 2 or 3 vertical Shorts, depending on selected settings.
- Export MP4 clips with audio where the source contains audio.
- Preview and download generated clips.
- Use FFmpeg for video processing.

PLANNED UNIVERSAL GAMING UPGRADE
--------------------------------
1. Detect games from gameplay visuals and HUD patterns.
2. Apply game/genre-specific highlight detection.
3. Add AI-assisted analysis for kills, wins, crashes, stunts, funny moments and intense action.
4. Improve vertical reframing and subject tracking.
5. Add NVIDIA NVENC encoding with CPU fallback.

These are roadmap items, not confirmed current features.

RUN LOCALLY ON WINDOWS
----------------------
Requirements: Windows 10/11, Python compatible with requirements.txt, FFmpeg and FFprobe on PATH, and enough disk space.

Check:
    python --version
    ffmpeg -version
    ffprobe -version

Create a virtual environment if needed:
    py -m venv .venv

Activate:
    .\.venv\Scripts\Activate.ps1

Install:
    python -m pip install --upgrade pip
    pip install -r requirements.txt

Start:
    .\start_studio.bat

Open the local URL printed by the launcher. If the launcher is unavailable, inspect start_studio.bat and backend/main.py for the configured command.

PROJECT FOLDERS
---------------
backend/          Python API and processing logic — commit source
frontend/         Web interface — commit source
requirements.txt  Python dependencies — commit
start_studio.bat  Windows launcher — commit
.venv/            Local Python environment — do not commit
uploads/          Uploaded source videos — do not commit
outputs/          Generated Shorts — do not commit
data/             Local app/database data — do not commit live user data
credentials/      Local credentials, if any — never commit secrets

GITHUB SOURCE REPOSITORY
------------------------
Review .gitignore and exclude at least:

    .venv/
    __pycache__/
    *.py[cod]
    .env
    .env.*
    credentials/*
    !credentials/.gitkeep
    uploads/
    outputs/
    data/
    *.db
    *.sqlite
    *.sqlite3

Review staged files before committing:
    git status --short

Do not stage credentials, private videos, generated clips or private databases.

For a new repository, create an empty repository on GitHub, then run:

    git init
    git add .
    git status
    git commit -m "Initial RAW KILLER GAMING Shorts Studio"
    git branch -M main
    git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
    git push -u origin main

Replace the URL with your actual repository URL. If Git is already initialized or a remote exists, inspect it first.

HOSTING OPTIONS
---------------
A) GITHUB PAGES — FRONTEND ONLY
GitHub Pages hosts static HTML, CSS and JavaScript. It does not run the Python/FastAPI backend, FFmpeg, background video jobs or local file storage. It can host a landing page or frontend demo, not the complete working clipper by itself.

B) FULLY WORKING ONLINE APP
Deploy the frontend and backend on infrastructure that supports:
- Python backend and background video-processing jobs.
- FFmpeg and FFprobe.
- Persistent upload/output storage or object storage.
- Persistent database storage if job history must survive restarts.
- Upload, duration, concurrency and storage limits.
- Authentication, rate limits and safe file validation.
- HTTPS and correct frontend-to-backend API URLs.
- Monitoring, cleanup and backups.

GPU NOTE: Your desktop GTX 1650 is not available to a cloud host. Online NVENC requires a compatible NVIDIA GPU and drivers on the server itself, plus FFmpeg NVENC support. Many general-purpose app hosts are CPU-only. CPU-only hosting can use software encoding.

C) SELF-HOST FROM YOUR OWN PC
Requires secure remote access, HTTPS, firewall/router configuration, authentication and an always-on machine. Do not expose a development server directly to the public internet without production security controls.

BEFORE GOING PUBLIC
-------------------
[ ] Confirm local app works after a clean restart.
[ ] Describe current detection behavior accurately.
[ ] Confirm no credentials or private data are in Git.
[ ] Set upload limits and validate file types.
[ ] Add authentication or abuse prevention.
[ ] Configure persistent storage and backups.
[ ] Configure production API URLs and HTTPS.
[ ] Test with recordings you have permission to use.
[ ] Test rendering failure handling and cleanup.

TROUBLESHOOTING
---------------
Check FFmpeg:
    where.exe ffmpeg
    where.exe ffprobe

Check NVIDIA encoder:
    ffmpeg -hide_banner -encoders | findstr /i nvenc
    nvidia-smi

A compatible NVIDIA GPU/driver and FFmpeg NVENC support are required, and the app must explicitly request the hardware encoder. For processing errors, check the backend terminal, disk space, source-file readability and write permissions.

SECURITY
--------
Never commit API keys, OAuth secrets, access tokens, passwords, private recordings or user databases. Rotate any secret accidentally committed.
