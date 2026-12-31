# RAW KILLER GAMING — Shorts Studio

A local-first gameplay clipping application for turning long gaming recordings into short vertical videos.

> **Project status:** The current working build is the Forza/racing-focused clipper. Universal game detection and genre-specific highlight detection are planned upgrades, not capabilities to assume are already implemented. Update this README when those features have actually been added and tested.

## Current capabilities

- Upload a gameplay recording through the local web interface.
- Analyze the recording for racing-focused highlight candidates.
- Generate 2 or 3 vertical Shorts, depending on selected settings.
- Export MP4 clips with audio where the source contains audio.
- Preview and download generated clips.
- Use FFmpeg for video processing.

## Planned direction: Universal Gaming Shorts Generator

1. Detect games from gameplay visuals and HUD patterns.
2. Apply game/genre-specific highlight detection strategies.
3. Add AI-assisted analysis for kills, wins, crashes, stunts, funny moments and intense action.
4. Improve vertical reframing and subject tracking.
5. Add NVIDIA NVENC hardware encoding with CPU fallback.

These are roadmap items; do not describe them as available until implemented and verified.

## Requirements

- Windows 10/11 (current local setup).
- Python compatible with `requirements.txt`.
- FFmpeg and FFprobe installed and available on `PATH`.
- Sufficient disk space for source recordings and generated clips.

## Run locally on Windows

1. Install Python and FFmpeg.
2. Check the tools in PowerShell:

   ```powershell
   python --version
   ffmpeg -version
   ffprobe -version
   ```

3. Open PowerShell in the project folder.
4. Create a virtual environment if one does not already exist:

   ```powershell
   py -m venv .venv
   ```

5. Activate it:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

6. Install dependencies:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

7. Start the app:

   ```powershell
   .\start_studio.bat
   ```

8. Open the local URL printed by the launcher. If the launcher is unavailable, inspect `start_studio.bat` and `backend/main.py` for the configured start command rather than guessing a port.

## Project folders

| Path | Purpose | GitHub guidance |
|---|---|---|
| `backend/` | Python API and processing logic | Commit source |
| `frontend/` | Web interface | Commit source |
| `requirements.txt` | Python dependencies | Commit |
| `start_studio.bat` | Windows launcher | Commit |
| `.venv/` | Local Python environment | Do not commit |
| `uploads/` | Uploaded source videos | Do not commit |
| `outputs/` | Generated Shorts | Do not commit |
| `data/` | Local app/database data | Do not commit live user data |
| `credentials/` | Local credentials, if any | Never commit secrets |

Keep local database and video backups separately. Never upload private recordings, tokens, passwords, OAuth files or other secrets to GitHub.

## Publish the source code on GitHub

### 1. Review `.gitignore`

Ensure it excludes at least:

```gitignore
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
```

Check what Git will upload:

```powershell
git status --short
```

Do not proceed until you have confirmed that no credentials, private videos, generated clips or private database files are staged.

### 2. Create and push a repository

Create an empty repository on GitHub. For a new local Git repository, run:

```powershell
git init
git add .
git status
git commit -m "Initial RAW KILLER GAMING Shorts Studio"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
git push -u origin main
```

Replace the URL with your actual repository URL. If Git is already initialized or a remote exists, inspect it first; do not overwrite it blindly.

## Hosting choices

### Option A — GitHub Pages (frontend-only)

GitHub Pages hosts static HTML, CSS and JavaScript. It does **not** run this project's Python/FastAPI backend, FFmpeg, background video jobs or local file storage.

Use Pages for a landing page or frontend demo that does not depend on the local backend. A working upload-and-render experience is not available from Pages alone.

### Option B — Fully working online application

Deploy the frontend and backend on infrastructure that supports the required runtime. The online deployment needs:

- A host that can run the Python backend and background video-processing jobs.
- FFmpeg and FFprobe installed on the host.
- Persistent storage for uploads and generated clips, or object storage.
- Persistent database storage if job history must survive restarts.
- Upload size, duration, concurrency and storage limits.
- Authentication, rate limits and safe file validation.
- HTTPS and correctly configured frontend-to-backend API URLs.
- Monitoring, cleanup policies and backups.

**GPU note:** Your desktop GTX 1650 is not available to a cloud host. For NVENC in the online app, the server itself must have a compatible NVIDIA GPU, drivers and FFmpeg NVENC support. Many general-purpose app hosts are CPU-only. A CPU-only server can still render with software encoding, but performance and cost will differ.

### Option C — Self-host from your own PC

This is possible but requires secure remote access, HTTPS, firewall/router configuration, authentication and an always-on machine. Do not expose a development server directly to the public internet without production security controls.

## Before making the app public

- [ ] Confirm the app works locally after a clean restart.
- [ ] Describe current detection behavior accurately.
- [ ] Confirm no credentials or private data are in Git.
- [ ] Set upload limits and validate file types.
- [ ] Add authentication or abuse prevention.
- [ ] Configure persistent storage and backups.
- [ ] Configure production API URLs and HTTPS.
- [ ] Test with recordings you have permission to use.
- [ ] Test rendering failure handling and cleanup.

## Troubleshooting

**FFmpeg or FFprobe not found**

```powershell
where.exe ffmpeg
where.exe ffprobe
```

Install FFmpeg, add its `bin` folder to Windows `PATH`, then open a new terminal.

**NVIDIA encoder unavailable**

```powershell
ffmpeg -hide_banner -encoders | findstr /i nvenc
nvidia-smi
```

A compatible NVIDIA GPU/driver and FFmpeg NVENC support are required. The app's rendering code must explicitly request the hardware encoder.

**Video processing fails**

Check the backend terminal for the actual error. Verify FFmpeg/FFprobe paths, disk space, source-file readability and write permissions for data, uploads and outputs.

## Security

Never commit API keys, OAuth secrets, access tokens, passwords, private recordings or user databases. Rotate any secret that has accidentally been committed.
