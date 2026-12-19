# Popost free-pool adapters — source this before running popost video steps.
#   source pipeline/popost_env.sh
#   python3 pipeline/llm_proxy.py &   # only needed for model steps (plan/scene write)
# Zero Popost credits: ASR=Groq Whisper, TTS=edge-tts chain, LLM=TeleAI,
# all keys via secure surrogates; POPOST_LLM_KEY below is a dummy the local
# proxy ignores. See POPOST-INTEGRATION.md.
_POPOST_PIPE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
export POPOST_ASR_CMD="python3 $_POPOST_PIPE_DIR/popost_asr.py"
export POPOST_TTS_CMD="python3 $_POPOST_PIPE_DIR/popost_tts.py"
export POPOST_LLM_URL="http://127.0.0.1:8791/v1"
export POPOST_LLM_MODEL="Xing4.1-Preview"
export POPOST_LLM_KEY="local-proxy"
unset _POPOST_PIPE_DIR
