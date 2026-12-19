# Popost free-pool integration

Popost (clone: `~/workspace/projects/viral-remake-eval/popost`, self-use)
lets external tools fill its speech/model slots via env vars. These
adapters fill them from our free pool, so Popost steps run with
**zero Popost credits** and no account: ASR = Groq Whisper, TTS =
edge-tts chain, LLM = TeleAI Xing4.1-Preview. All real keys stay in
secure-connector surrogates (`custom.groq` / `custom.teleai`); no
credential is in any file here — `POPOST_LLM_KEY=local-proxy` is a
dummy the local proxy ignores.

## Files

| File | Slot | Protocol |
|---|---|---|
| `popost_asr.py` | `POPOST_ASR_CMD` | `cmd <audio.wav 16k mono> <out.json> [language]` → `{"language":"zh","words":[{"text","start","end","confidence"}]}` |
| `popost_tts.py` | `POPOST_TTS_CMD` | `cmd <text.txt> <out.wav> [voice] [speed]` → mono 24 kHz PCM16 WAV |
| `llm_proxy.py` | `POPOST_LLM_URL/MODEL/KEY` | OpenAI-compat `POST /v1/chat/completions`, `GET /v1/models` on `127.0.0.1:8791` |
| `popost_env.sh` | — | exports all of the above |
| `fetch.py: transcribe_words()` | — | Groq `verbose_json` word timestamps behind the ASR adapter |

## Usage

```bash
cd ~/workspace/projects/viral-remake
source pipeline/popost_env.sh
python3 pipeline/llm_proxy.py &        # only for model steps (plan, template see, scene write)
# then run popost video steps as usual, e.g. describe / plan --voice / template fill --speak
```

Details:

- **ASR**: Groq `whisper-large-v3-turbo`, `verbose_json` +
  `timestamp_granularities[]=word`. Groq words carry no probability,
  so real timestamps get `confidence: 1.0`. If words are missing,
  tokens are spread evenly over segments/duration with
  `confidence: 0.5` (estimated — visible in the output). Free-tier
  Groq limits apply (100/day/model per current pool notes).
- **TTS**: `tts.synth()` chain — edge-tts neural voices first
  (default `zh-CN-XiaoxiaoNeural`; aliases `xiaoxiao/yunxi/xiaoyi/
  yunjian/yunyang/xiaobei` or full `*Neural` names), Groq Orpheus for
  English, labeled formant placeholder offline (stderr logs the
  engine + `placeholder=` flag — never ship placeholder audio as
  speech). Numeric/unknown voice ids (e.g. Kokoro speaker numbers
  from Popost templates) map to the default voice. `speed != 1`
  uses ffmpeg `atempo`. No `<out.wav>.words.json` is written
  (timings would be estimates); run the ASR adapter on the wav for
  real word times.
- **LLM proxy**: forwards to TeleAI via surrogate; loopback only.
  `max_tokens` is floored at 4096 (Xing4.1 thinking mode otherwise
  eats the budget and returns empty content). No streaming — a
  `"stream": true` request gets a plain JSON reply. Port override:
  `LLM_PROXY_PORT`. The TeleAI token pack expires ~2027-01-13;
  after that, point `_forward()` at the next free-pool leg.

## Reference fetch path (yt-dlp)

To get reference audio/text without Popost credits, reuse
`pipeline/fetch.py`:

```python
from fetch import fetch_audio, transcribe, transcribe_words
audio = fetch_audio(url, "output/_fetch")   # yt-dlp (.venv) -> ref.mp3, 40M cap
text = transcribe(audio)                   # Groq Whisper, text only
words = transcribe_words(audio, "zh")      # + word timestamps (Popost shape)
```

CLI: `python3 pipeline/fetch.py <url> [workdir]` prints the transcript.
For a Popost-shaped words file from any audio, convert to 16 kHz mono
first (`ffmpeg -i in.mp3 -ac 1 -ar 16000 ref.wav`) and call
`$POPOST_ASR_CMD ref.wav words.json zh`.

## Zero-credits + cloud-off rules

- With these env vars set, `describe` speech beats, voice-over and
  model steps are served locally/free-pool; do not buy or spend
  Popost credits, and do not connect a popost.ai account for this.
- Keep everything local: pass `--cloud off` where Popost offers it
  (e.g. `export --final --cloud off`, `present --cloud off`) so
  nothing syncs to popost.ai and no cloud-save entry is used.
- `POPOST_GEN_CMD` (paid generation) is intentionally **not** set.
