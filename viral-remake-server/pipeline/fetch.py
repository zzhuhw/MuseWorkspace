#!/usr/bin/env python3
"""Link fetch + transcription + rewrite hooks (all free-tier, no keys in files).
yt-dlp (project .venv) -> audio -> Groq Whisper (secure-connector surrogate)
-> transcript text. Rewrite: TeleAI free pool via its helper CLI."""
import json, subprocess, sys, urllib.request, uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")

def fetch_audio(url, workdir):
    workdir = Path(workdir); workdir.mkdir(parents=True, exist_ok=True)
    ytdlp = ROOT/".venv/bin/yt-dlp"
    cmd = [str(ytdlp) if ytdlp.exists() else "yt-dlp", "-x", "--audio-format", "mp3",
           "--no-playlist", "--max-filesize", "40M", "-o", str(workdir/"ref.%(ext)s"), url]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    files = list(workdir.glob("ref.*"))
    if r.returncode or not files:
        raise RuntimeError("yt-dlp failed: " + (r.stderr or r.stdout)[-400:])
    return files[0]

def transcribe(audio_path):
    """Groq Whisper large-v3-turbo via custom.groq surrogate (key never in file)."""
    from dynamic_credentials import add_surrogate_to_request, read_json_response
    boundary = "----vr" + uuid.uuid4().hex
    data = Path(audio_path).read_bytes()
    body = b""
    for name, val in [("model", "whisper-large-v3-turbo"), ("response_format", "json")]:
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n".encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"{Path(audio_path).name}\"\r\nContent-Type: audio/mpeg\r\n\r\n").encode()
    body += data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/audio/transcriptions", data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                 "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"})
    add_surrogate_to_request(req, "custom.groq", allowed_hosts=["api.groq.com"])
    with urllib.request.urlopen(req, timeout=180) as resp:
        return read_json_response(resp).get("text", "")

def transcribe_words(audio_path, language=None):
    """Groq Whisper verbose_json with word timestamps (Popost ASR shape).

    Returns {"language", "text", "duration", "words": [{text,start,end,
    confidence}], "segments": [...]}. Groq word objects carry no
    probability, so confidence is 1.0 for real word timestamps; callers
    that synthesize timings (fallback) must mark lower confidence.
    """
    from dynamic_credentials import add_surrogate_to_request, read_json_response
    boundary = "----vr" + uuid.uuid4().hex
    data = Path(audio_path).read_bytes()
    fields = [("model", "whisper-large-v3-turbo"),
              ("response_format", "verbose_json"),
              ("timestamp_granularities[]", "word"),
              ("timestamp_granularities[]", "segment"),
              ("temperature", "0")]
    if language:
        fields.append(("language", language))
    body = b""
    for name, val in fields:
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n".encode()
    ctype = "audio/wav" if Path(audio_path).suffix.lower() == ".wav" else "audio/mpeg"
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"{Path(audio_path).name}\"\r\nContent-Type: {ctype}\r\n\r\n").encode()
    body += data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/audio/transcriptions", data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                 "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"})
    add_surrogate_to_request(req, "custom.groq", allowed_hosts=["api.groq.com"])
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = read_json_response(resp)
    words = [{"text": w.get("word", ""), "start": round(float(w.get("start", 0)), 3),
              "end": round(float(w.get("end", 0)), 3), "confidence": 1.0}
             for w in raw.get("words") or [] if str(w.get("word", "")).strip()]
    lang = str(raw.get("language") or language or "zh")
    lang = {"chinese": "zh", "english": "en", "japanese": "ja",
            "korean": "ko"}.get(lang.lower(), lang)
    return {"language": lang,
            "text": raw.get("text", ""), "duration": raw.get("duration"),
            "words": words, "segments": raw.get("segments") or []}

def rewrite(topic, reference):
    """Free-model rewrite via TeleAI surrogate, ample max_tokens (thinking mode)."""
    from dynamic_credentials import add_surrogate_to_request, read_json_response
    prompt = (f"你是短视频编导。参考结构文本：{reference[:1500]}\n主题：{topic}\n"
              "按钩子-痛点-转折-证据-行动五段，为主题写5句口播，每句≤28字，"
              "只输出JSON数组5个字符串，不要解释。复刻结构节奏，不抄参考原句。")
    body = json.dumps({"model": "Xing4.1-Preview", "max_tokens": 4096,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api-maas.teleai.com.cn/v1/chat/completions",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    add_surrogate_to_request(req, "custom.teleai", allowed_hosts=["api-maas.teleai.com.cn"])
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            content = read_json_response(resp)["choices"][0]["message"]["content"]
        lines = json.loads(content[content.find("["):content.rfind("]") + 1])
        if isinstance(lines, list) and len(lines) >= 5:
            return [str(x)[:60] for x in lines[:5]]
    except Exception:
        pass
    return None

if __name__ == "__main__":
    url = sys.argv[1]; wd = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT/"output/_fetch"
    audio = fetch_audio(url, wd); print("audio:", audio)
    print(transcribe(audio))
