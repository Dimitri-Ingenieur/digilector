#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Test of the speech client without GPU or network: digilector against a fake audilekt
# (tests/fake_speech_server.py) and a fake LLM (tests/fake_llm_server.py). Builds the demo deck,
# speaker text from its own notes file (one sentence contains WARNME, which the fake flags).
#   tests/speech_test.sh [output_dir]
# Ports: SPEECH_PORT (18090), SPEECH_PORT2 (18091, started by digilector itself), LLM_PORT (18000),
# FREE_PORT (18099, must stay unused).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$(mktemp -d)}"
mkdir -p "$OUT" && cd "$OUT" || exit 1
OUT="$(pwd)"
SP=${SPEECH_PORT:-18090} SP2=${SPEECH_PORT2:-18091} LP=${LLM_PORT:-18000} NP=${FREE_PORT:-18099}

# settings from the calling shell would change the runs
for v in $(compgen -e); do
  case "$v" in TTS*|LLM_*|MAP|STOP_AFTER|WORK|ALLOW_REMOTE|SERVER_TIMEOUT|FAKE_STATUS|DEBUG) unset "$v" ;; esac
done
export no_proxy="127.0.0.1,localhost${no_proxy:+,$no_proxy}" NO_PROXY="127.0.0.1,localhost${NO_PROXY:+,$NO_PROXY}"
export PYTHONIOENCODING=utf-8

port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
for p in "$SP" "$SP2" "$LP" "$NP"; do
  if port_open "$p"; then
    echo "port $p is in use - choose others via SPEECH_PORT, SPEECH_PORT2, LLM_PORT and FREE_PORT"
    exit 1
  fi
done

LOG="$OUT/calls.jsonl"
: > "$LOG"
FAKE_PID= LLM_PID=
cleanup() {
  for p in $FAKE_PID $LLM_PID; do kill "$p" 2>/dev/null; wait "$p" 2>/dev/null; done
}
trap cleanup EXIT
python3 "$ROOT/tests/fake_speech_server.py" --port "$SP" --log "$LOG" > fake_speech.out 2>&1 &
FAKE_PID=$!
for _ in $(seq 50); do port_open "$SP" && break; sleep 0.1; done
port_open "$SP" || { echo "fake audilekt did not start:"; cat fake_speech.out; exit 1; }

python3 "$ROOT/examples/demo_deck.py" > /dev/null || exit 1
cat > notes.txt <<'EOF'
--- 1
Welcome to this short test of the speech client of digilector.
That covers the basics for today.
--- 2
A cell consists of four main components, which we look at one after another.
The anode is usually made of graphite, which stores the lithium during charging.
This sentence contains the keyword WARNME, so the fake audilekt flags it as too long.
--- 3
The energy density is around two hundred and fifty watt-hours per kilogram today.
That covers the basics for today.
--- 4
[[Charging]] When charging, the lithium ions move from the cathode to the anode.
[[-]] That covers the basics for today.
EOF
python3 - <<'EOF'
import math, struct, wave
with wave.open('sample.wav', 'wb') as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(16000)
    w.writeframes(b''.join(struct.pack('<h', round(3000 * math.sin(2 * math.pi * 300 * k / 16000)))
                           for k in range(3200)))
EOF
echo "This is the verbatim transcript of the voice sample." > sample.txt

FAILED=0
ok()     { echo "ok    $1"; }
fail()   { echo "FAIL  $1"; FAILED=$((FAILED + 1)); }
expect() { if [ "$2" = "$3" ]; then ok "$1"; else fail "$1: expected '$2', got '$3'"; fi; }
has()    { if grep -qF -- "$2" "$3"; then ok "$1"; else fail "$1: '$2' not in $OUT/$3"; fi; }
hasre()  { if grep -qE -- "$2" "$3"; then ok "$1"; else fail "$1: /$2/ not in $OUT/$3"; fi; }
closed() { if port_open "$2"; then fail "$1: port $2 still open"; else ok "$1"; fi; }

# dl NAME [VAR=value ...]: digilector on the demo deck against the fake audilekt, keyword matching,
# stops after the TTS stage (STOP_AFTER= renders the video). Output in NAME.log, exit code in RC,
# MARK = number of requests logged before the run (see q).
dl() {
  local name=$1
  shift
  MARK=$(wc -l < "$LOG")
  env TTS=speech MAP=lexical STOP_AFTER=tts TTS_URL="http://127.0.0.1:$SP/v1/audio/speech" "$@" \
    python3 "$ROOT/digilector.py" demo.pptx -o demo.mp4 --notes notes.txt > "$name.log" 2>&1
  RC=$?
}

# q EXPR: Python expression over the requests logged since MARK - c: all, sp: POST /v1/audio/speech,
# stops: POST /api/backend/stop, first(pred): index of the first request in c matching pred (len(c) if
# none) - and sents: the distinct sentences of the deck; b64(path) encodes a file.
q() {
  python3 - "$LOG" "$MARK" "$1" <<'EOF'
import base64, json, sys
log, mark, expr = sys.argv[1:]
c = [json.loads(line) for line in open(log, encoding='utf-8').read().splitlines()[int(mark):]]
sp = [x for x in c if x['path'] == '/v1/audio/speech']
stops = [x for x in c if x['path'] == '/api/backend/stop']
sents = {t for s in json.load(open('demo_digilector/elements.json', encoding='utf-8')) for t, _ in s['sentences']}


def first(pred):
    return next((k for k, x in enumerate(c) if pred(x)), len(c))


def b64(path):
    return base64.b64encode(open(path, 'rb').read()).decode()


print(eval(f'({expr})'))   # in brackets: the expression may span lines
EOF
}

echo "== 1 TTS=speech TTS_VOICE=test MAP=lexical, with video"
dl run1 TTS_VOICE=test STOP_AFTER=
expect "1 digilector run" 0 "$RC"
if [ -s demo.mp4 ]; then ok "1 video written"; else fail "1 video written"; fi
dur() { ffprobe -v error -select_streams "$1:0" -show_entries stream=duration -of csv=p=0 demo.mp4; }
expect "1 audio and video equally long" True "$(python3 -c '
import sys
v, a = map(float, sys.argv[1:])
print(abs(v - a) <= 0.05)' "$(dur v)" "$(dur a)" 2>&1)"
expect "1 one request per distinct sentence" True \
  "$(q 'len(sp) == len(sents) and {x["payload"]["input"] for x in sp} == sents')"
expect "1 voice=test, response_format=wav, no seed, no references" True \
  "$(q 'all(x["payload"].get("voice") == "test" and x["payload"].get("response_format") == "wav"
            and not {"seed", "references", "sample_rate"} & x["payload"].keys() for x in sp)')"
expect "6 exactly one VRAM release, after the last sentence" True \
  "$(q 'len(stops) == 1 and first(lambda x: x["path"] == "/api/backend/stop")
        > max(k for k, x in enumerate(c) if x["path"] == "/v1/audio/speech")')"
expect "12 no Authorization header without TTS_API_KEY" True "$(q 'len(c) > 0 and all(x["authorization"] is None for x in c)')"

echo "== 2 warning of audilekt"
expect "2 warning in tts_warnings.tsv, at its time in the video" True "$(python3 - <<'EOF'
import re
rows = [r.split('\t') for r in open('demo_digilector/tts_warnings.tsv', encoding='utf-8').read().splitlines()]
m = re.search(r'(\d+):(\d+):(\d+),(\d+) --> .*\nThis sentence contains', open('demo.srt', encoding='utf-8').read())
start = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) + int(m[4]) / 1000
print(rows[0] == ['slide', 'sentence', 'time', 'warning', 'sentence_text'] and len(rows) == 2
      and rows[1][:2] == ['2', '3'] and abs(float(rows[1][2]) - start) < 0.01 and rows[1][3:] ==
      ['zu lang', 'This sentence contains the keyword WARNME, so the fake audilekt flags it as too long.'])
EOF
)"
hasre "2 warning in the log" \
  'TTS warning: slide 2, sentence 3 at 0:[0-9]{2} \(zu lang\): This sentence contains the keyword WARNME' run1.log
expect "2 summary at the end of the run" yes "$(tail -n 1 run1.log | grep -q '1 sentence with TTS warnings' && echo yes)"
n=0
for w in demo_digilector/tts/*.warn; do
  if [ -f "$w" ] && [ -f "${w%.warn}.wav" ]; then n=$((n + 1)); fi
done
expect "2 .warn next to its WAV" "1 zu lang" "$n $(cat demo_digilector/tts/*.warn 2>/dev/null)"

echo "== 3 second run, everything from the cache"
dl run2 TTS_VOICE=test
expect "3 digilector run" 0 "$RC"
expect "3 no request at all" 0 "$(q 'len(c)')"
hasre "3 warning reported again" 'TTS warning: slide 2, sentence 3 at 0:[0-9]{2} \(zu lang\)' run2.log
expect "6 no VRAM release without new sentences" 0 "$(q 'len(stops)')"

echo "== 4 TTS_RETRY_WARNED=1"
dl run3 TTS_VOICE=test TTS_RETRY_WARNED=1
expect "4 digilector run" 0 "$RC"
expect "4 exactly one new request, the WARNME sentence" True \
  "$(q 'len(sp) == 1 and "WARNME" in sp[0]["payload"]["input"]')"

echo "== 5 TTS_REF_WAV with transcript (next to TTS_VOICE)"
dl run4 TTS_REF_WAV="$OUT/sample.wav" TTS_VOICE=test
expect "5 digilector run" 0 "$RC"
expect "5 references[0] with data, media_type and text, no voice" True \
  "$(q 'len(sp) == len(sents) and all("voice" not in x["payload"] and x["payload"].get("references") ==
        [{"data": b64("sample.wav"), "media_type": "audio/wav", "text": open("sample.txt").read().strip()}]
        for x in sp)')"
has "5 TTS_VOICE ignored next to TTS_REF_WAV" "TTS_REF_WAV is set, TTS_VOICE=test is ignored" run4.log

echo "== 6 TTS_RELEASE=0"
dl run5 TTS_VOICE=test TTS_TEMP=0.7 TTS_RELEASE=0
expect "6 digilector run" 0 "$RC"
expect "6 sentences synthesized again, temperature sent, top_p not" True \
  "$(q 'len(sp) == len(sents) and all(x["payload"].get("temperature") == 0.7 and "top_p" not in x["payload"]
        for x in sp)')"
expect "6 TTS_RELEASE=0: no VRAM release" 0 "$(q 'len(stops)')"

echo "== 7 MAP=llm, digilector starts the LLM"
rm -rf demo_digilector/map_cache
dl run6 TTS_VOICE=test TTS_TEMP=0.6 MAP=llm LLM_URL="http://127.0.0.1:$LP/v1" \
  LLM_SERVER="exec python3 '$ROOT/tests/fake_llm_server.py' --port $LP --log '$LOG'"
expect "7 digilector run" 0 "$RC"
has "7 slides matched by the LLM" "slides via LLM: 4" run6.log
expect "7 VRAM release before the first LLM request and before the first speech request" True \
  "$(q 'first(lambda x: x["path"] == "/api/backend/stop") < first(lambda x: x["server"] == "llm") < len(c)
        and first(lambda x: x["path"] == "/api/backend/stop") < first(lambda x: x["path"] == "/v1/audio/speech") < len(c)')"
closed "7 LLM stopped after the matching" "$LP"

echo "== 8 unknown TTS_VOICE"
dl run7 TTS_VOICE=nobody
expect "8 aborts" 1 "$((RC != 0))"
has "8 with the list of voices" "voice 'nobody' (TTS_VOICE) not found at http://127.0.0.1:$SP, available: test" run7.log
expect "8 before any sentence" 0 "$(q 'len(sp)')"

echo "== 9 no TTS service and TTS_SERVER empty"
dl run8 TTS_VOICE=test TTS_TEMP=0.5 TTS_URL="http://127.0.0.1:$NP/v1/audio/speech"
expect "9 aborts" 1 "$((RC != 0))"
has "9 clear message" "no TTS service answers at http://127.0.0.1:$NP: start audilekt" run8.log

START="exec python3 '$ROOT/tests/fake_speech_server.py' --port $SP2 --log '$LOG'"
echo "== 10 TTS_SERVER starts the service"
dl run9 TTS_VOICE=test TTS_TEMP=0.4 TTS_URL="http://127.0.0.1:$SP2/v1/audio/speech" TTS_SERVER="$START"
expect "10 digilector run" 0 "$RC"
has "10 service started by digilector" "starting TTS server" run9.log
expect "10 sentences synthesized by it" True "$(q 'len(sp) == len(sents)')"
closed "10 port free again after the run" "$SP2"

echo "== 11 audilekt answers 503"
dl run10 TTS_VOICE=test TTS_TEMP=0.3 TTS_URL="http://127.0.0.1:$SP2/v1/audio/speech" TTS_SERVER="$START" \
  FAKE_STATUS=503
expect "11 aborts" 1 "$((RC != 0))"
has "11 message of audilekt in the output" \
  "TTS HTTP 503: Das Sprachmodell konnte in 120 s nicht starten: eine Transkription läuft." run10.log
closed "11 started service stopped after the abort" "$SP2"
if grep -qF "too little free VRAM" run10.log; then fail "11 no VRAM hint for a busy GPU"; else ok "11 no VRAM hint for a busy GPU"; fi

echo "== 11b audilekt finds too little free VRAM, an LLM still runs"
python3 "$ROOT/tests/fake_llm_server.py" --port "$LP" --log "$OUT/llm_extra.jsonl" > fake_llm.out 2>&1 &
LLM_PID=$!
for _ in $(seq 50); do port_open "$LP" && break; sleep 0.1; done
mkdir -p bin
printf '#!/bin/sh\necho "%s, python3, 40960"\necho "99999999, [Not Found], 2048"\n' "$LLM_PID" > bin/nvidia-smi
chmod +x bin/nvidia-smi
dl run10b TTS_VOICE=test TTS_TEMP=0.25 TTS_URL="http://127.0.0.1:$SP2/v1/audio/speech" TTS_SERVER="$START" \
  FAKE_STATUS=503vram LLM_URL="http://127.0.0.1:$LP/v1" PATH="$OUT/bin:$PATH"
expect "11b aborts" 1 "$((RC != 0))"
has "11b message of audilekt" "TTS HTTP 503: Das Sprachmodell konnte in 120 s nicht starten: 51 GB frei, 85 GB nötig." run10b.log
has "11b what it means" "-> too little free VRAM for the speech model of audilekt: other programs use the GPU" run10b.log
hasre "11b the GPU processes, largest first, with their command line" \
  "PID $LLM_PID: 40\.0 GiB  python3 .*fake_llm_server\.py --port $LP" run10b.log
has "11b a process of another container with its name" "PID 99999999: 2.0 GiB  [Not Found]" run10b.log
has "11b the LLM that still answers" "-> an LLM answers at http://127.0.0.1:$LP/v1: digilector only stops an LLM it started itself" run10b.log
if grep -qF "nvidia-smi shows" run10b.log; then fail "11b no nvidia-smi advice next to the list"; else ok "11b no nvidia-smi advice next to the list"; fi
expect "11b hint only once, though all sentences failed together" 1 "$(grep -cF 'too little free VRAM' run10b.log)"
kill "$LLM_PID" 2>/dev/null; wait "$LLM_PID" 2>/dev/null
dl run10c TTS_VOICE=test TTS_TEMP=0.25 FAKE_STATUS=503vram TTS_URL="http://127.0.0.1:$SP2/v1/audio/speech" \
  TTS_SERVER="$START" LLM_URL="http://127.0.0.1:$NP/v1" PATH="$OUT/bin:$PATH"
has "11b without an LLM: hint still there" "-> too little free VRAM" run10c.log
if grep -qF "an LLM answers" run10c.log; then fail "11b without an LLM: no LLM line"; else ok "11b without an LLM: no LLM line"; fi

echo "== 12 TTS_API_KEY"
dl run11 TTS_VOICE=test TTS_TEMP=0.2 TTS_API_KEY=geheim
expect "12 digilector run" 0 "$RC"
expect "12 Authorization: Bearer geheim on every request" True \
  "$(q 'len(sp) > 0 and all(x["authorization"] == "Bearer geheim" for x in c)')"

# bg NAME [VAR=value ...]: like dl, in the background with MAP=llm and a slow LLM started by digilector;
# returns once the LLM answers, digilector's PID in DPID
bg() {
  local name=$1
  shift
  rm -rf demo_digilector/map_cache
  env TTS=speech MAP=llm STOP_AFTER=tts TTS_VOICE=test TTS_URL="http://127.0.0.1:$SP/v1/audio/speech" \
    LLM_URL="http://127.0.0.1:$LP/v1" FAKE_LLM_DELAY=30 \
    LLM_SERVER="exec python3 '$ROOT/tests/fake_llm_server.py' --port $LP --log '$LOG'" "$@" \
    python3 "$ROOT/digilector.py" demo.pptx -o demo.mp4 --notes notes.txt > "$name.log" 2>&1 &
  DPID=$!
  for _ in $(seq 100); do port_open "$LP" && break; sleep 0.1; done
  sleep 1
}
# gone PORT: wait up to 15 s until nothing listens on PORT any more
gone() { for _ in $(seq 150); do port_open "$1" || return 0; sleep 0.1; done; }

echo "== 13 digilector killed with kill -9 while its LLM runs"
bg run12
kill -9 "$DPID"
wait "$DPID" 2>/dev/null
gone "$LP"
closed "13 the guard stopped the LLM" "$LP"

echo "== 14 SSH session ended (SIGHUP) while its LLM runs"
bg run13
kill -HUP "$DPID"
wait "$DPID"
expect "14 digilector ends with code 130" 130 "$?"
has "14 it stopped the LLM itself" "LLM server stopped" run13.log
has "14 and says why it ended" "[digilector] interrupted" run13.log
closed "14 LLM port free" "$LP"

echo "== 15 under nohup SIGHUP changes nothing, SIGTERM ends the run cleanly"
bg run14 nohup
kill -HUP "$DPID"
sleep 1
if kill -0 "$DPID" 2>/dev/null; then ok "15 still running after SIGHUP"; else fail "15 still running after SIGHUP"; fi
kill -TERM "$DPID"
wait "$DPID"
expect "15 SIGTERM: code 130" 130 "$?"
has "15 LLM stopped" "LLM server stopped" run14.log
closed "15 LLM port free" "$LP"

if [ "$FAILED" -gt 0 ]; then
  echo "$FAILED checks failed, logs in $OUT"
  exit 1
fi
echo "speech test passed: $OUT"
