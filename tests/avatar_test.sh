#!/usr/bin/env bash
# Test of the photo avatar without GPU or network: digilector against a fake audilekt
# (tests/fake_speech_server.py) and a fake ComfyUI (tests/fake_comfy_server.py), which fills the lower
# half of the photo with another color for every prompt. Pieces, uploads, the order of the VRAM
# releases, the position of every piece in the video, the cache, a clip shorter than its speech, the
# checks of the workflow, ComfyUI errors, a cancel, the MiniMax H3 workflow and AVATAR_OFFSET.
#   tests/avatar_test.sh [output_dir]
# Ports: SPEECH_PORT (18290), COMFY_PORT (18288), COMFY_PORT2 (18289, started by digilector itself),
# FREE_PORT (18299, must stay unused).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$(mktemp -d)}"
mkdir -p "$OUT" && cd "$OUT" || exit 1
OUT="$(pwd)"
SP=${SPEECH_PORT:-18290} CP=${COMFY_PORT:-18288} CP2=${COMFY_PORT2:-18289} NP=${FREE_PORT:-18299}

# settings from the calling shell would change the runs
for v in $(compgen -e); do
  case "$v" in TTS*|LLM_*|COMFY_*|AVATAR*|FAKE_*|MAP|STOP_AFTER|WORK|ALLOW_REMOTE|SERVER_TIMEOUT|DEBUG|W|H|FPS) unset "$v" ;; esac
done
export no_proxy="127.0.0.1,localhost${no_proxy:+,$no_proxy}" NO_PROXY="127.0.0.1,localhost${NO_PROXY:+,$NO_PROXY}"
export PYTHONIOENCODING=utf-8

port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
for p in "$SP" "$CP" "$CP2" "$NP"; do
  if port_open "$p"; then
    echo "port $p is in use - choose others via SPEECH_PORT, COMFY_PORT, COMFY_PORT2 and FREE_PORT"
    exit 1
  fi
done

LOG="$OUT/calls.jsonl"
: > "$LOG"
rm -rf demo_digilector fake_comfy fake_comfy2
PIDS=
cleanup() {
  for p in $PIDS; do
    kill "$p" 2>/dev/null
    wait "$p" 2>/dev/null
  done
}
trap cleanup EXIT
python3 "$ROOT/tests/fake_speech_server.py" --port "$SP" --log "$LOG" > fake_speech.out 2>&1 &
PIDS="$PIDS $!"
python3 "$ROOT/tests/fake_comfy_server.py" --port "$CP" --log "$LOG" --dir fake_comfy > fake_comfy.out 2>&1 &
PIDS="$PIDS $!"
for p in "$SP" "$CP"; do
  for _ in $(seq 50); do port_open "$p" && break; sleep 0.1; done
  port_open "$p" || { echo "fake service on port $p did not start:"; cat fake_*.out; exit 1; }
done

python3 "$ROOT/examples/demo_deck.py" > /dev/null || exit 1
cat > notes.txt <<'EOF'
--- 1
Welcome to this short test of the photo avatar of digilector.
That covers the basics for today.
--- 2
A cell consists of four main components, which we look at one after another.
The anode is usually made of graphite, which stores the lithium during charging.
The cathode is a metal oxide, and the separator keeps both electrodes apart.
--- 3
The energy density is around two hundred and fifty watt-hours per kilogram today.
That covers the basics for today.
--- 4
[[Charging]] When charging, the lithium ions move from the cathode to the anode.
[[-]] That covers the basics for today.
EOF
for k in 1 2 3 4 5 6 7 8 9; do
  ffmpeg -v error -y -f lavfi -i "testsrc2=size=400x500" -vf "hue=h=$((k * 50))" -frames:v 1 "photo$k.png" || exit 1
done
ffmpeg -v error -y -f lavfi -i testsrc=size=320x320:rate=25:duration=3 -pix_fmt yuv420p Kopf.mp4 || exit 1
WF="$ROOT/comfyui/avatar_longcat.json"

FAILED=0
ok()     { echo "ok    $1"; }
fail()   { echo "FAIL  $1"; FAILED=$((FAILED + 1)); }
expect() { if [ "$2" = "$3" ]; then ok "$1"; else fail "$1: expected '$2', got '$3'"; fi; }
has()    { if grep -qF -- "$2" "$3"; then ok "$1"; else fail "$1: '$2' not in $OUT/$3"; fi; }
hasnt()  { if grep -qF -- "$2" "$3"; then fail "$1: '$2' in $OUT/$3"; else ok "$1"; fi; }
closed() { if port_open "$2"; then fail "$1: port $2 still open"; else ok "$1"; fi; }

# dl NAME [VAR=value ...]: digilector on the demo deck with the photo avatar, 1280x720 at 25 fps, fake
# audilekt and fake ComfyUI, keyword matching, pieces of at most 6 s. Output in NAME.log, exit code in
# RC, MARK = number of requests logged before the run (see q).
dl() {
  local name=$1
  shift
  MARK=$(wc -l < "$LOG")
  env TTS=speech TTS_VOICE=test MAP=lexical W=1280 H=720 FPS=25 AVATAR=photo1.png AVATAR_CHUNK=6 \
    TTS_URL="http://127.0.0.1:$SP/v1/audio/speech" COMFY_URL="http://127.0.0.1:$CP" "$@" \
    python3 "$ROOT/digilector.py" demo.pptx -o demo.mp4 --notes notes.txt > "$name.log" 2>&1
  RC=$?
}
# comfy_server [VAR=value ...]: COMFY_SERVER that starts a fake ComfyUI on COMFY_PORT2
comfy_server() {
  echo "COMFY_SERVER=$* exec python3 '$ROOT/tests/fake_comfy_server.py' --port $CP2 --log '$LOG' --dir '$OUT/fake_comfy2'"
}

# q EXPR: Python expression over the requests logged since MARK - c: all, sp: POST /v1/audio/speech,
# stops: POST /api/backend/stop, comfy: everything sent to a fake ComfyUI, prompts, uploads, frees,
# runs (prompts the fake ComfyUI ran), first(pred) / last(pred): index of the first / last request
# matching pred (len(c) / -1 if none) - and rows: the pieces in demo_digilector/avatar.tsv.
q() {
  python3 - "$LOG" "$MARK" "$1" <<'EOF'
import json, sys
log, mark, expr = sys.argv[1:]
c = [json.loads(line) for line in open(log, encoding='utf-8').read().splitlines()[int(mark):]]
sp = [x for x in c if x['path'] == '/v1/audio/speech']
stops = [x for x in c if x['path'] == '/api/backend/stop']
comfy = [x for x in c if x['server'] == 'comfy' and x['method'] != 'EXEC']
prompts = [x for x in comfy if x['path'] == '/prompt']
uploads = [x for x in comfy if x['path'] == '/upload/image']
frees = [x for x in comfy if x['path'] == '/free']
runs = [x['payload'] for x in c if x['method'] == 'EXEC']
try:
    rows = [r.split('\t') for r in open('demo_digilector/avatar.tsv', encoding='utf-8').read().splitlines()[1:]]
except OSError:
    rows = []


def first(pred):
    return next((k for k, x in enumerate(c) if pred(x)), len(c))


def last(pred):
    return max((k for k, x in enumerate(c) if pred(x)), default=-1)


print(eval(f'({expr})'))   # in brackets: the expression may span lines
EOF
}
dur() { ffprobe -v error -select_streams "$1:0" -show_entries stream=duration -of csv=p=0 demo.mp4; }
comment() { ffprobe -v error -show_entries format_tags=comment -of default=nw=1:nk=1 demo.mp4; }
same_length() {
  python3 -c '
import sys
v, a = map(float, sys.argv[1:])
print(abs(v - a) <= 0.05)' "$(dur v)" "$(dur a)" 2>&1
}
# colors: True if the avatar in demo.mp4 shows the color of its piece at the start, middle and end of
# every piece (the fake ComfyUI logs the color of each audio file; the avatar is 240x320, 30 px from
# the bottom right corner, its lower half is the color)
colors() {
  python3 - "$LOG" <<'EOF'
import json, subprocess, sys
col = {x['payload']['audio']: x['payload']['color'] for x in map(json.loads, open(sys.argv[1], encoding='utf-8'))
       if x['method'] == 'EXEC'}
rgb = {'FF0000': (255, 0, 0), '00FF00': (0, 255, 0), '0000FF': (0, 0, 255), 'FFFF00': (255, 255, 0),
       'FF00FF': (255, 0, 255), '00FFFF': (0, 255, 255)}
rows = [r.split('\t') for r in open('demo_digilector/avatar.tsv', encoding='utf-8').read().splitlines()[1:]]
bad = []
for piece, slide, t0, t1, key in rows:
    for t in (float(t0) + 0.1, (float(t0) + float(t1)) / 2, float(t1) - 0.1):
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', 'demo.mp4', '-frames:v', '1', '-vf',
                              'crop=100:60:1080:600', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                             capture_output=True).stdout
        mean = [sum(raw[i::3]) / max(1, len(raw) // 3) for i in range(3)]
        seen = min(rgb, key=lambda k: sum((a - b) ** 2 for a, b in zip(rgb[k], mean)))
        if seen != col.get(key + '.wav'):
            bad.append(f'piece {piece} at {t:.2f} s: {seen}, expected {col.get(key + ".wav")}')
print(not bad and len(rows) > 0 or bad)
EOF
}

echo "== 1 photo avatar, workflow comfyui/avatar_longcat.json"
dl run1 TTS_RELEASE=1
expect "1 digilector run" 0 "$RC"
has "1 seven stages, the avatar the fifth" "5/7 animating the avatar" run1.log
has "1 assembled last" "7/7 assembling video" run1.log
expect "1 slides longer than 6 s cut in pauses" True \
  "$(q 'len(rows) >= 6 and [r[1] for r in rows].count("2") >= 2
        and all(float(r[3]) - float(r[2]) <= 8 for r in rows if r[1] != "2")')"
expect "1 one prompt per piece, the workflow of comfyui/avatar_longcat.json" True \
  "$(q 'len(prompts) == len(runs) == len(rows) and all(x["payload"]["classes"] == sorted(
        n["class_type"] for n in json.load(open("'"$WF"'")).values()) for x in prompts)')"
expect "1 photo uploaded once, then one WAV per piece as long as the piece" True \
  "$(q 'uploads[0]["payload"]["name"].endswith(".png") and len(uploads) == len(rows) + 1
        and all(u["payload"]["subfolder"] == "digilector" and u["payload"]["overwrite"] == "true"
                and abs(u["payload"]["seconds"] - (float(r[3]) - float(r[2]))) < 0.001
                and u["payload"]["name"] == r[4] + ".wav" for u, r in zip(uploads[1:], rows))')"
expect "1 every prompt with the photo and the WAV of its piece" True \
  "$(q 'all(x["payload"]["image"] == "digilector/" + uploads[0]["payload"]["name"]
            and x["payload"]["audio"] == "digilector/" + r[4] + ".wav" for x, r in zip(prompts, rows))')"
expect "1 audilekt released once: after the last sentence, before the first prompt" True \
  "$(q 'len(stops) == 1 and last(lambda x: x["path"] == "/v1/audio/speech") < first(lambda x: x["path"] ==
        "/api/backend/stop") < first(lambda x: x["path"] == "/prompt") < len(c)')"
expect "1 ComfyUI frees its VRAM once, after the last piece" True \
  "$(q 'len(frees) == 1 and first(lambda x: x["path"] == "/free") > last(lambda x: x["method"] == "EXEC")')"
has "1 logged" "ComfyUI models unloaded" run1.log
expect "1 audio and video equally long" True "$(same_length)"
expect "1 every piece at its place in the video" True "$(colors)"
expect "1 the avatar named in the AI note of the MP4" "AI-generated narration, avatar and highlighting (digilector)" \
  "$(comment)"
hasnt "1 no warning" "WARNING" run1.log
cp demo_digilector/avatar.tsv avatar1.tsv

echo "== 2 everything from the cache, ComfyUI not needed"
dl run2 COMFY_URL="http://127.0.0.1:$NP"
expect "2 digilector run" 0 "$RC"
expect "2 no request at all" 0 "$(q 'len(c)')"
expect "2 same pieces" "" "$(diff avatar1.tsv demo_digilector/avatar.tsv)"
expect "2 every piece at its place" True "$(colors)"

echo "== 3 a changed slide costs only its own pieces"
sed -i 's/The energy density is around/The energy density reaches about/' notes.txt
dl run3
expect "3 digilector run" 0 "$RC"
expect "3 prompts only for the pieces of slide 3" True \
  "$(q 'len(prompts) == len([r for r in rows if r[1] == "3"]) > 0
        and {x["payload"]["audio"] for x in prompts} == {"digilector/" + r[4] + ".wav" for r in rows if r[1] == "3"}')"
expect "3 the photo again, ComfyUI does not keep it for us" True \
  "$(q 'uploads[0]["payload"]["name"].endswith(".png")')"
expect "3 every piece at its place" True "$(colors)"

echo "== 4 COMFY_SERVER, clips shorter than their speech"
dl run4 AVATAR=photo2.png "$(comfy_server FAKE_COMFY_TAIL=-1.5)" COMFY_URL="http://127.0.0.1:$CP2"
expect "4 digilector run" 0 "$RC"
has "4 ComfyUI started by digilector" "starting COMFY server" run4.log
has "4 warning" "avatar pieces shorter than the speech, the last frame is held (first: slide 1)" run4.log
expect "4 audio and video equally long" True "$(same_length)"
expect "4 every piece at its place, the last frame held" True "$(colors)"
closed "4 ComfyUI stopped after the run" "$CP2"

echo "== 5 the workflow is checked before the first stage"
python3 - "$WF" <<'EOF'
import json, sys
wf = json.load(open(sys.argv[1]))
json.dump({'last_node_id': 3, 'nodes': [], 'links': [], 'version': 0.4}, open('ui.json', 'w'))
no_audio = {k: v for k, v in wf.items() if v['class_type'] != 'LoadAudio'}
json.dump(no_audio, open('no_audio.json', 'w'))
two = json.loads(json.dumps(wf))
for n in two.values():
    n.pop('_meta', None)
two['99'] = {'class_type': 'LoadImage', 'inputs': {'image': 'other.png'}}
json.dump(two, open('two_images.json', 'w'))
EOF
dl run5 AVATAR=photo3.png AVATAR_WORKFLOW="$OUT/ui.json"
M5=$MARK
has "5 UI format" "is a workflow in UI format: save it in ComfyUI with Workflow > Export (API)" run5.log
expect "5 aborts" 1 "$((RC != 0))"
dl run6 AVATAR=photo3.png AVATAR_WORKFLOW="$OUT/no_audio.json"
has "5 no LoadAudio" 'no LoadAudio node - give the one for the speech the title "digilector audio"' run6.log
dl run7 AVATAR=photo3.png AVATAR_WORKFLOW="$OUT/two_images.json"
has "5 two LoadImage nodes" 'more than one LoadImage node - give the one for the photo the title "digilector image"' run7.log
dl run8 AVATAR=photo3.png AVATAR_WORKFLOW="$OUT/missing.json"
has "5 missing file" "ComfyUI workflow not found: $OUT/missing.json (AVATAR_WORKFLOW)" run8.log
cp photo3.png photo3.gif
dl run9 AVATAR=photo3.gif
has "5 not a photo" "AVATAR must be a photo (.png .jpg .jpeg .webp) or a video" run9.log
dl run10 AVATAR=nothing.png
has "5 photo missing" "avatar not found: nothing.png (AVATAR)" run10.log
MARK=$M5
expect "5 none of them sent a request" 0 "$(q 'len(c)')"

echo "== 6 no ComfyUI and COMFY_SERVER empty"
dl run11 AVATAR=photo3.png COMFY_URL="http://127.0.0.1:$NP"
expect "6 aborts" 1 "$((RC != 0))"
has "6 clear message" "no ComfyUI answers at http://127.0.0.1:$NP: start ComfyUI or set COMFY_SERVER" run11.log

echo "== 7 node pack missing in ComfyUI"
dl run12 AVATAR=photo3.png "$(comfy_server FAKE_COMFY_MISSING=LongCatAvatarVideo)" COMFY_URL="http://127.0.0.1:$CP2"
expect "7 aborts" 1 "$((RC != 0))"
has "7 message of ComfyUI" "Cannot execute because node LongCatAvatarVideo does not exist." run12.log
has "7 hint" '"LongCat Avatar Native"' run12.log
closed "7 ComfyUI stopped after the abort" "$CP2"
dl run12b AVATAR=photo3.png "$(comfy_server FAKE_COMFY_MISSING=LongCatAvatarVideo FAKE_COMFY_NEW_ERRORS=1)" \
  COMFY_URL="http://127.0.0.1:$CP2"
has "7 the hint also with the message of newer ComfyUI versions" '"LongCat Avatar Native"' run12b.log

echo "== 8 out of memory in ComfyUI"
dl run13 AVATAR=photo3.png "$(comfy_server FAKE_COMFY_FAIL=oom)" COMFY_URL="http://127.0.0.1:$CP2"
expect "8 aborts" 1 "$((RC != 0))"
has "8 message" "ComfyUI failed on slide 1 at 0:00: node 9 (LongCatAvatarVideo): torch.OutOfMemoryError: CUDA out of memory." run13.log
has "8 hint" "VRAM in use? Is another GPU service still running" run13.log
expect "8 ComfyUI frees its VRAM after the failure as well" 1 "$(q 'len(frees)')"
expect "8 nothing cached for photo 3" True \
  "$(q 'len(rows) > 0 and not any(__import__("os").path.exists(f"demo_digilector/avatar/{r[4]}.mp4") for r in rows)')"

echo "== 9 cancel while ComfyUI works"
MARK=$(wc -l < "$LOG")
env TTS=speech TTS_VOICE=test MAP=lexical W=1280 H=720 FPS=25 AVATAR=photo4.png AVATAR_CHUNK=6 \
  TTS_URL="http://127.0.0.1:$SP/v1/audio/speech" COMFY_URL="http://127.0.0.1:$CP2" \
  "$(comfy_server FAKE_COMFY_DELAY=60)" \
  python3 "$ROOT/digilector.py" demo.pptx -o demo.mp4 --notes notes.txt > run14.log 2>&1 &
DL=$!
for _ in $(seq 120); do [ "$(q 'len(prompts)')" -ge 1 ] && break; sleep 0.25; done
T0=$(date +%s%N)
kill -TERM "$DL"
wait "$DL"
RC=$?
MS=$(( ($(date +%s%N) - T0) / 1000000 ))
expect "9 interrupted" 130 "$RC"
expect "9 within 5 s ($MS ms)" True "$([ "$MS" -lt 5000 ] && echo True || echo False)"
expect "9 the running prompt interrupted, only it" True \
  "$(q 'len(prompts) == 1 and [x["payload"] for x in comfy if x["path"] == "/interrupt"] ==
        [{"prompt_id": prompts[0]["payload"]["prompt_id"]}]')"
has "9 logged" "ComfyUI job interrupted" run14.log
closed "9 ComfyUI stopped" "$CP2"

echo "== 10 one piece per slide (AVATAR_CHUNK=0), COMFY_RELEASE=0"
dl run15 AVATAR=photo5.png AVATAR_CHUNK=0 COMFY_RELEASE=0
expect "10 digilector run" 0 "$RC"
expect "10 one piece per slide" True "$(q 'len(rows) == len({r[1] for r in rows}) == len(prompts) > 0')"
expect "10 no /free" 0 "$(q 'len(frees)')"
expect "10 every piece at its place" True "$(colors)"

echo "== 11 TTS_RELEASE=0: audilekt is released before ComfyUI"
sed -i 's/That covers the basics for today./That covers the basics for this time./' notes.txt
dl run16 AVATAR=photo6.png TTS_RELEASE=0
expect "11 digilector run" 0 "$RC"
expect "11 one release, after the last sentence, before the first prompt" True \
  "$(q 'len(stops) == 1 and last(lambda x: x["path"] == "/v1/audio/speech") < first(lambda x: x["path"] ==
        "/api/backend/stop") < first(lambda x: x["path"] == "/prompt") < len(c)')"

echo "== 12 a ready video as avatar"
dl run17 AVATAR=Kopf.mp4
expect "12 digilector run" 0 "$RC"
has "12 six stages" "6/6 assembling video" run17.log
expect "12 ComfyUI not asked" 0 "$(q 'len(comfy)')"
expect "12 audio and video equally long" True "$(same_length)"
expect "12 AI note of the MP4 without the avatar" "AI-generated narration and highlighting (digilector)" "$(comment)"

echo "== 13 MiniMax H3 (AVATAR_WORKFLOW=h3): pieces of at most 15 s, license note"
WF3="$ROOT/comfyui/avatar_h3.json"
cp notes.txt notes_short.txt
cat > notes.txt <<'EOF'
--- 1
This first slide has a lot to say, so that its speech runs for more than half a minute in total.
The avatar of MiniMax H3 can only animate fifteen seconds at once, so digilector has to cut it.
It cuts in the pauses between the sentences, never in the middle of a word if it can avoid it.
Each piece should be of about the same length, and none may be longer than fifteen seconds.
That is why this slide needs at least three pieces for the avatar, which we check right here.
--- 2
This second slide consists of one single and very long sentence without any pause in it, which goes on and on about lithium, graphite, cathodes, separators and electrolytes, so that it lasts for well over fifteen seconds and has to be cut in the middle of the sentence itself.
--- 3
Short slide.
--- 4
[[Charging]] When charging, the lithium ions move from the cathode to the anode.
EOF
dl run18 AVATAR=photo7.png AVATAR_WORKFLOW=h3 AVATAR_CHUNK=
expect "13 digilector run" 0 "$RC"
has "13 the workflow named in the log" "avatar: avatar_h3.json (MiniMax H3)" run18.log
has "13 license note" "NOTE: MiniMax H3 is under the MiniMax H3 Community License, which excludes the EU" run18.log
expect "13 the workflow of comfyui/avatar_h3.json" True \
  "$(q 'len(prompts) == len(rows) > 0 and all(x["payload"]["classes"] == sorted(
        n["class_type"] for n in json.load(open("'"$WF3"'")).values()) for x in prompts)')"
expect "13 no piece longer than 15 s, the long slide cut into at least 3" True \
  "$(q 'all(float(r[3]) - float(r[2]) <= 15.0 for r in rows) and [r[1] for r in rows].count("1") >= 3')"
expect "13 the one long sentence cut as well" True "$(q '[r[1] for r in rows].count("2") >= 2')"
expect "13 ComfyUI made 24 fps clips" True "$(q 'len(runs) == len(rows) and all(x["fps"] == 24 for x in runs)')"
expect "13 the short slide animated with silence up to 5.16 s (the length H3 is trained on)" True \
  "$(q 'any(float(r[3]) - float(r[2]) < 4 for r in rows) and min(x["seconds"] for x in runs) >= 5.15')"
expect "13 audio and video equally long" True "$(same_length)"
expect "13 every piece at its place" True "$(colors)"
dl run19 AVATAR=photo7.png AVATAR_WORKFLOW=h3 AVATAR_CHUNK=30
expect "13 AVATAR_CHUNK above 15 s" True "$(grep -qF 'AVATAR_CHUNK=30: MiniMax H3 animates at most 15 s at once' run19.log \
  && q 'len(c) == 0 and all(float(r[3]) - float(r[2]) <= 15.0 for r in rows)')"
dl run20 AVATAR=photo8.png AVATAR_WORKFLOW=h3 "$(comfy_server FAKE_COMFY_MISSING=H3AudioDriveAuto FAKE_COMFY_NEW_ERRORS=1)" \
  COMFY_URL="http://127.0.0.1:$CP2"
expect "13 node pack missing: aborts" 1 "$((RC != 0))"
has "13 the missing pack named" "ComfyUI lacks the node pack comfyui-h3-audio-drive-auto (git clone into ComfyUI/custom_nodes" run20.log
dl run21 AVATAR=photo8.png AVATAR_WORKFLOW=nope
has "13 unknown name" "unknown avatar workflow 'nope' (AVATAR_WORKFLOW): h3, longcat (comfyui/avatar_<name>.json)" run21.log
cp notes_short.txt notes.txt

echo "== 14 AVATAR_OFFSET: the avatar later or earlier than the speech"
# luma S: brightness (0-255) of the first avatar clip at 0.4 s; the fake ComfyUI fades in from black in 1 s
luma() {
  python3 - <<'EOF'
import subprocess
clip = open('demo_digilector/avatar.txt').readline().split("'")[1]
raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', '0.4', '-i', clip, '-frames:v', '1', '-vf', 'scale=1:1',
                      '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout
print(raw[0] if raw else -1)
EOF
}
dl run22 AVATAR=photo9.png "$(comfy_server FAKE_COMFY_FADE=1)" COMFY_URL="http://127.0.0.1:$CP2"
expect "14 digilector run" 0 "$RC"
L0=$(luma)
dl run23 AVATAR=photo9.png AVATAR_OFFSET=0.5 COMFY_URL="http://127.0.0.1:$NP"
expect "14 0.5 s later: from the cache, the first frame held" "True True" \
  "$(q 'len(c) == 0') $([ "$(luma)" -lt $((L0 - 10)) ] && echo True)"
dl run24 AVATAR=photo9.png AVATAR_OFFSET=-0.5 COMFY_URL="http://127.0.0.1:$NP"
expect "14 0.5 s earlier: further into the fade at 0.4 s" True "$([ "$(luma)" -gt $((L0 + 10)) ] && echo True)"
expect "14 audio and video equally long" True "$(same_length)"
dl run25 AVATAR=photo9.png AVATAR_OFFSET=soon COMFY_URL="http://127.0.0.1:$NP"
has "14 not a number" "AVATAR_OFFSET must be a number of seconds, not 'soon'" run25.log

if [ "$FAILED" -gt 0 ]; then
  echo "$FAILED checks failed, logs in $OUT"
  exit 1
fi
echo "avatar test passed: $OUT"
