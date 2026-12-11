#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Test of the web interface without GPU or network: digilector_web.py against a fake audilekt
# (tests/fake_speech_server.py with the voices test and anna), a fake ComfyUI (tests/fake_comfy_server.py)
# and without LLM (keyword matching). Connections the browser drops, uploads, checks of the settings,
# a job with speaker text (one sentence contains WARNME, which the fake flags), downloads, the flagged
# sentence again, avatar video and photo (LongCat and MiniMax H3), shared cache, queue, cancel, delete,
# a restart of the service and the end of the SSH session. A sentence with SLOWME keeps the fake busy
# for 60 s.
#   tests/web_test.sh [output_dir]
# Ports: SPEECH_PORT (18190), WEB_PORT (18191), COMFY_PORT (18192), FREE_PORT (18199, must stay unused:
# the LLM URL).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$(mktemp -d)}"
mkdir -p "$OUT" && cd "$OUT" || exit 1
OUT="$(pwd)"
SP=${SPEECH_PORT:-18190} WP=${WEB_PORT:-18191} CP=${COMFY_PORT:-18192} NP=${FREE_PORT:-18199}

# settings from the calling shell would change the runs
for v in $(compgen -e); do
  case "$v" in TTS*|LLM_*|WEB_*|COMFY_*|AVATAR*|FAKE_*|MAP|STOP_AFTER|WORK|ALLOW_REMOTE|SERVER_TIMEOUT|DEBUG) unset "$v" ;; esac
done
export no_proxy="127.0.0.1,localhost${no_proxy:+,$no_proxy}" NO_PROXY="127.0.0.1,localhost${NO_PROXY:+,$NO_PROXY}"
export PYTHONIOENCODING=utf-8

port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
for p in "$SP" "$WP" "$CP" "$NP"; do
  if port_open "$p"; then
    echo "port $p is in use - choose others via SPEECH_PORT, WEB_PORT, COMFY_PORT and FREE_PORT"
    exit 1
  fi
done

LOG="$OUT/calls.jsonl"
: > "$LOG"
rm -rf data fake_comfy
FAKE_PID= COMFY_PID= WEB_PID=
cleanup() {
  for p in $WEB_PID $FAKE_PID $COMFY_PID; do
    kill "$p" 2>/dev/null
    wait "$p" 2>/dev/null
  done
}
trap cleanup EXIT
FAKE_VOICES=test,anna python3 "$ROOT/tests/fake_speech_server.py" --port "$SP" --log "$LOG" > fake_speech.out 2>&1 &
FAKE_PID=$!
for _ in $(seq 50); do port_open "$SP" && break; sleep 0.1; done
port_open "$SP" || { echo "fake audilekt did not start:"; cat fake_speech.out; exit 1; }
FAKE_COMFY_DELAY=0.4 python3 "$ROOT/tests/fake_comfy_server.py" --port "$CP" --log "$LOG" > fake_comfy.out 2>&1 &
COMFY_PID=$!
for _ in $(seq 50); do port_open "$CP" && break; sleep 0.1; done
port_open "$CP" || { echo "fake ComfyUI did not start:"; cat fake_comfy.out; exit 1; }

start_web() {
  WEB_HOST=127.0.0.1 WEB_PORT=$WP WEB_DATA="$OUT/data" WEB_TITLE="digilector test" WEB_MAX_UPLOAD_MB=1 \
    TTS=speech TTS_URL="http://127.0.0.1:$SP/v1/audio/speech" LLM_URL="http://127.0.0.1:$NP/v1" \
    COMFY_URL="http://127.0.0.1:$CP" AVATAR_CHUNK=6 python3 "$ROOT/digilector_web.py" >> web.out 2>&1 &
  WEB_PID=$!
  for _ in $(seq 100); do port_open "$WP" && return 0; sleep 0.1; done
  echo "digilector web did not start:"
  cat web.out
  exit 1
}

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
# slow_notes TAG: notes_TAG.txt, whose sentence with "SLOWME TAG" keeps the fake busy for 60 s
slow_notes() { sed "s/The energy density/SLOWME $1 The energy density/" notes.txt > "notes_$1.txt"; }
ffmpeg -v error -y -f lavfi -i testsrc=size=320x320:rate=25:duration=3 -pix_fmt yuv420p Kopf.mp4 || exit 1
ffmpeg -v error -y -f lavfi -i testsrc2=size=400x500 -frames:v 1 Kopf.png || exit 1

FAILED=0
ok()     { echo "ok    $1"; }
fail()   { echo "FAIL  $1"; FAILED=$((FAILED + 1)); }
expect() { if [ "$2" = "$3" ]; then ok "$1"; else fail "$1: expected '$2', got '$3'"; fi; }
has()    { if grep -qF -- "$2" "$3"; then ok "$1"; else fail "$1: '$2' not in $OUT/$3"; fi; }
check()  { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

BASE="http://127.0.0.1:$WP"
# req METHOD PATH [curl options]: status in CODE, body in the file body, headers in the file headers
req() {
  local m=$1 p=$2
  shift 2
  CODE=$(curl -s -X "$m" -o body -D headers -w '%{http_code}' "$@" "$BASE$p")
}
post() { req POST "$1" -H 'Content-Type: application/json' --data-binary "$2"; }
header() { grep -i "^$1:" headers | head -n 1 | cut -d' ' -f2- | tr -d '\r'; }
# val EXPR: Python expression over the JSON body of the last answer (d)
val() {
  python3 -c '
import json, sys
try:
    d = json.load(open("body", encoding="utf-8"))
    print(eval(sys.argv[1]))
except Exception as ex:
    print(f"error: {ex!r}")' "$1"
}
# up FILE [NAME]: upload a file -> its id in UP (empty if refused)
up() {
  local name
  name=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "${2:-$(basename "$1")}")
  req PUT "/api/uploads?name=$name" -H 'Content-Type: application/octet-stream' --data-binary "@$1"
  UP=$(val "d.get('id', '')")
}
# new JSON: create a job -> its id in JOB
new() {
  post /api/jobs "$1"
  JOB=$(val "d.get('id', '')")
}
# state EXPR: Python expression over /api/state (s) and its jobs by id (J)
state() {
  curl -s "$BASE/api/state" | python3 -c '
import json, sys
try:
    s = json.load(sys.stdin)
    J = {j["id"]: j for j in s["jobs"]}
    print(eval(sys.argv[1]))
except Exception as ex:
    print(f"error: {ex!r}")' "$1"
}
# wait_job ID RUNS [SECONDS]: until run RUNS of the job has ended -> its status
wait_job() {
  local st
  for _ in $(seq $((${3:-300} * 4))); do
    st=$(state "J['$1']['status'] if J['$1']['runs'] >= $2 and J['$1']['status'] not in ('queued', 'running', 'cancelling') else ''")
    if [ -n "$st" ]; then echo "$st"; return; fi
    sleep 0.25
  done
  echo timeout
}
# wait_req TEXT N: until the fake has N requests containing TEXT
wait_req() {
  for _ in $(seq 480); do
    [ "$(grep -c -- "$1" "$LOG")" -ge "$2" ] && return 0
    sleep 0.25
  done
  return 1
}
# gone PATH [SECONDS]: until the file or folder is gone
gone() {
  for _ in $(seq $((${2:-10} * 4))); do
    [ -e "$1" ] || return 0
    sleep 0.25
  done
  return 1
}
# q EXPR: Python expression over the requests to the fakes since MARK - c: all, sp: POST
# /v1/audio/speech, stops: POST /api/backend/stop, prompts: POST /prompt to the fake ComfyUI
mark() { MARK=$(wc -l < "$LOG"); }
q() {
  python3 - "$LOG" "$MARK" "$1" <<'EOF'
import json, sys
log, mark, expr = sys.argv[1:]
c = [json.loads(line) for line in open(log, encoding='utf-8').read().splitlines()[int(mark):]]
sp = [x for x in c if x['path'] == '/v1/audio/speech']
stops = [x for x in c if x['path'] == '/api/backend/stop']
prompts = [x for x in c if x['path'] == '/prompt']
print(eval(f'({expr})'))
EOF
}

echo "== 1 service"
start_web
req GET /
expect "1 page" 200 "$CODE"
has "1 page with the form" 'Video erstellen' body
req GET /health
expect "1 health" healthy "$(val "d['status']")"
req GET /api/config
expect "1 config: title, upload limit, TTS" "('digilector test', 1.0, 'speech')" \
  "$(val "d['title'], d['max_upload_mb'], d['tts']")"
expect "1 voices, state of audilekt, LLM and ComfyUI" "(['test', 'anna'], 'off', 'down', 'up')" \
  "$(state "s['voices'], s['tts']['state'], s['llm'], s['comfy']")"
# connections a browser drops with a reset: idle after a response, before a request, during an upload
python3 - "$WP" <<'EOF'
import socket, struct, sys
port = int(sys.argv[1])


def reset(s):
    s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
    s.close()


s = socket.create_connection(('127.0.0.1', port))
s.sendall(b'GET /health HTTP/1.1\r\nHost: test\r\n\r\n')
s.recv(4096)
reset(s)
reset(socket.create_connection(('127.0.0.1', port)))
s = socket.create_connection(('127.0.0.1', port))
s.sendall(b'PUT /api/uploads?name=deck.pptx HTTP/1.1\r\nHost: test\r\nContent-Length: 500000\r\n\r\n' + b'x' * 1000)
reset(s)
EOF
sleep 0.5
req GET /health
expect "1 connections dropped by the browser: still serving" healthy "$(val "d['status']")"
check "1 no traceback for them" "! grep -q Traceback web.out"

echo "== 2 uploads and settings"
echo "no deck" > notes.doc
up notes.doc
expect "2 unknown file type" 415 "$CODE"
echo "no zip" > kaputt.pptx
up kaputt.pptx
expect "2 .pptx that is none" "415 True" "$CODE $(val "'keine PowerPoint-Datei' in d['error']")"
echo "no pdf" > kaputt.pdf
up kaputt.pdf
expect "2 .pdf that is none" 415 "$CODE"
: > leer.txt
up leer.txt
expect "2 empty speaker text" 415 "$CODE"
req PUT "/api/uploads?name=gross.mp4" -H 'Content-Length: 2097152' --data-binary ''
expect "2 larger than WEB_MAX_UPLOAD_MB, refused before the body" 413 "$CODE"
up demo.pptx "Vortrag ä.pptx"
DECK=$UP
expect "2 deck" "201 deck Vortrag ä.pptx" "$CODE $(val "d['kind'], d['name']" | tr -d "(),'")"
up notes.txt
NOTES=$UP
expect "2 speaker text" "201 notes" "$CODE $(val "d['kind']")"
req POST /api/jobs -H 'Content-Type: text/plain' --data-binary "{\"files\": {\"deck\": \"$DECK\"}}"
expect "2 POST without JSON (form of another web site)" 400 "$CODE"
for bad in '"voice": "nobody"' '"STYLE": "glow"' '"SIZE": "800x600"' '"PAUSE_SENT": 9' '"HL_COLOR": "red"' \
           '"AVATAR_MODEL": "nobody"'; do
  post /api/jobs "{\"files\": {\"deck\": \"$DECK\"}, \"params\": {$bad}}"
  expect "2 refused: $bad" 400 "$CODE"
done
post /api/jobs '{"files": {"deck": "0123456789abcdef01234567"}, "params": {}}'
expect "2 unknown upload" 400 "$CODE"
post /api/jobs '{"files": {}, "params": {}}'
expect "2 no deck" 400 "$CODE"
expect "2 refused requests created no job" "[]" "$(state "s['jobs']")"

echo "== 3 job: speaker text, voice test, laser dot, 1280x720, 25 fps"
mark
new "{\"files\": {\"deck\": \"$DECK\", \"notes\": \"$NOTES\"},
      \"params\": {\"voice\": \"test\", \"STYLE\": \"dot\", \"SIZE\": \"1280x720\", \"FPS\": \"25\", \"AI_LABEL\": \"KI-Stimme\"}}"
J=$JOB
expect "3 job created" 201 "$CODE"
expect "3 done" done "$(wait_job "$J" 1)"
expect "3 slides and sentences" "(5, 9)" "$(state "J['$J']['summary']['slides'], J['$J']['summary']['sentences']")"
expect "3 downloads" "['mp4', 'srt', 'wav', 'tsv', 'log']" "$(state "J['$J']['files']")"
expect "3 one request per distinct sentence, voice test" "(7, {'test'})" \
  "$(q "len(sp), {x['payload'].get('voice') for x in sp}")"
expect "3 model released after the TTS stage (no other job waits)" 1 "$(q 'len(stops)')"
expect "3 warning of audilekt" "[(2, 3, 'zu lang')]" \
  "$(state "[(w['slide'], w['sentence'], w['warning']) for w in J['$J']['warnings']]")"
req GET "/files/$J/srt"
cp body video.srt
expect "3 warning at the time of the sentence in the video" True "$(python3 - "$(state "J['$J']['warnings'][0]['time']")" <<'EOF'
import re, sys
m = re.search(r'(\d+):(\d+):(\d+),(\d+) --> .*\nThis sentence contains', open('video.srt', encoding='utf-8').read())
print(bool(m) and abs(int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) + int(m[4]) / 1000 - float(sys.argv[1])) < 0.01)
EOF
)"
req GET "/files/$J/mp4?dl=1"
cp body video.mp4
expect "3 MP4" "200 video/mp4" "$CODE $(header Content-Type)"
has "3 download name" "filename*=UTF-8''Vortrag%20%C3%A4.mp4" headers
expect "3 video 1280x720 at 25 fps" "1280,720,25/1" \
  "$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate -of csv=p=0 video.mp4)"
SIZE=$(wc -c < video.mp4)
req GET "/files/$J/mp4" -H 'Range: bytes=100-199'
expect "3 range" "206 100 bytes 100-199/$SIZE" "$CODE $(wc -c < body) $(header Content-Range)"
req GET "/files/$J/mp4" -H 'Range: bytes=-10'
expect "3 last bytes" "206 10" "$CODE $(wc -c < body)"
req GET "/files/$J/mp4" -H "Range: bytes=$SIZE-"
expect "3 range past the end" 416 "$CODE"
expect "3 HEAD" "200 $SIZE" "$(curl -s -I "$BASE/files/$J/mp4" | tr -d '\r' |
  awk 'NR == 1 {c = $2} tolower($1) == "content-length:" {n = $2} END {print c, n}')"
req GET "/files/$J/wav?dl=1"
has "3 narration as Vortrag ä (Tonspur).wav" "filename*=UTF-8''Vortrag%20%C3%A4%20%28Tonspur%29.wav" headers
req GET "/files/$J/poster"
expect "3 poster: the first slide" "200 image/png" "$CODE $(header Content-Type)"
req GET "/files/$J/log"
has "3 log" "=== run 1" body

echo "== 4 the flagged sentence again"
mark
post "/api/jobs/$J/rerun" '{"retry_warned": true}'
expect "4 job queued again" "200 1" "$CODE $(val "d['runs']")"
post "/api/jobs/$J/rerun" '{}'
expect "4 no second run while it runs" 409 "$CODE"
expect "4 done" done "$(wait_job "$J" 2)"
expect "4 only the WARNME sentence" "(1, True)" "$(q "len(sp), 'WARNME' in sp[0]['payload']['input']")"

echo "== 5 avatar"
up Kopf.mp4
AV=$UP
mark
post "/api/jobs/$J/rerun" "{\"avatar\": \"$AV\"}"
expect "5 done" done "$(wait_job "$J" 3)"
expect "5 avatar of the job" "Kopf.mp4" "$(state "J['$J']['avatar']")"
expect "5 no new speech" 0 "$(q 'len(sp)')"
check "5 video in the job folder" "[ -f 'data/jobs/$J/avatar.mp4' ]"
req GET "/files/$J/mp4"
cp body avatar.mp4
expect "5 avatar in the bottom right corner of the video" True "$(python3 - <<'EOF'
import subprocess


def crop(f):     # 100 x 100 inside the avatar (320 px high, 30 px from the corner), at 1 s
    return subprocess.run(['ffmpeg', '-v', 'error', '-ss', '1', '-i', f, '-frames:v', '1', '-vf',
                           'crop=100:100:1100:500', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                          capture_output=True).stdout


a, b = crop('video.mp4'), crop('avatar.mp4')
print(len(a) == len(b) == 10000 and sum(abs(x - y) for x, y in zip(a, b)) / 10000 > 20)
EOF
)"
post "/api/jobs/$J/rerun" '{"avatar": null}'
expect "5 avatar removed" "done ''" "$(wait_job "$J" 4) $(state "repr(J['$J']['avatar'])")"
check "5 its video deleted" "[ ! -e 'data/jobs/$J/avatar.mp4' ]"

echo "== 5b photo as avatar, animated by the fake ComfyUI"
echo "no png" > kaputt.png
up kaputt.png
expect "5b .png that is none" "415 True" "$CODE $(val "'kein Bild' in d['error']")"
up Kopf.png
AV=$UP
expect "5b photo" "201 avatar" "$CODE $(val "d['kind']")"
mark
post "/api/jobs/$J/rerun" "{\"avatar\": \"$AV\"}"
for _ in $(seq 240); do [ "$(state "J['$J'].get('step')")" = avatar ] && break; sleep 0.25; done
expect "5b own stage while ComfyUI works: step 5 of 7" "(5, 7, 'avatar', True)" \
  "$(state "J['$J']['stage'], J['$J']['stages'], J['$J']['step'], J['$J']['total'] > 0")"
expect "5b done" done "$(wait_job "$J" 5)"
expect "5b avatar of the job" "Kopf.png" "$(state "J['$J']['avatar']")"
expect "5b no new speech, one prompt per piece" True \
  "$(q "len(sp) == 0 and len(prompts) == len(open('data/jobs/$J/work/avatar.tsv').read().splitlines()) - 1 > 1")"
check "5b photo in the job folder" "[ -f 'data/jobs/$J/avatar.png' ]"
req GET "/files/$J/mp4"
cp body avatar.mp4
expect "5b avatar in the bottom right corner of the video" True "$(python3 - <<'EOF'
import subprocess


def crop(f):     # 100 x 100 inside the avatar (320 px high, 30 px from the corner), at 1 s
    return subprocess.run(['ffmpeg', '-v', 'error', '-ss', '1', '-i', f, '-frames:v', '1', '-vf',
                           'crop=100:100:1100:500', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                          capture_output=True).stdout


a, b = crop('video.mp4'), crop('avatar.mp4')
print(len(a) == len(b) == 10000 and sum(abs(x - y) for x, y in zip(a, b)) / 10000 > 20)
EOF
)"
mark
post "/api/jobs/$J/rerun" '{"params": {"voice": "test", "STYLE": "box", "SIZE": "1280x720", "FPS": "25"}}'
expect "5b other settings: avatar from the cache" "done 0" "$(wait_job "$J" 6) $(q 'len(prompts)')"

echo "== 5c avatar model: LongCat or MiniMax H3, with its license warning"
req GET /api/config
expect "5c models: LongCat first and the default, H3 with license warning and link" \
  "(['longcat', 'h3'], 'longcat', False, True, True)" \
  "$(val "([m['id'] for m in d['models']], d['defaults']['AVATAR_MODEL'], 'warning' in d['models'][0],
           'Community License' in d['models'][1]['warning'], d['models'][1]['license'].startswith('https://'))")"
post "/api/jobs/$J/rerun" '{"model": "nobody"}'
expect "5c unknown model refused" 400 "$CODE"
mark
post "/api/jobs/$J/rerun" '{"model": "h3"}'
expect "5c the same photo with H3" done "$(wait_job "$J" 7)"
expect "5c model of the job" h3 "$(state "J['$J']['params']['AVATAR_MODEL']")"
expect "5c no new speech, the workflow of H3, clips at 24 fps" "(0, True, {24.0})" \
  "$(q "len(sp), len(prompts) > 0 and all('MiniMaxH3ImageToVideo' in x['payload']['classes'] for x in prompts),
        {x['payload']['fps'] for x in c if x['method'] == 'EXEC'}")"
req GET "/files/$J/log"
has "5c license note in the log" "MiniMax H3 Community License" body
mark
post "/api/jobs/$J/rerun" '{"model": "longcat"}'
expect "5c back to LongCat: from the cache" "done longcat 0" \
  "$(wait_job "$J" 8) $(state "J['$J']['params']['AVATAR_MODEL']") $(q 'len(prompts)')"
up demo.pptx
D=$UP
up notes.txt
N=$UP
up Kopf.png
mark
new "{\"files\": {\"deck\": \"$D\", \"notes\": \"$N\", \"avatar\": \"$UP\"},
      \"params\": {\"voice\": \"test\", \"STYLE\": \"box\", \"SIZE\": \"1280x720\", \"FPS\": \"25\", \"AVATAR_MODEL\": \"h3\"}}"
JH=$JOB
expect "5c new job with H3" done "$(wait_job "$JH" 1)"
req GET "/files/$JH/log"
has "5c its digilector used the H3 workflow" "avatar_h3.json (MiniMax H3)" body
expect "5c everything from the cache" "0 0" "$(q 'len(sp)') $(q 'len(prompts)')"

echo "== 6 new job, same deck and voice: sentences from the shared cache"
up demo.pptx
D=$UP
up notes.txt
mark
new "{\"files\": {\"deck\": \"$D\", \"notes\": \"$UP\"}, \"params\": {\"voice\": \"test\", \"SIZE\": \"1280x720\"}}"
J2=$JOB
expect "6 done" done "$(wait_job "$J2" 1)"
expect "6 no speech request" 0 "$(q 'len(sp)')"
expect "6 caches shared" \
  "$(readlink -f data/cache/tts) $(readlink -f data/cache/map) $(readlink -f data/cache/avatar)" \
  "$(readlink -f "data/jobs/$J2/work/tts") $(readlink -f "data/jobs/$J2/work/map_cache") $(readlink -f "data/jobs/$J2/work/avatar")"

echo "== 7 queue, cancel"
slow_notes S1
up demo.pptx
D=$UP
up notes_S1.txt
new "{\"files\": {\"deck\": \"$D\", \"notes\": \"$UP\"}, \"params\": {\"voice\": \"test\"}}"
JS=$JOB
check "7 job hangs in the TTS stage" "wait_req 'SLOWME S1' 1"
expect "7 progress: TTS stage" "('running', 4)" "$(state "J['$JS']['status'], J['$JS']['stage']")"
# three jobs wait: A and B need the voice anna, C is cancelled while it waits
up demo.pptx
D=$UP
up notes.txt
new "{\"files\": {\"deck\": \"$D\", \"notes\": \"$UP\"}, \"params\": {\"voice\": \"anna\"}}"
JA=$JOB
up demo.pptx
new "{\"files\": {\"deck\": \"$UP\"}, \"params\": {\"voice\": \"anna\"}}"
JB=$JOB
up demo.pptx
new "{\"files\": {\"deck\": \"$UP\"}, \"params\": {}}"
JC=$JOB
expect "7 positions in the queue" "(1, 2, 3)" "$(state "J['$JA']['position'], J['$JB']['position'], J['$JC']['position']")"
post "/api/jobs/$JC/cancel" '{}'
expect "7 waiting job cancelled at once" cancelled "$(val "d['status']")"
check "7 it never ran" "[ ! -e 'data/jobs/$JC/log.txt' ]"
mark
T0=$(date +%s%N)
post "/api/jobs/$JS/cancel" '{}'
expect "7 running job cancelled" cancelled "$(wait_job "$JS" 1 30)"
MS=$(( ($(date +%s%N) - T0) / 1000000 ))
check "7 within 5 s ($MS ms)" "[ $MS -lt 5000 ]"
has "7 digilector ended cleanly" "[digilector] interrupted" "data/jobs/$JS/log.txt"
check "7 no process of the job left" "! pgrep -f 'jobs/$JS/' > /dev/null"
expect "7 the next job runs" done "$(wait_job "$JA" 1)"
expect "7 and the one after it" done "$(wait_job "$JB" 1)"
expect "7 model kept while B waited, released after B" "(1, True)" \
  "$(q "len(stops), c.index(stops[0]) > max(k for k, x in enumerate(c) if x['path'] == '/v1/audio/speech')")"

echo "== 8 delete"
req DELETE "/api/jobs/$JS"
expect "8 deleted" 204 "$CODE"
check "8 folder removed" "[ ! -e 'data/jobs/$JS' ]"
req GET "/files/$JS/log"
expect "8 downloads gone" 404 "$CODE"
req DELETE "/api/jobs/$JS"
expect "8 unknown job" 404 "$CODE"
slow_notes S2
up demo.pptx
D=$UP
up notes_S2.txt
new "{\"files\": {\"deck\": \"$D\", \"notes\": \"$UP\"}, \"params\": {\"voice\": \"test\"}}"
JD=$JOB
wait_req 'SLOWME S2' 1
req DELETE "/api/jobs/$JD"
expect "8 running job deleted" "204 False" "$CODE $(state "'$JD' in J")"
check "8 its folder removed once digilector has ended" "gone 'data/jobs/$JD'"

echo "== 9 restart"
slow_notes S3
up demo.pptx
D=$UP
up notes_S3.txt
new "{\"files\": {\"deck\": \"$D\", \"notes\": \"$UP\"}, \"params\": {\"voice\": \"test\"}}"
JR=$JOB
wait_req 'SLOWME S3' 1
up demo.pptx
STALE=$UP
kill -TERM "$WEB_PID"
for _ in $(seq 160); do kill -0 "$WEB_PID" 2>/dev/null || break; sleep 0.25; done
check "9 service stopped by SIGTERM" "! kill -0 $WEB_PID 2>/dev/null"
wait "$WEB_PID" 2>/dev/null
has "9 message" "digilector test wird beendet." web.out
check "9 digilector of the running job ended" "! pgrep -f 'jobs/$JR/' > /dev/null"
expect "9 job still marked as running" running \
  "$(python3 -c "import json; print(json.load(open('data/jobs/$JR/job.json'))['status'])")"
start_web
expect "9 finished jobs kept" "('done', 'done', 'cancelled')" \
  "$(state "J['$J']['status'], J['$J2']['status'], J['$JC']['status']")"
check "9 interrupted job runs again" "wait_req 'SLOWME S3' 2"
expect "9 as its second run" "('running', 2)" "$(state "J['$JR']['status'], J['$JR']['runs']")"
post "/api/jobs/$JR/cancel" '{}'
expect "9 and can be cancelled" cancelled "$(wait_job "$JR" 2 30)"
post /api/jobs "{\"files\": {\"deck\": \"$STALE\"}, \"params\": {}}"
expect "9 uploads of the previous run are gone" 400 "$CODE"
req GET "/files/$J/mp4"
expect "9 downloads still there" 200 "$CODE"

echo "== 10 end of the SSH session (SIGHUP)"
kill -HUP "$WEB_PID"
for _ in $(seq 160); do kill -0 "$WEB_PID" 2>/dev/null || break; sleep 0.25; done
check "10 service stopped by SIGHUP" "! kill -0 $WEB_PID 2>/dev/null"
wait "$WEB_PID" 2>/dev/null
expect "10 with its message" 2 "$(grep -cF 'digilector test wird beendet.' web.out)"

if [ "$FAILED" -gt 0 ]; then
  echo "$FAILED checks failed, logs in $OUT"
  exit 1
fi
echo "web test passed: $OUT"
