# Deploying Viral Remake (Railway)

The render server (`server.py`) is a plain Python HTTP service with a
serial job queue. It binds `HOST`/`PORT` from the environment
(default `127.0.0.1:8765` locally; when `PORT` is set, `HOST` defaults
to `0.0.0.0`). CORS is `*`, so a UI hosted on another origin can call it.

## Railway (GitHub deploy)

1. Push this repo to GitHub (the deploy needs `Dockerfile`,
   `requirements.txt`, `railway.json`, `server.py`, `pipeline/`, `ui/`,
   `data/`; `node_modules/`, `vendor/`, `output/`, `.venv/` are
   docker-ignored and not needed).
2. Railway → **New Project → Deploy from GitHub repo** → pick the repo.
   If this project is a subdirectory of the repo, set the service's
   **Root Directory** to it. Railway detects `railway.json` and builds
   the `Dockerfile`; `PORT` is injected automatically — do not set it.
3. Service → **Variables**: set `VR_TOKEN` to a long random secret
   (see Auth below). Optional: `HOST` (defaults are fine).
4. Service → **Settings → Networking → Generate Domain** to get the
   public `https://…up.railway.app` origin.
5. Verify: `curl https://<domain>/healthz` → `{"ok": true, "queue": 0, "jobs": 0}`.
   Railway also uses `/healthz` as the deploy healthcheck
   (`railway.json`), so a broken build never replaces a healthy one.

## Auth (`VR_TOKEN`)

- If `VR_TOKEN` is unset, everything is open (local/dev mode).
- If set, `/api/*` and `/output/*` require header `X-VR-Token: <token>`
  or `?token=<token>` (the query form is handy for download links);
  otherwise `401 {"error": "unauthorized"}`. `/healthz` and the UI
  pages (`/`, `/editor.html`) stay open.
- This is one shared secret, not per-user auth. Keep the token out of
  public repos and rotate it by changing the variable (redeploys).
- Known gap: the bundled `ui/` pages do not send the token yet, so with
  `VR_TOKEN` set the built-in UI cannot submit/poll jobs (API clients
  can). Either leave `VR_TOKEN` unset for a UI-driven demo (anyone with
  the URL can render — abuse/cost risk), or set it and drive the API
  directly until the UI learns the token.

## API sketch

```bash
TOKEN=…; BASE=https://<domain>
curl $BASE/healthz
curl -X POST $BASE/api/jobs -H "X-VR-Token: $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"topic":"…","reference":"…","template":"neon","tts":true}'
# -> 202 {"id":"20261219-223500-abc123","status":"queued"}
curl $BASE/api/jobs/<id> -H "X-VR-Token: $TOKEN"   # poll until status=done
curl -o final.mp4 "$BASE/output/<id>/final.mp4?token=$TOKEN"
```

Job fields: `topic` (required), `reference`, `url`, `rewrite`,
`template`, `tts`, `voice`, `avatar`, `carousel`, `scenes`.
`GET /api/templates` and `GET /api/inspiration?q=…` also exist.

## What degrades off the Muse VM

Transcription and rewrite were wired to free-tier surrogates that only
exist on the Muse VM (credentials injected by the connector layer,
never stored in this repo):

- `url` → yt-dlp fetch works anywhere (public videos; some platforms
  bot-wall datacenter IPs), but `transcribe()` calls Groq Whisper via
  the `custom.groq` surrogate → unavailable on Railway. The worker
  fails soft: the job records a note and renders from `reference`
  (or the rule-based storyboard) instead of failing.
- `rewrite: true` → TeleAI free pool via the `custom.teleai`
  surrogate → likewise unavailable off-VM; falls back to rule-based
  storyboard lines, noted on the job.
- `tts: true` → edge-tts is a public Microsoft endpoint and works
  anywhere with internet, Railway included. No key needed.

To restore transcribe/rewrite on Railway later, give `pipeline/fetch.py`
real API keys via environment variables (e.g. `GROQ_API_KEY`) — not
done yet; do not commit keys.

## Operational notes

- **Ephemeral disk**: `output/` and the in-memory job table vanish on
  redeploy/restart. Download finished MP4s promptly; there is no
  persistent volume wired up.
- **Single replica**: jobs/queue are in-process memory and rendering is
  serial (one job at a time). Do not scale replicas — polls would hit
  instances that never saw the job.
- **Sizing**: a render is ~16s of 720×1280@30fps PIL frames piped to
  FFmpeg — CPU-bound, a few hundred MB RAM. The smallest Railway plan
  works but renders queue up; bump CPU if latency matters.
- Local run: `python3 server.py` (needs `ffmpeg`, Noto CJK fonts, and
  `pip install -r requirements.txt`). `PORT=18765 VR_TOKEN=… python3 server.py`
  mirrors the public configuration.

## 2026-12-19 实测注
VM 出口拦截隧道：cloudflared quick tunnel TLS 失败、localtunnel 无响应、serveo SSH reset。公网回源走 Railway（部署包副本 muse-workspace-site/viral-remake-server/，推 GitHub 后 Railway New Project→Deploy from GitHub→root directory=viral-remake-server→env VR_TOKEN→Generate Domain），或 Dot 物理机。UI pages.dev 填 Railway 域名+口令即可跨源提交（CORS 已开）。
