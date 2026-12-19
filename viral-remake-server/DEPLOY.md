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

- **Disk persistence (2026-12-19)**: job state is written atomically to
  `VR_STATE_FILE` (default `data/jobs.json`) on every transition. On
  restart, done/failed jobs stay queryable/downloadable, queued/rendering
  jobs re-queue, and orphan `output/<job-id>/final.mp4` dirs are adopted.
  On ephemeral-disk hosts mount a volume and set both `VR_STATE_FILE`
  and `VR_OUTPUT_DIR` onto it, otherwise a redeploy still wipes both.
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


## Own VM (Muse server) — persistence, health, autostart

Verified 2026-12-19 on this VM:

- Run / watchdog: `deploy/ensure-running.sh` (idempotent; starts the
  server detached only when `/healthz` is down, pid in `data/server.pid`,
  log in `data/server.log`). `deploy/run-server.sh` is the foreground
  launcher; `HOST`/`PORT`/`VR_TOKEN`/`VR_STATE_FILE`/`VR_OUTPUT_DIR` env.
- Health: `GET /healthz` (alias `/health`) ->
  `{ok, queue, jobs, by_status, persistent, state_file,
  recovered_on_start, uptime_s, started_at}`.
- Persistence test: `deploy/test-persistence.sh [port]` — submit->done->
  `kill -9`->restart->status recovered->download hash check, plus
  kill-mid-render->re-queue->done. PASS 2026-12-19 (jobs
  20261219-150614-1e9a8f, 20261219-150712-482f5c).
- Autostart: `deploy/install-autostart.sh` installs a systemd user unit
  (`deploy/viral-remake.service`) when `systemctl --user` works, else
  crontab `@reboot` + per-minute watchdog when crontab exists. On this
  Muse VM neither is available (PID 1 is systemd but no user bus;
  no crontab binary) — the installer exits 2 and prints manual options.
  Equivalent here: schedule `deploy/ensure-running.sh` from a Muse
  cron/hook (every few minutes); after a VM replacement re-run the
  installer (workspace files survive, systemd/cron state may not).
- UI restart prompt: `ui/index.html` polls `/healthz` every 5s, shows
  offline/restarting state with a reconnect button, and auto-resumes
  polling the last job (`vr_last_job`) after reload or backend restart.

## HyperFrames native render on this VM (verified 2026-12-19)

System Chrome cannot be used: `/opt/hatch/bin/hatch-chromium-sandbox`
and `/opt/meta-chromium/chrome` both exit 13 ("Hatch WebGL domain
policy is required"), and `hyperframes browser ensure` refuses the
group-writable workspace cache / needs ~512MB in the 512MB `/tmp`.
Working recipe (own resources, Chrome for Testing headless shell):

```bash
./node_modules/.bin/browsers install chrome-headless-shell@stable --path $PWD/.hf-browser
TMPDIR=$PWD/.hf-tmp \
HYPERFRAMES_BROWSER_PATH=$PWD/.hf-browser/chrome-headless-shell/linux-159.0.8154.112/chrome-headless-shell-linux64/chrome-headless-shell \
HYPERFRAMES_EXTRACT_CACHE_DIR=$PWD/.hf-cache \
./node_modules/.bin/hyperframes render -c output/demo-v3/project.html \
  -o output/hyperframes-render.mp4 --workers 1 --low-memory-mode \
  --no-browser-gpu --frames-cache-dir $PWD/.hf-cache
```

Result: `output/hyperframes-render.mp4` 22.7s / 720x1280 / 30fps /
H.264 / 3,204,924 bytes, rendered in 63.5s; frame check
`output/hyperframes-frame.png`. `.hf-browser/` (282MB) is gitignored.
