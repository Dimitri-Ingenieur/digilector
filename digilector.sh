#!/usr/bin/env bash
# digilector - End the silence of the slides.
# Wrapper with defaults for a local, offline setup: fish-speech (Drama 3) is started on demand
# and stopped again after the TTS stage.
#
#   ./digilector.sh deck.pptx [-o deck.mp4] [--pdf export.pdf] [--notes notes.txt]
#
# Settings: copy digilector.env.example to digilector.env and adjust it (or export the variables).
set -euo pipefail
HERE="$(dirname "$(readlink -f "$0")")"
ENVF="${DIGILECTOR_ENV:-$HERE/digilector.env}"
if [ -f "$ENVF" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$ENVF"
  set +a
fi

FISH_DIR="${FISH_DIR:-$HOME/fish-speech}"
FISH_PY="${FISH_PY:-$HOME/miniconda3/envs/fish/bin/python}"
DRAMA="${DRAMA:-$FISH_DIR/checkpoints/drama-3}"
CODEC="${CODEC:-$DRAMA/codec.pth}"
[ -f "$CODEC" ] || CODEC="$(dirname "$DRAMA")/s2-pro/codec.pth"

export TTS="${TTS:-fish}"
export TTS_URL="${TTS_URL:-http://127.0.0.1:8090/v1/tts}"
# voice sample (optional): your own voice or a synthetic one, transcript next to it (sample.txt)
if [ -z "${TTS_REF_WAV:-}" ] && [ -f "$HOME/voice/sample.wav" ]; then TTS_REF_WAV="$HOME/voice/sample.wav"; fi
export TTS_REF_WAV="${TTS_REF_WAV:-}"
export TTS_SERVER="${TTS_SERVER:-$FISH_PY tools/api_server.py --llama-checkpoint-path $DRAMA --decoder-checkpoint-path $CODEC --listen 127.0.0.1:8090}"
export TTS_SERVER_CWD="${TTS_SERVER_CWD:-$FISH_DIR}"

# LLM for sentence -> element matching. If a service already answers at LLM_URL, it is used
# (it must leave room for Drama 3, >= 48 GB VRAM). Otherwise digilector starts LLM_SERVER for
# the matching stage only, see digilector.env.example.
export LLM_URL="${LLM_URL:-http://127.0.0.1:8000/v1}"
export LLM_SERVER="${LLM_SERVER:-}"

export STYLE="${STYLE:-box}" JOBS="${JOBS:-6}"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
exec "${DIGILECTOR_PY:-python3}" "$HERE/digilector.py" "$@"
