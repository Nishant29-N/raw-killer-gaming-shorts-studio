
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import subprocess
import traceback
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BASE = Path(__file__).resolve().parents[1]
FRONTEND = BASE / "frontend"
DATA = BASE / "data"
UPLOADS = BASE / "uploads"
OUTPUTS = BASE / "outputs"
for folder in (DATA, UPLOADS, OUTPUTS):
    folder.mkdir(parents=True, exist_ok=True)

DB = DATA / "studio.db"
MAX_UPLOAD_BYTES = 1024 * 1024 * 1024

app = FastAPI(title="RAW KILLER GAMING Clip Studio", version="2.0.0")
app.mount("/assets", StaticFiles(directory=str(FRONTEND)), name="assets")


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, source_name TEXT, source_path TEXT, status TEXT,
            created_at TEXT, error TEXT DEFAULT '', progress INTEGER DEFAULT 0,
            stage TEXT DEFAULT 'queued', clips_done INTEGER DEFAULT 0,
            clips_total INTEGER DEFAULT 0)""")
        job_columns = {row["name"] for row in con.execute("PRAGMA table_info(jobs)")}
        for name, definition in {
            "progress": "INTEGER DEFAULT 0", "stage": "TEXT DEFAULT 'queued'",
            "clips_done": "INTEGER DEFAULT 0", "clips_total": "INTEGER DEFAULT 0",
        }.items():
            if name not in job_columns:
                con.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")

        con.execute("""CREATE TABLE IF NOT EXISTS clips (
            id TEXT PRIMARY KEY, job_id TEXT, filename TEXT, title TEXT,
            description TEXT, start_seconds REAL, end_seconds REAL,
            duration_seconds REAL, motion_score REAL,
            competition_score REAL DEFAULT 0,
            FOREIGN KEY(job_id) REFERENCES jobs(id))""")
        clip_columns = {row["name"] for row in con.execute("PRAGMA table_info(clips)")}
        if "competition_score" not in clip_columns:
            con.execute("ALTER TABLE clips ADD COLUMN competition_score REAL DEFAULT 0")
            clip_columns.add("competition_score")
        if "instagram_caption" in clip_columns:
            con.execute("""CREATE TABLE clips_clean (
                id TEXT PRIMARY KEY, job_id TEXT, filename TEXT, title TEXT,
                description TEXT, start_seconds REAL, end_seconds REAL,
                duration_seconds REAL, motion_score REAL,
                competition_score REAL DEFAULT 0,
                FOREIGN KEY(job_id) REFERENCES jobs(id))""")
            con.execute("""INSERT INTO clips_clean
                (id,job_id,filename,title,description,start_seconds,end_seconds,
                 duration_seconds,motion_score,competition_score)
                SELECT id,job_id,filename,title,description,start_seconds,end_seconds,
                       duration_seconds,motion_score,competition_score FROM clips""")
            con.execute("DROP TABLE clips")
            con.execute("ALTER TABLE clips_clean RENAME TO clips")

        # Publishing/scheduling is intentionally removed from this edition.
        con.execute("DROP TABLE IF EXISTS schedules")


init_db()


def safe_slug(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(value).stem).strip("_")[:55] or "racing_video"

def ffmpeg_ok():
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True
    ).strip()
    return float(out)


def gameplay_hud_score(frame: np.ndarray) -> float:
    """Estimate whether a Forza frame shows active driving HUD, not menus/showrooms."""
    h, w = frame.shape[:2]
    # The app's vertical Shorts retain the original landscape gameplay in a centered band.
    if h / max(w, 1) > 1.15:
        y1, y2 = int(h * 0.33), int(h * 0.67)
        gameplay = frame[y1:y2, int(w * 0.04):int(w * 0.96)]
    else:
        gameplay = frame[int(h * 0.52):int(h * 0.99), :]
    gh, gw = gameplay.shape[:2]
    if gh < 30 or gw < 60:
        return 0.0
    hsv = cv2.cvtColor(gameplay, cv2.COLOR_BGR2HSV)
    # Forza's minimap / route guidance commonly contains cyan-blue HUD strokes.
    left = hsv[int(gh * 0.38):int(gh * 0.98), :int(gw * 0.25)]
    cyan = cv2.inRange(left, np.array([75, 55, 65]), np.array([112, 255, 255]))
    cyan_ratio = float(np.count_nonzero(cyan)) / max(cyan.size, 1)
    # Speed, gear and tachometer graphics are bright and concentrated at bottom-right.
    right = gameplay[int(gh * 0.42):, int(gw * 0.76):]
    right_gray = cv2.cvtColor(right, cv2.COLOR_BGR2GRAY)
    bright = cv2.threshold(right_gray, 175, 255, cv2.THRESH_BINARY)[1]
    # Count edge-rich bright pixels to reduce false positives from a bright sky/background.
    edges = cv2.Canny(right_gray, 70, 160)
    bright_edges = cv2.bitwise_and(bright, edges)
    right_ratio = float(np.count_nonzero(bright_edges)) / max(bright_edges.size, 1)
    # Both HUD signatures must be present; score is continuous for ranking.
    if cyan_ratio < 0.0012 or right_ratio < 0.001:
        return 0.0
    return min(1.0, (cyan_ratio / 0.012) * 0.55 + (right_ratio / 0.02) * 0.45)


def opponent_activity_score(frame: np.ndarray) -> float:
    """Heuristic opponent-traffic score in the visible track area.

    This is deliberately a ranking signal, not a claim of perfect car recognition:
    game footage has no universal vehicle detector and HUD layouts vary.
    """
    h, w = frame.shape[:2]
    # Use the actual landscape gameplay image. For an already-vertical source,
    # inspect its central gameplay band rather than blurred letterbox regions.
    if h / max(w, 1) > 1.15:
        y1, y2 = int(h * 0.34), int(h * 0.66)
        roi = frame[y1:y2, int(w * 0.08):int(w * 0.92)]
    else:
        roi = frame[int(h * 0.18):int(h * 0.82), int(w * 0.18):int(w * 0.88)]
    if roi.size == 0:
        return 0.0
    small = cv2.resize(roi, (320, 180))
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    # Nearby opponent cars tend to create compact, saturated, edge-rich shapes
    # against the relatively broad road surface. Count plausible car-like blobs.
    sat = cv2.inRange(hsv, np.array([0, 75, 45]), np.array([179, 255, 255]))
    edges = cv2.Canny(gray, 65, 150)
    mask = cv2.bitwise_and(edges, cv2.dilate(sat, np.ones((5, 5), np.uint8), iterations=1))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    plausible = 0
    for contour in contours:
        x, y, cw, ch = cv2.boundingRect(contour)
        area = cv2.contourArea(contour)
        ratio = cw / max(ch, 1)
        area_ratio = area / float(mask.shape[0] * mask.shape[1])
        if 1.15 <= ratio <= 4.8 and 0.0015 <= area_ratio <= 0.055 and cw >= 14 and ch >= 5:
            plausible += 1
    # Return a bounded 0..1 signal; more compact vehicle-like shapes raises rank.
    return min(1.0, plausible / 5.0)


def sample_motion_scores(path: Path, sample_fps: int = 2, progress_callback=None):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    duration = frames / fps if fps else 0
    previous, scores, sec = None, [], 0.0
    while sec < duration:
        cap.set(cv2.CAP_PROP_POS_MSEC, sec * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (320, 180))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        motion = 0.0 if previous is None else float(np.mean(cv2.absdiff(gray, previous)))
        hud = gameplay_hud_score(frame)
        opponents = opponent_activity_score(frame) if hud > 0 else 0.0
        scores.append((sec, motion, hud, opponents))
        previous = gray
        sec += 1 / sample_fps
        if progress_callback and duration > 0:
            progress_callback(min(40, int((sec / duration) * 40)))
    cap.release()
    return duration, scores


def find_candidates(scores, duration, count, clip_len):
    """Prioritize active-driving windows with visible opponent traffic/activity."""
    if not scores or duration < clip_len:
        return []
    candidates = []
    start = 0.0
    while start + clip_len <= duration:
        window = [row for row in scores if start <= row[0] < start + clip_len]
        if window:
            hud_values = [row[2] for row in window]
            hud_frames = sum(1 for value in hud_values if value > 0)
            hud_ratio = hud_frames / len(window)
            if hud_ratio >= 0.82:
                active = [row for row in window if row[2] > 0]
                driving_motion = float(np.mean([row[1] for row in active]))
                opponent_mean = float(np.mean([row[3] for row in active]))
                opponent_peak = float(np.percentile([row[3] for row in active], 80))
                # Competitive traffic is weighted above generic motion. Windows
                # still qualify with low traffic, but rank behind visible battles.
                competition = opponent_mean * 0.7 + opponent_peak * 0.3
                # Require at least some recurring rival-traffic evidence, rather
                # than selecting a visually empty solo-driving stretch.
                active_rival_samples = sum(1 for row in active if row[3] >= 0.15)
                if competition < 0.12 or active_rival_samples < 2:
                    start += 1.0
                    continue
                score = hud_ratio * 35 + competition * 55 + min(driving_motion / 18.0, 1.0) * 10
                candidates.append((score, start, hud_ratio, competition))
        start += 1.0
    candidates.sort(reverse=True)
    chosen = []
    for score, start, _, competition in candidates:
        end = start + clip_len
        if all(end <= s or start >= e for s, e, *_ in chosen):
            chosen.append((start, end, score, competition))
        if len(chosen) >= count:
            break
    return sorted(chosen, key=lambda x: x[0])

def source_has_audio(path: Path) -> bool:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=index,codec_name", "-of", "json", str(path)],
        capture_output=True, text=True, check=True
    )
    return bool(json.loads(result.stdout or "{}").get("streams", []))



def make_vertical_clip(src: Path, dst: Path, start: float, duration: float, progress_callback=None):
    vf = ("[0:v]split=2[bg][fg];"
          "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:10[bg2];"
          "[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fg2];"
          "[bg2][fg2]overlay=(W-w)/2:(H-h)/2,setsar=1[v]")

    base_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", str(start), "-i", str(src), "-t", str(duration),
        "-filter_complex", vf, "-map", "[v]", "-map", "0:a:0?",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-af", "aresample=async=1:first_pts=0",
        "-movflags", "+faststart", "-r", "30",
        "-progress", "pipe:1", "-nostats", str(dst)
    ]

    encoders = [
        [
            "-c:v", "h264_nvenc",
            "-preset", "p4",
            "-rc", "vbr",
            "-cq", "21",
            "-b:v", "0"
        ],
        [
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "21"
        ]
    ]

    last_error = ""

    for index, encoder in enumerate(encoders):
        mode = "NVIDIA GPU (NVENC)" if index == 0 else "CPU (libx264)"
        print(f"[RENDER] Trying {mode}", flush=True)



        # Insert encoder settings before audio settings.
        cmd = base_cmd[:base_cmd.index("-c:a")] + encoder + base_cmd[base_cmd.index("-c:a"):]

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1
        )

        try:
            for line in proc.stdout:
                if line.startswith("out_time_ms=") and progress_callback:
                    try:
                        elapsed = int(line.split("=", 1)[1]) / 1_000_000
                        progress_callback(
                            max(0, min(100, int(elapsed / duration * 100)))
                        )
                    except (ValueError, ZeroDivisionError):
                        pass

            stderr = proc.stderr.read()
            code = proc.wait()

            if code == 0:
                print(f"[RENDER] Success: {mode}", flush=True)
                break

            last_error = stderr[-2500:] or f"FFmpeg exited with code {code}"
            print(f"[RENDER] {mode} failed: {last_error}", flush=True)

            if index == 0:
                print("[RENDER] Falling back to CPU encoding.", flush=True)

        finally:
            if proc.poll() is None:
                proc.kill()

    else:
        raise RuntimeError(f"GPU and CPU rendering both failed: {last_error}")

    if source_has_audio(src) and not source_has_audio(dst):
        raise RuntimeError(
            "The source has audio, but FFmpeg did not include an audio stream "
            "in the generated Short."
        )


def captions(title: str):
    clean = title.strip() or "Forza Horizon Racing"
    return {
        "title": f"{clean[:65]} | Forza Horizon #Shorts",
        "description": (
            "An intense Forza Horizon racing moment!\\n\\n"
            "#ForzaHorizon4 #ForzaHorizon #GamingShorts #Racing #Shorts"
        )
    }


def update_job_progress(job_id: str, progress: int, stage: str, clips_done=None, clips_total=None):
    with db() as con:
        if clips_done is None and clips_total is None:
            con.execute("UPDATE jobs SET progress=?,stage=? WHERE id=?", (progress, stage, job_id))
        else:
            con.execute("UPDATE jobs SET progress=?,stage=?,clips_done=?,clips_total=? WHERE id=?",
                        (progress, stage, clips_done, clips_total, job_id))


def process_job(job_id: str, clip_count: int, min_len: int, max_len: int, title: str):
    with db() as con:
        job = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        con.execute("UPDATE jobs SET status='processing',progress=0,stage='Analyzing gameplay',clips_done=0,clips_total=? WHERE id=?",
                    (clip_count, job_id))
    try:
        if not ffmpeg_ok():
            raise RuntimeError("FFmpeg and ffprobe were not found. Install FFmpeg and add it to Windows PATH.")
        source = Path(job["source_path"])
        duration, scores = sample_motion_scores(
            source, progress_callback=lambda p: update_job_progress(job_id, p, "Analyzing gameplay")
        )
        update_job_progress(job_id, 42, "Selecting racing moments", 0, clip_count)
        clip_len = min(max_len, max(min_len, 20))
        candidates = find_candidates(scores, duration, clip_count, clip_len)
        if not candidates:
            raise RuntimeError(
                "No sufficiently long racing-battle section was detected. "
                "The selector looks for active-driving HUD plus visible rival-traffic activity, "
                "and skips menus, car showcases, countdowns and results screens. "
                "Try a longer source video with several cars visible on track."
            )
        out_dir = OUTPUTS / job_id
        out_dir.mkdir(parents=True, exist_ok=True)
        for i, (start, end, score, competition) in enumerate(candidates, 1):
            filename = f"forza_short_{i}.mp4"
            def render_progress(pct, index=i):
                overall = 42 + int(((index - 1) + pct / 100) / len(candidates) * 58)
                update_job_progress(job_id, overall, f"Rendering Short {index} of {len(candidates)}",
                                    index - 1, len(candidates))
            make_vertical_clip(source, out_dir / filename, start, end-start, render_progress)
            meta = captions(title)
            with db() as con:
                con.execute("""INSERT OR REPLACE INTO clips
                    (id,job_id,filename,title,description,start_seconds,end_seconds,duration_seconds,motion_score,competition_score)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (f"{job_id}_{i}", job_id, filename, meta["title"], meta["description"],
                     round(start,1), round(end,1), round(end-start,1), round(score,3), round(competition,3)))
            update_job_progress(job_id, 42 + int(i / len(candidates) * 58),
                                f"Rendered Short {i} of {len(candidates)}", i, len(candidates))
        
        update_job_progress(job_id, 95, "Finishing clips",
                            len(candidates), len(candidates))

        with db() as con:
            con.execute("UPDATE jobs SET status='completed',progress=100,stage='Completed',clips_done=?,clips_total=?,error='' WHERE id=?",
                        (len(candidates), len(candidates), job_id))

    except Exception as exc:
        print(f"\n[JOB ERROR] Job ID: {job_id}", flush=True)
        print(f"[JOB ERROR] {type(exc).__name__}: {exc}", flush=True)
        traceback.print_exc()

        with db() as con:
            con.execute(
                "UPDATE jobs SET status='failed',stage='Failed',error=? WHERE id=?",
                (str(exc), job_id)
            )


@app.get("/")
def home():
    return FileResponse(FRONTEND / "index.html")


@app.get("/api/status")
def status():
    with db() as con:
        jobs = con.execute("SELECT COUNT(*) n FROM jobs").fetchone()["n"]
        clips = con.execute("SELECT COUNT(*) n FROM clips").fetchone()["n"]
    return {
        "app": "RAW KILLER GAMING Clip Studio",
        "upload_limit_mb": 1024,
        "ffmpeg": ffmpeg_ok(),
        "jobs": jobs,
        "clips": clips
    }


@app.post("/api/upload")
async def upload_video(background: BackgroundTasks, file: UploadFile = File(...),
                       title: str = Form(""), clip_count: int = Form(3),
                       min_len: int = Form(15), max_len: int = Form(25)):
    if clip_count not in (2, 3) or not (15 <= min_len <= max_len <= 30):
        raise HTTPException(400, "Invalid clip settings.")
    original = Path(file.filename or "racing_video.mp4").name
    job_id = datetime.now().strftime("%Y%m%d%H%M%S%f")
    destination = UPLOADS / f"{job_id}_{safe_slug(original)}{Path(original).suffix.lower()}"
    total = 0
    try:
        with destination.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "Video exceeds the 1 GB upload limit.")
                out.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    if total == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(400, "Uploaded file is empty.")
    with db() as con:
        con.execute("INSERT INTO jobs(id,source_name,source_path,status,created_at) VALUES(?,?,?,?,?)",
                    (job_id, original, str(destination), "queued", datetime.now().isoformat(timespec="seconds")))
    background.add_task(process_job, job_id, clip_count, min_len, max_len, title or Path(original).stem)
    return {"job_id": job_id, "filename": original, "size_bytes": total, "status": "queued"}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    with db() as con:
        job = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not job:
            raise HTTPException(404, "Job not found.")
        clips = con.execute("SELECT * FROM clips WHERE job_id=? ORDER BY start_seconds", (job_id,)).fetchall()
    return {"job": dict(job), "clips": [dict(c) for c in clips]}


@app.get("/api/clips")
def list_clips():
    with db() as con:
        rows = con.execute("SELECT * FROM clips ORDER BY rowid DESC").fetchall()
    return [dict(r) for r in rows]


@app.delete("/api/clips/{clip_id}")
def delete_clip(clip_id: str):
    """Delete one generated Short and its rendered file."""
    with db() as con:
        row = con.execute("SELECT * FROM clips WHERE id=?", (clip_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Short not found.")
        con.execute("DELETE FROM clips WHERE id=?", (clip_id,))
    clip_path = OUTPUTS / row["job_id"] / row["filename"]
    clip_path.unlink(missing_ok=True)
    parent = clip_path.parent
    if parent.exists() and not any(parent.iterdir()):
        parent.rmdir()
    return {"deleted": True, "clip_id": clip_id}


@app.delete("/api/clips")
def clear_all_clips():
    """Clear generated Shorts, jobs and rendered files. Original uploads are kept."""
    with db() as con:
        count = con.execute("SELECT COUNT(*) AS n FROM clips").fetchone()["n"]
        con.execute("DELETE FROM clips")
        con.execute("DELETE FROM jobs")
    for folder in OUTPUTS.iterdir():
        if folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
        elif folder.is_file() and folder.name != ".gitkeep":
            folder.unlink(missing_ok=True)
    return {"deleted": count, "cleared": True}


@app.get("/api/clips/{clip_id}/video")
def clip_video(clip_id: str):
    with db() as con:
        row = con.execute("SELECT * FROM clips WHERE id=?", (clip_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Clip not found.")
    path = OUTPUTS / row["job_id"] / row["filename"]
    if not path.exists():
        raise HTTPException(404, "Clip file is missing.")
    return FileResponse(path, media_type="video/mp4", filename=row["filename"])




@app.get("/api/clips/{clip_id}/download")
def download_clip(clip_id: str):
    with db() as con:
        row = con.execute("SELECT * FROM clips WHERE id=?", (clip_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Clip not found.")
    path = OUTPUTS / row["job_id"] / row["filename"]
    if not path.exists():
        raise HTTPException(404, "Clip file is missing.")
    return FileResponse(path, media_type="video/mp4", filename=row["filename"], content_disposition_type="attachment")


@app.get("/api/clips/download-all")
def download_all_clips():
    import zipfile
    archive = DATA / f"raw_killer_shorts_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    with db() as con:
        rows = con.execute("SELECT job_id, filename FROM clips ORDER BY rowid").fetchall()
    if not rows:
        raise HTTPException(404, "No Shorts are available to download.")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for row in rows:
            path = OUTPUTS / row["job_id"] / row["filename"]
            if path.exists():
                bundle.write(path, arcname=row["filename"])
    if not archive.exists() or archive.stat().st_size == 0:
        raise HTTPException(404, "No rendered clip files were found.")
    return FileResponse(archive, media_type="application/zip", filename=archive.name)


