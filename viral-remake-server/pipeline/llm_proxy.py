#!/usr/bin/env python3
"""Tiny OpenAI-compatible proxy for Popost model steps (free pool).

    python3 pipeline/llm_proxy.py          # 127.0.0.1:8791 (LLM_PROXY_PORT)
    POPOST_LLM_URL=http://127.0.0.1:8791/v1
    POPOST_LLM_MODEL=Xing4.1-Preview
    POPOST_LLM_KEY=local-proxy             # dummy; ignored here

POST /v1/chat/completions forwards to TeleAI Xing4.1-Preview via the
custom.teleai secure surrogate (real key never in a file, same pattern
as fetch.rewrite). GET /v1/models and /health answer locally.
Loopback only. Notes:
- max_tokens is raised to at least 4096: Xing4.1's default thinking
  mode eats output tokens and small budgets return empty content.
- Streaming is not proxied: "stream": true gets a plain JSON reply.
- If content comes back empty but reasoning_content is present, the
  reasoning text is copied into content so callers see something.
"""
import json, os, sys, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
MODEL = "Xing4.1-Preview"
UPSTREAM = "https://api-maas.teleai.com.cn/v1/chat/completions"
PORT = int(os.environ.get("LLM_PROXY_PORT", "8791"))


def _forward(payload):
    from dynamic_credentials import add_surrogate_to_request, read_json_response
    body_obj = {"model": MODEL,
                "messages": payload.get("messages") or [],
                "max_tokens": max(4096, int(payload.get("max_tokens") or 0))}
    for key in ("temperature", "top_p", "response_format"):
        if payload.get(key) is not None:
            body_obj[key] = payload[key]
    req = urllib.request.Request(
        UPSTREAM, data=json.dumps(body_obj).encode(), method="POST",
        headers={"Content-Type": "application/json"})
    add_surrogate_to_request(req, "custom.teleai",
                             allowed_hosts=["api-maas.teleai.com.cn"])
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = read_json_response(resp)
    for choice in data.get("choices") or []:
        msg = choice.get("message") or {}
        if not msg.get("content") and msg.get("reasoning_content"):
            msg["content"] = msg["reasoning_content"]
    return data


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            self._send(200, {"object": "list", "data": [
                {"id": MODEL, "object": "model", "owned_by": "teleai-free-pool"}]})
        elif self.path.rstrip("/").endswith("/health"):
            self._send(200, {"ok": True, "model": MODEL})
        else:
            self._send(404, {"error": {"message": "not found", "type": "invalid_request_error"}})

    def do_POST(self):
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self._send(404, {"error": {"message": "not found", "type": "invalid_request_error"}})
            return
        try:
            payload = json.loads(self.rfile.read(
                int(self.headers.get("Content-Length") or 0)) or b"{}")
            self._send(200, _forward(payload))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:500]
            self._send(e.code, {"error": {"message": f"upstream HTTP {e.code}: {detail}",
                                          "type": "upstream_error"}})
        except Exception as e:  # bad JSON, network, surrogate
            self._send(502, {"error": {"message": f"{type(e).__name__}: {e}"[:500],
                                       "type": "proxy_error"}})

    def log_message(self, fmt, *args):
        print(f"llm_proxy: {self.command} {self.path}", file=sys.stderr)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"llm_proxy: http://127.0.0.1:{PORT}/v1 -> TeleAI {MODEL} (surrogate)",
          file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
