#!/usr/bin/env python3
"""Render server: UI + serial job queue.

Local:  python3 server.py                  -> http://127.0.0.1:8765
Public: HOST/PORT env (Railway sets PORT; HOST then defaults to 0.0.0.0).
Optional shared-secret auth: set VR_TOKEN and /api/* + /output/* require
header `X-VR-Token: <token>` or `?token=<token>`; /healthz and the UI
pages stay open. CORS is wide open (*) so a statically hosted UI on
another origin (e.g. Cloudflare Pages) can call this API.
Rendering stays server-side (long FFmpeg tasks don't fit Workers)."""
import hmac, json, os, queue, sys, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
sys.path.insert(0, str(Path(__file__).parent/"pipeline"))
from fetch import fetch_audio, transcribe, rewrite
from viral_remake import run, TEMPLATES
import templates as tplmod, inspiration as inspmod

ROOT = Path(__file__).parent; JOBS = {}; Q = queue.Queue()
MAX_BODY = 1_000_000

def worker():
    while True:
        jid = Q.get(); job = JOBS[jid]; job["status"] = "rendering"
        notes = job.setdefault("notes", [])
        try:
            out = ROOT/"output"/jid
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
                        notes.append(f"transcribed {len(text)} chars from url")
                    else:
                        notes.append("url transcription empty; using provided reference")
                except Exception as e:
                    notes.append(f"url fetch/transcribe failed, continuing: {str(e)[:200]}")
            lines = None
            if job.get("rewrite"):
                # TeleAI surrogate exists only on the Muse VM; elsewhere
                # rewrite() raises/returns None and run() falls back to
                # rule-based storyboard lines.
                try:
                    lines = rewrite(job["topic"], reference)
                    notes.append("rewrite ok" if lines else "rewrite unavailable; rule fallback")
                except Exception as e:
                    notes.append(f"rewrite failed, rule fallback: {str(e)[:200]}")
            job["result"] = run(job["topic"], reference, out, job.get("template", "neon"),
                                lines=lines, tts=job.get("tts", True),
                                voice=job.get("voice", "zh-CN-XiaoxiaoNeural"),
                                avatar=job.get("avatar", False),
                                carousel=job.get("carousel", True),
                                scenes_override=job.get("scenes"))
            job["status"] = "done"
        except Exception as e:
            job["status"] = "failed"; job["error"] = str(e)[:500]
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
        if path == "/healthz":
            return self._json({"ok": True, "queue": Q.qsize(), "jobs": len(JOBS)})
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
        if path.startswith("/api/jobs/"):
            jid = unquote(path.split("/")[3]); job = JOBS.get(jid)
            if not job: return self._json({"error": "not found"}, 404)
            payload = _relativize(job)
            if job.get("status") == "done":
                payload["mp4_url"] = f"/output/{jid}/final.mp4"
            return self._json(payload)
        if path.startswith("/output/"):
            out_root = (ROOT/"output").resolve()
            p = (ROOT/unquote(path).lstrip("/")).resolve()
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
        JOBS[jid] = {"id": jid, "status": "queued", "topic": data["topic"],
                     "reference": data.get("reference", ""), "url": data.get("url", ""),
                     "rewrite": bool(data.get("rewrite")),
                     "template": data.get("template", "neon") if data.get("template") in TEMPLATES else "neon",
                     "tts": data.get("tts", True), "voice": data.get("voice", "zh-CN-XiaoxiaoNeural"),
                     "avatar": bool(data.get("avatar")), "carousel": data.get("carousel", True),
                     "scenes": data.get("scenes") if isinstance(data.get("scenes"), list) else None,
                     "notes": []}
        Q.put(jid); self._json({"id": jid, "status": "queued"}, 202)
    def log_message(self, *a): pass

if __name__ == "__main__":
    host = os.environ.get("HOST") or ("0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    port = int(os.environ.get("PORT", "8765"))
    threading.Thread(target=worker, daemon=True).start()
    server = ThreadingHTTPServer((host, port), H)
    server.daemon_threads = True
    print(f"viral-remake on http://{host}:{port} (serial render queue, "
          f"auth {'on' if os.environ.get('VR_TOKEN') else 'off'})", flush=True)
    server.serve_forever()
