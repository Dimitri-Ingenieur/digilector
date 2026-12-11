#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
# digilector - End the silence of the slides.
# Wrapper with defaults for a local, offline setup: the voice comes from audilekt (Drama 3). If
# audilekt is not running yet (e.g. as a systemd service), it is started for the TTS stage only.
#
#   ./digilector.sh deck.pptx [-o deck.mp4] [--pdf export.pdf] [--notes notes.txt]
#   ./digilector.sh --web        web interface in the browser (port 8091), same settings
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

# audilekt checkout (contains tts_webui.py) and the Python of its conda environment
AUDILEKT_DIR="${AUDILEKT_DIR:-$HOME/audilekt}"
AUDILEKT_PY="${AUDILEKT_PY:-$HOME/miniconda3/envs/audilekt/bin/python}"

export TTS="${TTS:-speech}"
export TTS_URL="${TTS_URL:-http://127.0.0.1:8090/v1/audio/speech}"
# voice: TTS_VOICE = a voice in audilekt/voices/ (recommended) or TTS_REF_WAV = an inline sample with
# its transcript next to it (sample.txt); ~/voice/sample.wav is used if neither is set
if [ -z "${TTS_REF_WAV:-}" ] && [ -z "${TTS_VOICE:-}" ] && [ -f "$HOME/voice/sample.wav" ]; then
  TTS_REF_WAV="$HOME/voice/sample.wav"
fi
export TTS_REF_WAV="${TTS_REF_WAV:-}"
if [ -z "${TTS_SERVER:-}" ] && [ -f "$AUDILEKT_DIR/tts_webui.py" ]; then
  export TTS_SERVER="$AUDILEKT_PY tts_webui.py" TTS_SERVER_CWD="$AUDILEKT_DIR"
fi

# LLM for sentence -> element matching. If a service already answers at LLM_URL, it is used
# (it must leave room for Drama 3, see min_free_gib in audilekt's config). Otherwise digilector
# starts LLM_SERVER for the matching stage only and asks audilekt to free its VRAM first, see
# digilector.env.example.
export LLM_URL="${LLM_URL:-http://127.0.0.1:8000/v1}"
export LLM_SERVER="${LLM_SERVER:-}"

export STYLE="${STYLE:-box}" JOBS="${JOBS:-6}"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
if [ "${1:-}" = "--web" ]; then
  exec "${DIGILECTOR_PY:-python3}" "$HERE/digilector_web.py"
fi
exec "${DIGILECTOR_PY:-python3}" "$HERE/digilector.py" "$@"
