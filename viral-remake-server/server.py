#!/usr/bin/env python3
"""Render server: UI + serial job queue, disk-persistent job state.

Local:  python3 server.py                  -> http://127.0.0.1:8765
Public: HOST/PORT env (Railway sets PORT; HOST then defaults to 0.0.0.0).
Optional shared-secret auth: set VR_TOKEN and /api/* + /output/* require
header `X-VR-Token: <token>` or `?token=<token>`; /healthz and the UI
pages stay open. CORS is wide open (*) so a statically hosted UI on
another origin (e.g. Cloudflare Pages) can call this API.
Rendering stays server-side (long FFmpeg tasks don't fit Workers).

Persistence: every job transition (queued/rendering/done/failed) is
written atomically to VR_STATE_FILE (default data/jobs.json). On startup
the table is reloaded: done/failed jobs stay queryable and downloadable,
queued/rendering jobs are re-queued (a rendering job at kill time is
re-rendered from scratch), and orphan output/<job-id>/final.mp4 dirs
from before persistence existed are adopted as done jobs. Point
VR_STATE_FILE and VR_OUTPUT_DIR at a mounted volume to survive
redeploys on ephemeral-disk hosts."""
import hmac, json, os, queue, re, sys, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
sys.path.insert(0, str(Path(__file__).parent/"pipeline"))
from fetch import fetch_audio, transcribe, rewrite
from viral_remake import run, TEMPLATES
import templates as tplmod, inspiration as inspmod

ROOT = Path(__file__).parent
OUTPUT_DIR = Path(os.environ.get("VR_OUTPUT_DIR") or ROOT/"output")
STATE_FILE = Path(os.environ.get("VR_STATE_FILE") or ROOT/"data"/"jobs.json")
JOBS = {}; Q = queue.Queue(); LOCK = threading.Lock()
MAX_BODY = 1_000_000; MAX_JOBS_KEPT = 500
STARTED_AT = time.time(); RECOVERED = 0; LAST_SAVE_ERROR = ""
JOB_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,80}$")
ORPHAN_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")

def _save_locked():
    """Atomically persist JOBS. Caller must hold LOCK."""
    global LAST_SAVE_ERROR
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_name(f".{STATE_FILE.name}.{os.getpid()}.tmp")
        payload = {"version": 1, "saved_at": time.time(), "jobs": JOBS}
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, STATE_FILE)
        LAST_SAVE_ERROR = ""
    except Exception as e:  # keep serving; /healthz surfaces the error
        LAST_SAVE_ERROR = str(e)[:300]
        print(f"WARN: job state save failed: {e}", flush=True)

def save_jobs():
    with LOCK:
        _save_locked()

def _note(job, msg):
    with LOCK:
        job.setdefault("notes", []).append(msg)
        job["updated_at"] = time.time()
        _save_locked()

def _set_status(job, status, **extra):
    with LOCK:
        job["status"] = status; job.update(extra)
        job["updated_at"] = time.time()
        _save_locked()

def load_jobs():
    """Reload persisted jobs, adopt orphan outputs, re-queue unfinished.
    Returns number of jobs recovered from disk."""
    global RECOVERED
    loaded = {}
    try:
        raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        loaded = raw.get("jobs", raw) if isinstance(raw, dict) else {}
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"WARN: job state load failed ({e}); starting from outputs", flush=True)
    recovered = 0
    with LOCK:
        for jid, job in loaded.items():
            if not JOB_ID_RE.match(str(jid)) or not isinstance(job, dict):
                continue
            job["id"] = jid
            JOBS[jid] = job; recovered += 1
        # Adopt pre-persistence outputs: output/<job-id>/final.mp4 with no record.
        if OUTPUT_DIR.is_dir():
            for d in sorted(OUTPUT_DIR.iterdir()):
                if d.name in JOBS or not ORPHAN_RE.match(d.name):
                    continue
                mp4 = d/"final.mp4"
                if mp4.is_file():
                    JOBS[d.name] = {"id": d.name, "status": "done", "topic": "",
                                    "notes": ["recovered from output dir (pre-persistence job)"],
                                    "created_at": mp4.stat().st_mtime,
                                    "updated_at": mp4.stat().st_mtime}
                    recovered += 1
        # Prune oldest terminal jobs beyond the cap (never queued/rendering).
        if len(JOBS) > MAX_JOBS_KEPT:
            terminal = sorted((j for j in JOBS.values()
                               if j.get("status") in ("done", "failed")),
                              key=lambda j: j.get("created_at", 0))
            for job in terminal[:len(JOBS) - MAX_JOBS_KEPT]:
                JOBS.pop(job["id"], None)
        # Normalise statuses and collect work to resume.
        resume = []
        for job in JOBS.values():
            if job.get("status") in ("queued", "rendering"):
                if job["status"] == "rendering":
                    job.setdefault("notes", []).append(
                        "server restarted mid-render; re-queued")
                job["status"] = "queued"; resume.append(job)
            elif job.get("status") == "done" and not (
                    OUTPUT_DIR/job["id"]/"final.mp4").is_file():
                job["status"] = "failed"
                job["error"] = "output missing after restart (disk wiped?)"
            elif job.get("status") not in ("done", "failed"):
                job["status"] = "failed"; job.setdefault("error", "unknown status")
        resume.sort(key=lambda j: j.get("created_at", 0))
        _save_locked()
    for job in resume:
        Q.put(job["id"])
    RECOVERED = recovered
    if recovered or resume:
        print(f"recovered {recovered} job(s) from disk, "
              f"re-queued {len(resume)} unfinished", flush=True)
    return recovered

def worker():
    while True:
        jid = Q.get()
        try:
            with LOCK:
                job = JOBS.get(jid)
            if not job:
                continue
            _set_status(job, "rendering")
            try:
                out = OUTPUT_DIR/jid
                reference = job.get("reference", "")
                if job.get("url"):
                    # Reference link -> audio -> transcript becomes the reference
                    # text. Fail soft: off the Muse VM the Groq surrogate is
                    # unavailable, and yt-dlp may hit bot walls; render anyway.
                    try:
                        audio = fetch_audio(job["url"], out/"_work"/"fetch")
                        text = transcribe(audio)
                        if text.strip():
                            reference = text
                            out.mkdir(parents=True, exist_ok=True)
                            (out/"transcript.txt").write_text(text, encoding="utf-8")
                            _note(job, f"transcribed {len(text)} chars from url")
                        else:
                            _note(job, "url transcription empty; using provided reference")
                    except Exception as e:
                        _note(job, f"url fetch/transcribe failed, continuing: {str(e)[:200]}")
                lines = None
                if job.get("rewrite"):
                    # TeleAI surrogate exists only on the Muse VM; elsewhere
                    # rewrite() raises/returns None and run() falls back to
                    # rule-based storyboard lines.
                    try:
                        lines = rewrite(job["topic"], reference)
                        _note(job, "rewrite ok" if lines else "rewrite unavailable; rule fallback")
                    except Exception as e:
                        _note(job, f"rewrite failed, rule fallback: {str(e)[:200]}")
                result = run(job["topic"], reference, out, job.get("template", "neon"),
                             lines=lines, tts=job.get("tts", True),
                             voice=job.get("voice", "zh-CN-XiaoxiaoNeural"),
                             avatar=job.get("avatar", False),
                             carousel=job.get("carousel", True),
                             scenes_override=job.get("scenes"))
                _set_status(job, "done", result=result)
            except Exception as e:
                _set_status(job, "failed", error=str(e)[:500])
        finally:
            Q.task_done()

def _relativize(obj):
    """Strip absolute filesystem paths from a job payload before serving it:
    paths under ROOT become repo-relative, other abs paths become basenames."""
    if isinstance(obj, dict):
        return {k: _relativize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_relativize(v) for v in obj]
    if isinstance(obj, str) and os.path.isabs(obj):
        try:
            return str(Path(obj).resolve().relative_to(ROOT.resolve()))
        except ValueError:
            return Path(obj).name
    return obj

def _job_payload(job):
    payload = _relativize(json.loads(json.dumps(job, ensure_ascii=False, default=str)))
    if job.get("status") == "done":
        payload["mp4_url"] = f"/output/{job['id']}/final.mp4"
    return payload

def health():
    with LOCK:
        by_status = {}
        for job in JOBS.values():
            by_status[job.get("status", "?")] = by_status.get(job.get("status", "?"), 0) + 1
        total = len(JOBS)
    return {"ok": True, "queue": Q.qsize(), "jobs": total,
            "by_status": by_status, "persistent": not LAST_SAVE_ERROR,
            "state_file": _relativize(str(STATE_FILE)),
            "recovered_on_start": RECOVERED,
            "uptime_s": round(time.time() - STARTED_AT, 1),
            "started_at": STARTED_AT,
            **({"state_error": LAST_SAVE_ERROR} if LAST_SAVE_ERROR else {})}

class H(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-VR-Token")
        self.send_header("Access-Control-Max-Age", "86400")
    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def _authed(self, query):
        token = os.environ.get("VR_TOKEN", "")
        if not token:
            return True
        given = self.headers.get("X-VR-Token") or (query.get("token") or [""])[0]
        return hmac.compare_digest(given, token)
    def do_OPTIONS(self):
        # CORS preflight never carries the token; always answer it.
        self.send_response(204); self._cors()
        self.send_header("Content-Length", "0"); self.end_headers()
    def do_GET(self):
        parsed = urlparse(self.path); path = parsed.path
        query = parse_qs(parsed.query)
        if path in ("/healthz", "/health"):
            return self._json(health())
        if path in ("/", "/index.html", "/editor.html"):
            b = (ROOT/"ui"/("editor.html" if "editor" in path else "index.html")).read_bytes()
            self.send_response(200); self._cors()
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if path.startswith(("/api/", "/output/")) and not self._authed(query):
            return self._json({"error": "unauthorized"}, 401)
        if path.startswith("/api/templates"):
            return self._json({"templates": tplmod.list_templates(), "categories": tplmod.categories()})
        if path.startswith("/api/inspiration"):
            if query.get("q"): return self._json({"items": inspmod.search(query["q"][0])})
            return self._json({"items": inspmod.browse(category=(query.get("category") or [None])[0],
                                                       platform=(query.get("platform") or [None])[0], limit=60)})
        if path in ("/api/jobs", "/api/jobs/"):
            with LOCK:
                jobs = sorted(JOBS.values(), key=lambda j: j.get("created_at", 0),
                              reverse=True)
            return self._json({"jobs": [_job_payload(j) for j in jobs[:100]]})
        if path.startswith("/api/jobs/"):
            jid = unquote(path.split("/")[3])
            with LOCK:
                job = JOBS.get(jid)
            if not job: return self._json({"error": "not found"}, 404)
            return self._json(_job_payload(job))
        if path.startswith("/output/"):
            out_root = OUTPUT_DIR.resolve()
            p = (out_root/unquote(path)[len("/output/"):]).resolve()
            if out_root in p.parents and p.is_file():
                b = p.read_bytes(); self.send_response(200); self._cors()
                self.send_header("Content-Type", {".mp4": "video/mp4", ".png": "image/png",
                    ".json": "application/json", ".txt": "text/plain; charset=utf-8"}.get(
                    p.suffix, "text/html; charset=utf-8"))
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        self._json({"error": "not found"}, 404)
    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/jobs": return self._json({"error": "not found"}, 404)
        if not self._authed(parse_qs(parsed.query)):
            return self._json({"error": "unauthorized"}, 401)
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length > MAX_BODY: return self._json({"error": "body too large"}, 413)
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, UnicodeDecodeError):
            return self._json({"error": "invalid json"}, 400)
        if not isinstance(data, dict) or not data.get("topic"):
            return self._json({"error": "topic required"}, 400)
        jid = time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:6]
        now = time.time()
        with LOCK:
            JOBS[jid] = {"id": jid, "status": "queued", "topic": data["topic"],
                         "reference": data.get("reference", ""), "url": data.get("url", ""),
                         "rewrite": bool(data.get("rewrite")),
                         "template": data.get("template", "neon") if data.get("template") in TEMPLATES else "neon",
                         "tts": data.get("tts", True), "voice": data.get("voice", "zh-CN-XiaoxiaoNeural"),
                         "avatar": bool(data.get("avatar")), "carousel": data.get("carousel", True),
                         "scenes": data.get("scenes") if isinstance(data.get("scenes"), list) else None,
                         "notes": [], "created_at": now, "updated_at": now}
            _save_locked()  # on disk before the 202 goes out
        Q.put(jid); self._json({"id": jid, "status": "queued"}, 202)
    def log_message(self, *a): pass

if __name__ == "__main__":
    host = os.environ.get("HOST") or ("0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    port = int(os.environ.get("PORT", "8765"))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    load_jobs()
    threading.Thread(target=worker, daemon=True).start()
    server = ThreadingHTTPServer((host, port), H)
    server.daemon_threads = True
    print(f"viral-remake on http://{host}:{port} (serial render queue, "
          f"auth {'on' if os.environ.get('VR_TOKEN') else 'off'}, "
          f"state {STATE_FILE}, recovered {RECOVERED})", flush=True)
    server.serve_forever()
