#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Smoke test without GPU or servers: builds the demo deck, renders it with dummy audio and
# keyword matching, and checks that audio and video have the same length.
#   tests/smoke_test.sh [output_dir]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$(mktemp -d)}"
mkdir -p "$OUT" && cd "$OUT"
python3 "$ROOT/examples/demo_deck.py"
TTS=dummy MAP=lexical STYLE=${STYLE:-spotdot} DEBUG=1 python3 "$ROOT/digilector.py" demo.pptx -o demo.mp4
v=$(ffprobe -v error -select_streams v:0 -show_entries stream=duration -of csv=p=0 demo.mp4)
a=$(ffprobe -v error -select_streams a:0 -show_entries stream=duration -of csv=p=0 demo.mp4)
python3 - "$v" "$a" <<'EOF'
import sys
v, a = map(float, sys.argv[1:])
print(f'video {v:.3f} s, audio {a:.3f} s')
sys.exit(1 if abs(v - a) > 0.05 else 0)
EOF
echo "smoke test passed: $OUT/demo.mp4"
