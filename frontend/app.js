const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

/* Theme Toggle (Defaults to Light, persists in localStorage) */
const rootEl = document.documentElement;
const themeToggle = $("#theme-toggle");
const themeLabel = $("#theme-label");

function applyTheme(theme) {
  const isDark = theme === "dark";
  rootEl.setAttribute("data-theme", theme);
  if (themeLabel) themeLabel.textContent = isDark ? "Light" : "Dark";
  if (themeToggle) {
    themeToggle.setAttribute(
      "aria-label",
      isDark ? "Switch to light mode" : "Switch to dark mode"
    );
  }
  try {
    localStorage.setItem("rk_clip_theme", theme);
  } catch {}
}

let savedTheme = "light";
try {
  savedTheme = localStorage.getItem("rk_clip_theme") || "light";
} catch {}
applyTheme(savedTheme);

themeToggle?.addEventListener("click", () => {
  applyTheme(rootEl.getAttribute("data-theme") === "dark" ? "light" : "dark");
});

/* Existing Clip Studio Logic */
let clips = [];
let selectedFile = null;

function toast(message) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.add("show");
  setTimeout(() => element.classList.remove("show"), 3000);
}

async function api(url, options = {}) {
  const response = await fetch(url, options);
  let data = {};
  try { data = await response.json(); } catch {}
  if (!response.ok) throw new Error(data.detail || data.message || `Request failed (${response.status})`);
  return data;
}

function showView(name) {
  $$(".view").forEach(view => view.classList.toggle("active", view.id === `view-${name}`));
  $$(".nav").forEach(button => button.classList.toggle("active", button.dataset.view === name));
  $("#page-title").textContent = name === "clips" ? "My Clips" : "Clip Studio";
  if (name === "clips") renderClips();
}

$$(".nav").forEach(button => button.addEventListener("click", () => showView(button.dataset.view)));
$$("[data-goto]").forEach(button => button.addEventListener("click", () => showView(button.dataset.goto)));
$("#hero-upload").addEventListener("click", () => $("#video-file").click());

const dropzone = $("#dropzone");
dropzone.addEventListener("dragover", event => {
  event.preventDefault();
  dropzone.classList.add("dragover");
});
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", event => {
  event.preventDefault();
  dropzone.classList.remove("dragover");
  if (event.dataTransfer.files[0]) selectFile(event.dataTransfer.files[0]);
});
$("#video-file").addEventListener("change", event => {
  if (event.target.files[0]) selectFile(event.target.files[0]);
});

function selectFile(file) {
  if (file.size > 1024 * 1024 * 1024) {
    toast("File exceeds the 1 GB limit.");
    return;
  }
  selectedFile = file;
  $("#selected-file").hidden = false;
  $("#selected-file").textContent = `✓ ${file.name} · ${(file.size / 1024 / 1024).toFixed(1)} MB`;
  $("#process-btn").disabled = false;
}

$("#process-btn").addEventListener("click", async () => {
  if (!selectedFile) return;

  const form = new FormData();
  form.append("file", selectedFile);
  form.append("title", $("#video-title").value);
  form.append("clip_count", $("#clip-count").value);
  const duration = Number($("#clip-duration").value);
  form.append("min_len", Math.min(15, duration));
  form.append("max_len", duration);

  $("#process-btn").disabled = true;
  $("#progress-wrap").hidden = false;
  $("#processing-phase").hidden = true;
  $("#upload-percent").textContent = "0%";
  $("#upload-bar").style.width = "0%";

  try {
    const upload = await new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/upload");
      xhr.upload.onprogress = event => {
        if (event.lengthComputable) {
          const percent = Math.round(event.loaded / event.total * 100);
          $("#upload-percent").textContent = `${percent}%`;
          $("#upload-bar").style.width = `${percent}%`;
        }
      };
      xhr.onload = () => {
        let result = {};
        try { result = JSON.parse(xhr.responseText); } catch {}
        if (xhr.status >= 200 && xhr.status < 300) resolve(result);
        else reject(new Error(result.detail || "Upload failed."));
      };
      xhr.onerror = () => reject(new Error("Network error during upload."));
      xhr.send(form);
    });

    $("#processing-phase").hidden = false;
    toast("Upload complete. Analyzing gameplay…");
    await pollJob(upload.job_id);
  } catch (error) {
    toast(error.message);
    $("#progress-text").textContent = "Could not process video";
  } finally {
    $("#process-btn").disabled = !selectedFile;
  }
});

async function pollJob(jobId) {
  for (let attempt = 0; attempt < 1800; attempt++) {
    const result = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
    const job = result.job;
    const percent = Number(job.progress || 0);
    $("#progress-text").textContent = job.stage || "Processing video…";
    $("#progress-percent").textContent = `${percent}%`;
    $("#progress-bar").style.width = `${percent}%`;
    $("#progress-detail").textContent = job.clips_total
      ? `${job.clips_done || 0} of ${job.clips_total} clips rendered`
      : "Scanning gameplay for candidate racing moments";

    if (job.status === "completed") {
      clips = await api("/api/clips");
      renderClips();
      $("#progress-text").textContent = `Completed · ${result.clips.length} clips created`;
      $("#progress-percent").textContent = "100%";
      $("#progress-bar").style.width = "100%";
      await refreshStats();
      toast(`${result.clips.length} clips created successfully.`);
      return;
    }
    if (job.status === "failed") throw new Error(job.error || "Video processing failed.");
    await new Promise(resolve => setTimeout(resolve, 1500));
  }
  throw new Error("Processing is taking longer than expected. Check the workspace again shortly.");
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[char]));
}

function renderClips() {
  const card = clip => `
    <article class="clip-card">
      <video controls preload="metadata" src="/api/clips/${encodeURIComponent(clip.id)}/video"></video>
      <div class="clip-body">
        <h4>${escapeHtml(clip.title)}</h4>
        <p>${Number(clip.start_seconds).toFixed(1)}s – ${Number(clip.end_seconds).toFixed(1)}s · ${Number(clip.duration_seconds).toFixed(1)}s</p>
        <div class="clip-meta">
          <span>Race-battle score ${Number(clip.competition_score || 0).toFixed(2)}</span>
          <span>${escapeHtml(clip.filename)}</span>
        </div>
        <div class="clip-actions">
          <a class="btn secondary" href="/api/clips/${encodeURIComponent(clip.id)}/download">↓ Download MP4</a>
          <button class="clip-delete" data-delete-clip="${escapeHtml(clip.id)}">Delete clip</button>
        </div>
      </div>
    </article>`;

  const empty = '<div class="empty-icon">▣</div><strong>No clips generated yet</strong><span>Import gameplay to create your first clips.</span>';
  $("#all-clips").className = clips.length ? "clip-grid" : "clip-grid empty-state";
  $("#all-clips").innerHTML = clips.length ? clips.map(card).join("") : empty;
  $("#recent-clips").className = clips.length ? "clip-grid" : "clip-grid empty-state";
  $("#recent-clips").innerHTML = clips.length ? clips.slice(0, 3).map(card).join("") : empty;

  $("#stat-clips").textContent = clips.length;
  $("#clear-all-clips").disabled = clips.length === 0;
  $("#download-all-clips").disabled = clips.length === 0;

  $$("[data-delete-clip]").forEach(button => {
    button.addEventListener("click", () => deleteOneClip(button.dataset.deleteClip));
  });
}

async function deleteOneClip(id) {
  const clip = clips.find(item => item.id === id);
  if (!clip || !confirm(`Delete ${clip.filename}? This removes the rendered MP4.`)) return;
  try {
    await api(`/api/clips/${encodeURIComponent(id)}`, { method: "DELETE" });
    clips = clips.filter(item => item.id !== id);
    renderClips();
    await refreshStats();
    toast("Clip deleted.");
  } catch (error) {
    toast(error.message);
  }
}

$("#clear-all-clips").addEventListener("click", async () => {
  if (!clips.length || !confirm("Delete all generated clips and their rendered files? Original uploaded gameplay videos will be kept.")) return;
  try {
    const result = await api("/api/clips", { method: "DELETE" });
    clips = [];
    renderClips();
    await refreshStats();
    toast(`${result.deleted} clips cleared.`);
  } catch (error) {
    toast(error.message);
  }
});

$("#download-all-clips").addEventListener("click", () => {
  if (clips.length) window.location.href = "/api/clips/download-all";
});

async function refreshStats() {
  try {
    const status = await api("/api/status");
    $("#stat-jobs").textContent = status.jobs;
    $("#stat-clips").textContent = status.clips;
  } catch (error) {
    toast(error.message);
  }
}

async function initialize() {
  try {
    clips = await api("/api/clips");
    renderClips();
    await refreshStats();
  } catch (error) {
    toast(error.message);
  }
}

initialize();