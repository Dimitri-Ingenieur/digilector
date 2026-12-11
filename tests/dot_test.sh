#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Test of the laser dot (STYLE=dot) without GPU or servers (dummy speech, keyword matching): a small deck
# with a schema of labeled boxes, a slide that names nothing, a list of short entries, a chart whose legend
# the narration names (text of a vector graphic, as the PDF has it), and a list of long entries with a formula
# as text and an equation of PowerPoint. The dot is followed frame by frame in the sendcmd files of the slide
# clips and checked in the finished video: one calm path over the whole video - it appears with its first
# loop, circles each component once as it is named (in a schema the labeled box the sentence names, a formula
# whole), an entry of a list only at its start - a long one about its first quarter - and rests on its left;
# every loop by hand and a little different, it stands still in between (no tremor, no corner), keeps its
# place across slide changes, never jumps and never kinks. Then the planning on its own: moves that do not
# fit; what of a text it circles; and where the text of an element is - text that runs out of its box, off
# the slide, a text box with an equation that the PDF has only as a picture, a line shared with other text.
#   tests/dot_test.sh [output_dir]
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$(mktemp -d)}"
mkdir -p "$OUT" && cd "$OUT" || exit 1
OUT="$(pwd)"

# settings from the calling shell would change the runs
for v in $(compgen -e); do
  case "$v" in TTS*|LLM_*|COMFY_*|AVATAR*|HL_*|DOT_*|MAP|STICKY|STYLE|STOP_AFTER|WORK|DEBUG|W|H|FPS|PAUSE_*) unset "$v" ;; esac
done
export PYTHONIOENCODING=utf-8

FAILED=0
ok()     { echo "ok    $1"; }
fail()   { echo "FAIL  $1"; FAILED=$((FAILED + 1)); }
expect() { if [ "$2" = "$3" ]; then ok "$1"; else fail "$1: expected '$2', got '$3'"; fi; }

python3 - <<'EOF' || exit 1
import subprocess
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.oxml import parse_xml
from pptx.oxml.ns import qn
from pptx.util import Inches

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
s = prs.slides.add_slide(prs.slide_layouts[5])
s.shapes.title.text = 'Wasser'
grp = s.shapes.add_group_shape()
for i, t in enumerate(['Pumpe', 'Ventil', 'Tank']):
    grp.shapes.add_shape(1, Inches(1 + i * 4), Inches(3), Inches(3), Inches(1.5)).text_frame.text = t
grp._element.find('.//' + qn('p:cNvPr')).set('descr', 'Kreislauf')
s.notes_slide.notes_text_frame.text = (
    '[[Kreislauf]] Der Kreislauf besteht aus drei Teilen, die wir nacheinander ansehen. '
    'Die Pumpe treibt das Wasser an. Danach regelt das Ventil den Durchfluss. Das Wasser fließt dann weiter. '
    'Im Tank wird es gespeichert. [[-]] Soweit der Überblick.')
s = prs.slides.add_slide(prs.slide_layouts[5])
s.shapes.title.text = 'Pause'
s.notes_slide.notes_text_frame.text = 'Hier gibt es nichts zu zeigen. Alles bleibt, wie es ist.'
s = prs.slides.add_slide(prs.slide_layouts[1])
s.shapes.title.text = 'Ablauf'
body = s.placeholders[1]
body.text_frame.text = 'Druck messen'
for t in ('Temperatur regeln', 'Leistung berechnen'):
    body.text_frame.add_paragraph().text = t
s.notes_slide.notes_text_frame.text = (
    'Zuerst messen wir den Druck, und das dauert eine ganze Weile. Dann regeln wir die Temperatur, auch das '
    'braucht Zeit. Zuletzt berechnen wir die Leistung aus allen Werten.')
s = prs.slides.add_slide(prs.slide_layouts[5])
s.shapes.title.text = 'Preise'
cd = CategoryChartData()
cd.categories = ['2021', '2022', '2023', '2024']
cd.add_series('Kupfer', (8, 9, 8.5, 9.5))
cd.add_series('Aluminium', (2.5, 2.7, 2.2, 2.4))
gf = s.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(3.5), Inches(2), Inches(6), Inches(3.5), cd)
gf._element.find('.//' + qn('p:cNvPr')).set('descr', 'Preisdiagramm')
gf.chart.has_legend = True
gf.chart.legend.position, gf.chart.legend.include_in_layout = XL_LEGEND_POSITION.RIGHT, False
s.notes_slide.notes_text_frame.text = (
    'Das Diagramm zeigt die Preise der letzten Jahre. Der Kupfer ist deutlich teurer. '
    'Aluminium bleibt dagegen günstig.')
s = prs.slides.add_slide(prs.slide_layouts[1])
s.shapes.title.text = 'Kühlung'
body = s.placeholders[1]
body.text_frame.text = 'Die Pumpe fördert das Kühlwasser aus dem Vorratstank bis zum Wärmetauscher der Anlage'
for t in ('Das Ventil regelt den Durchfluss abhängig von der Temperatur', 'Leistung: P = U · I'):
    body.text_frame.add_paragraph().text = t
# an equation of PowerPoint (Insert > Equation) as PowerPoint saves it: the text box with the equation in
# mc:Choice, a picture of it in mc:Fallback for programs without equations (LibreOffice shows that one)
img = Image.new('RGB', (300, 96), 'white')
ImageDraw.Draw(img).text((20, 14), 'F = m · a', fill='black', font=ImageFont.truetype(
    subprocess.run(['fc-match', '-f', '%{file}', 'DejaVu Serif:italic'], capture_output=True, text=True).stdout, 56))
img.save('eq.png')
x, y, cx, cy = Inches(9.8), Inches(5.6), Inches(3), Inches(0.96)
pic = s.shapes.add_picture('eq.png', x, y, cx, cy)
rid = pic._element.xpath('.//a:blip/@r:embed')[0]
pic._element.getparent().remove(pic._element)
run = ''.join(f'<m:r><a:rPr lang="de-DE" sz="3200" i="1"><a:latin typeface="Cambria Math"/></a:rPr><m:t>{t}</m:t>'
              '</m:r>' for t in ('𝐹', '=', '𝑚', '⋅', '𝑎'))
box = (f'<p:nvSpPr><p:cNvPr id="40" name="TextBox 39"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm>'
       f'<a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>')
s.shapes._spTree.append(parse_xml(
    '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
    '<mc:Choice xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main" Requires="a14">'
    f'<p:sp>{box}<a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="none"/><a:lstStyle/><a:p><a14:m><m:oMathPara>'
    f'<m:oMath>{run}</m:oMath></m:oMathPara></a14:m><a:endParaRPr lang="de-DE" sz="3200"/></a:p></p:txBody></p:sp>'
    f'</mc:Choice><mc:Fallback><p:sp>{box}<a:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/>'
    '</a:stretch></a:blipFill></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="de-DE"><a:noFill/>'
    '</a:rPr><a:t> </a:t></a:r></a:p></p:txBody></p:sp></mc:Fallback></mc:AlternateContent>'))
s.notes_slide.notes_text_frame.text = (
    'Die Pumpe fördert das Kühlwasser zum Wärmetauscher, und das braucht seine Zeit. '
    'Das Ventil regelt den Durchfluss nach der Temperatur, auch das geht nicht schnell. '
    'Die Leistung folgt aus Spannung und Strom, wie die Formel zeigt. '
    '[[F = m · a]] Und die Kraft ergibt sich aus der Masse und der Beschleunigung des Körpers.')
prs.save('dot.pptx')
EOF

# q EXPR: Python expression over the run in dot_digilector - fr: per frame of the video the centers of the
# dot (p) and of its trailing copies (q1, q2), None while not shown, from the sendcmd files of the clips;
# step(f): how far the dot moved from frame f - 1 to f (None if not shown); slides: (first frame, end frame)
# per slide; rows: dot.tsv (what the dot circled and when); loops: the rows with a loop; moving(f): frame f
# within a move of dot.tsv; turn(f): how many degrees the way of the dot turns at frame f - 1; red(t, x, y):
# how red the video is at x, y at frame t (0..255).
cat > q.py <<'EOF'
import itertools, json, math, re, subprocess, sys
from pathlib import Path
FPS, DOT = 25, 44
work = Path('dot_digilector')
clips = [Path(ln.split("'")[1]) for ln in (work / 'clips.txt').read_text().splitlines()]
fr, slides = [], []
for c in clips:
    n = int(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries',
                            'stream=nb_read_packets', '-of', 'csv=p=0', str(c)], capture_output=True,
                           text=True).stdout)
    cmd, lines, cur, j = c.with_suffix('.cmd'), [], {}, 0
    if cmd.exists():
        for ln in cmd.read_text().splitlines():
            lines.append((float(ln.split()[0]), re.findall(r'overlay@(\w+) (x|y) (-?\d+)', ln)))
    slides.append((len(fr), len(fr) + n))
    for f in range(n):
        while j < len(lines) and lines[j][0] <= f / FPS + 1e-9:     # as sendcmd: from the frame at its time on
            for o, ax, v in lines[j][1]:
                cur[o, ax] = int(v)
            j += 1
        fr.append({o: (cur[o, 'x'] + DOT / 2, cur[o, 'y'] + DOT / 2) if cur.get((o, 'x'), -999) > -DOT else None
                   for o in ('p', 'q1', 'q2')})
hdr, *body = (work / 'dot.tsv').read_text(encoding='utf-8').splitlines()
rows = [dict(zip(hdr.split('\t'), r.split('\t'))) for r in body]
for r in rows:
    for k in ('t_named', 't_move', 't_loop', 't_still'):
        r[k] = float(r[k]) if r[k] else None
    r['box'] = [float(v) for v in r['box'].split(',')]
    r['slide'] = int(r['slide'])
loops = [r for r in rows if r['done'] == 'loop']
els = {e['text'][:60]: e for s in json.loads((work / 'elements.json').read_text()) for e in s['elements']}


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def step(f):
    return dist(fr[f]['p'], fr[f - 1]['p']) if f and fr[f]['p'] and fr[f - 1]['p'] else None


def moving(f):
    return any(r['t_move'] * FPS - 1 <= f <= r['t_still'] * FPS + 1 for r in rows if r['t_move'] is not None)


def frames(t0, t1):
    return range(math.ceil(t0 * FPS - 1e-6), min(len(fr), math.floor(t1 * FPS + 1e-6) + 1))


def sweep(r):
    """Degrees the dot turns around the middle of its box from the frame before its loop to the frame after
    (clockwise > 0)."""
    cx, cy = (r['box'][0] + r['box'][2]) / 2, (r['box'][1] + r['box'][3]) / 2
    a = [math.atan2(fr[f]['p'][1] - cy, fr[f]['p'][0] - cx) for f in frames(r['t_loop'] - 1 / FPS, r['t_still'])]
    return math.degrees(sum((b - a_ + math.pi) % (2 * math.pi) - math.pi for a_, b in zip(a, a[1:])))


def path(r):
    """The centers of the dot during the loop of row r."""
    return [fr[f]['p'] for f in frames(r['t_loop'], r['t_still'])]


def gap(r):
    """How far the loop of row r ends from where it began, as a share of its length."""
    lp = path(r)
    return dist(lp[0], lp[-1]) / sum(dist(a, b) for a, b in zip(lp, lp[1:]))


def ext(r):
    """How far the loop of row r passes its box on the left, the right, the top and the bottom (px)."""
    lp, (x0, y0, x1, y1) = path(r), r['box']
    return (x0 - min(p[0] for p in lp), max(p[0] for p in lp) - x1, y0 - min(p[1] for p in lp),
            max(p[1] for p in lp) - y1)


def turn(f):
    """Degrees the way of the dot turns at frame f - 1, None unless it moves 4 px or more from frame to frame
    there (below that the whole pixels of sendcmd blur the direction)."""
    a, b, c = fr[f - 2]['p'], fr[f - 1]['p'], fr[f]['p']
    if not (a and b and c) or dist(a, b) < 4 or dist(b, c) < 4:
        return None
    cos = ((b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1])) / dist(a, b) / dist(b, c)
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def outside(r, m=4):
    x0, y0, x1, y1 = r['box']
    return all(not (x0 + m < fr[f]['p'][0] < x1 - m and y0 + m < fr[f]['p'][1] < y1 - m)
               for f in frames(r['t_loop'], r['t_still']))


def on_segment(q, a, b, tol=3):
    """q lies on the way from a to b (within tol px)."""
    vx, vy = b[0] - a[0], b[1] - a[1]
    u = max(0.0, min(1.0, ((q[0] - a[0]) * vx + (q[1] - a[1]) * vy) / ((vx * vx + vy * vy) or 1)))
    return dist(q, (a[0] + u * vx, a[1] + u * vy)) <= tol


def rest(r):
    """Where the dot stands after the loop of row r."""
    return fr[min(len(fr) - 1, math.ceil(r['t_still'] * FPS + 1e-6))]['p']


def ink(s, x, y0, y1):
    """How dark slide s is at its darkest from x, y0 to x, y1 (0..255; the slide fills the video)."""
    from PIL import Image
    im = Image.open(sorted(work.glob('png_*/p-*.png'), key=lambda p: int(p.stem.split('-')[-1]))[s - 1]).convert('L')
    return 255 - min(im.getpixel((round(x), y)) for y in range(round(y0), round(y1)))


def red(f, x, y):
    from PIL import Image
    png = f'frame{f}.png'
    if not Path(png).exists():
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', 'dot.mp4', '-vf', f'select=eq(n\\,{f})', '-frames:v', '1',
                        png], check=True)
    r, g, b = Image.open(png).convert('RGB').getpixel((round(x), round(y)))
    return r - (g + b) / 2


first = next(f for f in range(len(fr)) if fr[f]['p'])
print(eval(f'({sys.argv[1]})'))
EOF
q() { python3 q.py "$1" 2>&1; }

echo "== 1 the deck with STYLE=dot"
W=1280 H=720 FPS=25 TTS=dummy MAP=lexical STYLE=dot DEBUG=1 python3 "$ROOT/digilector.py" dot.pptx -o dot.mp4 \
  > run1.log 2>&1
expect "1 digilector run" 0 "$?"
expect "1 the schema as a whole, then pump, valve and tank as they are named - not the water" \
  "[(1, 'Kreislauf'), (1, 'Pumpe'), (1, 'Ventil'), (1, 'Tank')]" \
  "$(q "[(r['slide'], r['text'].split()[0]) for r in rows if r['slide'] == 1]")"
expect "1 in the schema the box with the label" True \
  "$(q "all(r['box'][3] - r['box'][1] > 100 for r in rows if r['text'] in ('Pumpe', 'Ventil', 'Tank'))")"
expect "1 a slide that names nothing: nothing circled" "[]" "$(q "[r['text'] for r in rows if r['slide'] == 2]")"
expect "1 the list in the order it is named" "['Druck messen', 'Temperatur regeln', 'Leistung berechnen']" \
  "$(q "[r['text'] for r in rows if r['slide'] == 3]")"
expect "1 in the chart the series the narration names, from the text of the chart in the PDF" \
  "['Preisdiagramm', 'Kupfer', 'Aluminium']" "$(q "[r['text'] for r in rows if r['slide'] == 4]")"
expect "1 the long entries at their start, the formula as text and the equation of PowerPoint whole" \
  "[('Die Pumpe', 'start'), ('Das Ventil', 'start'), ('Leistung: P', 'whole'), ('F=m⋅a', 'whole')]" \
  "$(q "[(' '.join(r['text'].split()[:2]), r['how']) for r in rows if r['slide'] == 5]")"
expect "1 the short entries of a list whole, the schema, its boxes and the chart whole" \
  "['whole', 'whole', 'whole', 'whole', 'line', 'line', 'line', 'whole', 'whole', 'whole']" \
  "$(q "[r['how'] for r in rows if r['slide'] < 5]")"
expect "1 of a long entry only the start of its first line, about a quarter of it, in whole words" True \
  "$(q "all(abs(r['box'][0] - e['box'][0]) <= 2 and abs(r['box'][1] - e['box'][1]) <= 2
             and 0.15 <= (r['box'][2] - r['box'][0]) / (e['box'][2] - e['box'][0]) <= 0.4
             and r['box'][3] - r['box'][1] <= 0.6 * (e['box'][3] - e['box'][1])
             and ink(r['slide'], r['box'][2] + 3, r['box'][1] + 4, r['box'][3] - 4) < 60
             for r in rows if r['how'] == 'start' for e in [els[r['text']]])")"
expect "1 every one a full loop" 14 "$(q "len(loops)")"
expect "1 a loop starts when the sentence names the component, or right after the previous move" True \
  "$(q "all(0 <= r['t_loop'] - r['t_named'] <= 0.8 or abs(r['t_move'] - rows[k - 1]['t_still']) < 0.01
             for k, r in enumerate(rows) if r['done'] == 'loop')")"
expect "1 every move within its slide" True \
  "$(q "all(slides[r['slide'] - 1][0] <= r['t_move'] * FPS + 1e-6 and r['t_still'] * FPS <= slides[r['slide'] - 1][1]
             for r in loops)")"
expect "1 moves one after another" True \
  "$(q "all(a['t_still'] <= b['t_move'] + 1e-6 for a, b in zip(loops, loops[1:]))")"
expect "1 the dot appears with its first loop and stays" True \
  "$(q "abs(first / FPS - max(0, rows[0]['t_loop'] - 0.3)) <= 1 / FPS and all(x['p'] for x in fr[first:])")"
expect "1 each loop once around its component, clockwise, outside it, ending a little short of its start or past it" \
  True "$(q "all(330 <= sweep(r) <= 430 and outside(r) and gap(r) <= 0.15 for r in loops if r['how'] == 'whole')")"
expect "1 an entry of a list: about once around it (0.75 to 1.75 turns, either way), outside it" True \
  "$(q "all(0.7 * 360 <= abs(sweep(r)) <= 1.8 * 360 and outside(r) for r in loops if r['how'] != 'whole')")"
expect "1 an entry of a list: then the dot rests on its left, beside the text" True \
  "$(q "all(rest(r)[0] <= r['box'][0] - 0.3 * DOT and r['box'][1] - 0.3 * DOT <= rest(r)[1] <= r['box'][3] + 0.3 * DOT
             for r in loops if r['how'] != 'whole')")"
expect "1 by hand: the loops around the three boxes of the same size all differ (by 4 px or more on a side)" True \
  "$(q "all(max(abs(a - b) for a, b in zip(ext(r), ext(s))) >= 4 for r, s in itertools.combinations(
          [r for r in loops if r['text'] in ('Pumpe', 'Ventil', 'Tank')], 2))")"
expect "1 smooth: no kink, the way turns at most 60 degrees from frame to frame, where it joins a loop too" True \
  "$(q "max(turn(f) or 0 for f in range(2, len(fr))) <= 60")"
expect "1 no tremor: the dot moves only on its way to a component and around it" True \
  "$(q "all(not step(f) for f in range(len(fr)) if not moving(f))")"
expect "1 no jumps, at slide changes neither: at most 60 px from frame to frame (across the slide in a second)" True \
  "$(q "max(step(f) or 0 for f in range(len(fr))) <= 60")"
expect "1 the place carried over to the next slide" True \
  "$(q "all(fr[a]['p'] == fr[a - 1]['p'] for a, _ in slides[1:])")"
expect "1 a slide that names nothing: the dot stays where it was" True \
  "$(q "len({fr[f]['p'] for f in range(slides[1][0] - 1, slides[1][1])}) == 1")"
expect "1 never parked in the top left corner" True \
  "$(q "not any(x['p'] and x['p'][0] < 2 * DOT and x['p'][1] < 2 * DOT for x in fr)")"
expect "1 trailing copies only while the dot moves, on its way from the frame before" True \
  "$(q "all((x['q1'] is None and x['q2'] is None) if not step(f) or step(f) < 1 else
             all(on_segment(x[o], fr[f - 1]['p'], x['p'], 3 + 0.3 * step(f)) for o in ('q1', 'q2') if x[o])
             for f, x in enumerate(fr) if f)")"
expect "1 the trailing copies while it moves fast" True \
  "$(q "all(x['q1'] and x['q2'] for f, x in enumerate(fr) if (step(f) or 0) >= 3)")"
expect "1 in the video: no dot before it appears, the dot where it stands" True \
  "$(q "(lambda f, p: red(f, p[0] + 0.3 * DOT, p[1]) > 120 and red(0, p[0] + 0.3 * DOT, p[1]) < 30)(
          (slides[1][0] + slides[1][1]) // 2, fr[slides[1][0]]['p'])")"
expect "1 in the video: the dot fades in" True \
  "$(q "red(first + 1, fr[first]['p'][0] + 0.3 * DOT, fr[first]['p'][1]) + 60
        < red(first + 6, fr[first]['p'][0] + 0.3 * DOT, fr[first]['p'][1])")"

echo "== 2 the same again: every clip from the cache"
ls -l --time-style=+%s.%N dot_digilector/clips > clips1.txt
W=1280 H=720 FPS=25 TTS=dummy MAP=lexical STYLE=dot DEBUG=1 python3 "$ROOT/digilector.py" dot.pptx -o dot.mp4 \
  > run2.log 2>&1
expect "2 digilector run" 0 "$?"
ls -l --time-style=+%s.%N dot_digilector/clips > clips2.txt
expect "2 no clip rendered again: the loops by hand, yet the same in every run" "" "$(diff clips1.txt clips2.txt)"

echo "== 3 moves that do not fit"
python3 - "$ROOT/digilector.py" > plan.txt 2>&1 <<'EOF'
import importlib.util, math, os, sys, tempfile
from pathlib import Path
os.environ.update(W='1280', H='720', FPS='25')
spec = importlib.util.spec_from_file_location('dl', sys.argv[1])
dl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dl)
g = {'ox': 0, 'oy': 0, 'sw': 1280, 'sh': 720}
els = [{'n': 1, 'kind': 'par', 'text': 'Druck messen', 'box': [100, 100, 500, 150]},
       {'n': 2, 'kind': 'par', 'text': 'Temperatur regeln', 'box': [100, 400, 500, 450]},
       {'n': 3, 'kind': 'par', 'text': 'Leistung berechnen', 'box': [800, 600, 1200, 650]}]


def item(idx, start, dur, sents):                 # sents: (text, element, t0, t1)
    return {'idx': idx, 'start': start, 'dur': dur, 'nframes': round(dur * 25), 'els': els,
            'sents': [(s[0], None) for s in sents], 'map': [s[1] for s in sents], 'times': [s[2:] for s in sents]}


items = [item(1, 0.0, 6.0, [('Wir messen den Druck.', 1, 0.5, 2.0), ('Dann die Temperatur.', 2, 2.3, 3.5),
                            ('Und die Leistung.', 3, 5.6, 5.95)]),
         item(2, 6.0, 4.0, [('Die Leistung.', 3, 0.2, 1.5)])]
work = Path(tempfile.mkdtemp())
at, appear = dl.dot_plan(items, g, work)
rows = [r.split('\t') for r in (work / 'dot.tsv').read_text().splitlines()[1:]]
print('done', [r[5] for r in rows])
m = [(float(r[2]), float(r[4])) for r in rows if r[2]]
print('in order', all(a[1] <= b[0] + 1e-6 for a, b in zip(m, m[1:])))
print('slide 2 not before it starts', float(rows[3][2]) >= 6.0 - 1e-6)
print('slide 1 done before it ends', all(e <= 6.0 for s, e in m[:2]))
ts = [k / 1000 for k in range(10001)]
ps = [at(t) for t in ts]
print('hidden only before it appears', all((p is None) == (t < appear) for t, p in zip(ts, ps)))
print('never faster than 2500 px/s', max(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(ps, ps[1:])
                                         if a and b) <= 2.5)
EOF
expect "3 too little time before the slide ends: not circled; the others: looped" \
  "done ['loop', 'loop', 'skipped', 'loop']" "$(grep '^done' plan.txt || cat plan.txt)"
expect "3 moves one after another" "in order True" "$(grep '^in order' plan.txt)"
expect "3 no move before its slide starts" "slide 2 not before it starts True" "$(grep '^slide 2' plan.txt)"
expect "3 no move into the next slide" "slide 1 done before it ends True" "$(grep '^slide 1' plan.txt)"
expect "3 shown from the first loop on" "hidden only before it appears True" "$(grep '^hidden' plan.txt)"
expect "3 no jump anywhere" "never faster than 2500 px/s True" "$(grep '^never' plan.txt)"

echo "== 4 what of a text the dot circles"
python3 - "$ROOT/digilector.py" > text.txt 2>&1 <<'EOF'
import importlib.util, os, sys, tempfile
from pathlib import Path
os.environ.update(W='1280', H='720', FPS='25')
spec = importlib.util.spec_from_file_location('dl', sys.argv[1])
dl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dl)
g = {'ox': 0, 'oy': 0, 'sw': 1280, 'sh': 720}


def line(y, *words):                              # a text line of the PDF, 40 px high: words (text, x0, x1)
    w = [[a, y, b, y + 40, t] for t, a, b in words]
    return {'b': [w[0][0], y, w[-1][2], y + 40], 'raw': ' '.join(t for t, *_ in words), 'w': w}


long = line(100, ('•', 100, 112), ('Die', 130, 170), ('Pumpe', 180, 260), ('fördert', 270, 350), ('das', 360, 400),
            ('Kühlwasser', 410, 560), ('zum', 570, 620), ('Wärmetauscher', 630, 900))
print('a long line', dl.text_start({'box': [100, 100, 900, 140]}, [long], 1280))
print('one that wraps', dl.text_start({'box': [100, 100, 900, 190]}, [long, line(150, ('der', 130, 180),
                                                                                  ('Anlage', 190, 300))], 1280))
print('a short one', dl.text_start({'box': [100, 100, 420, 140]}, [line(100, ('•', 100, 112), ('Druck', 130, 250),
                                                                         ('messen', 260, 420))], 1280))
print('its first word most of it', dl.text_start({'box': [100, 100, 560, 140]}, [line(
    100, ('•', 100, 112), ('Temperaturregelung', 130, 480), ('an', 490, 560))], 1280))
print('no words', dl.text_start({'box': [100, 100, 900, 140]}, [], 1280))
print('a table row', dl.text_start({'box': [100, 295, 1000, 345]}, [
    line(300, ('Pumpe', 110, 220)), line(300, ('3', 500, 520), ('kW', 530, 580)), line(300, ('läuft', 900, 990))], 1280))
print('formulas', [bool(dl.formula([{'text': t}])) for t in ('P = U · I', 'Leistung: P = U · I', 'η = P_ab / P_zu',
                                                           '∑ x', 'Kosten ≈ 30 % höher als geplant',
                                                           'Die Pumpe fördert das Wasser')],
      bool(dl.formula([{'text': 'x', 'eq': True}])))
eq = [(s['kind'], s['pars']) for s in dl.extract_pptx('dot.pptx')['slides'][4]['shapes']
      if s['pars'] and s['pars'][0].get('eq')]
print('the equation of PowerPoint', eq)
els = [{'n': 1, 'kind': 'par', 'text': 'Die Pumpe fördert das Kühlwasser zum Wärmetauscher', 'box': [100, 100, 900, 140]},
       {'n': 2, 'kind': 'text', 'text': 'Tank', 'box': [100, 400, 300, 500], 'shape': True},
       {'n': 3, 'kind': 'par', 'text': 'Leistung: P = U · I', 'box': [100, 200, 500, 240], 'formula': True},
       {'n': 4, 'kind': 'picture', 'text': 'Anlage', 'box': [600, 300, 1000, 600]},
       {'n': 5, 'kind': 'text', 'text': 'Ventil', 'box': [700, 400, 800, 430]},
       {'n': 6, 'kind': 'picture', 'text': 'Hintergrund', 'box': [0, 0, 1280, 720]}]
it = {'els': els, 'plines': [long], 'sents': [(t, None) for t in ('Die Pumpe.', 'Der Tank.', 'Die Leistung.', 'Das Ventil.')],
      'map': [1, 2, 3, 5], 'times': [(0, 1), (1, 2), (2, 3), (3, 4)]}
print('circled whole', [(text, start is None) for _, _, text, start in dl.dot_targets(it, g)])


def item(start, dur, sents):                      # sents: (text, element, t0, t1)
    return {'idx': 1, 'start': start, 'dur': dur, 'nframes': round(dur * 25), 'els': els[:1] + [
        {'n': 2, 'kind': 'par', 'text': 'Temperatur regeln', 'box': [100, 400, 500, 450]},
        {'n': 3, 'kind': 'par', 'text': 'Leistung berechnen', 'box': [800, 600, 1200, 650]}],
            'sents': [(s[0], None) for s in sents], 'map': [s[1] for s in sents], 'times': [s[2:] for s in sents]}


work = Path(tempfile.mkdtemp())
at, appear = dl.dot_plan([item(0.0, 8.0, [('Die Pumpe.', 1, 0.1, 0.4), ('Die Temperatur.', 2, 3.6, 3.8),
                                          ('Die Leistung.', 3, 4.2, 4.6)])], g, work)
p = at(3.95)
print('no time to circle it: only the way, to its left', [r.split('\t')[5] for r in (work / 'dot.tsv').read_text(
    ).splitlines()[1:]], 100 - 0.3 * dl.DOT >= p[0] and 400 - 13 <= p[1] <= 450 + 13)
EOF
expect "4 a long line: its first quarter in whole words" "a long line [100, 100, 260, 140]" \
  "$(grep '^a long line' text.txt || cat text.txt)"
expect "4 one that wraps: the start of its first line" "one that wraps [100, 100, 260, 140]" \
  "$(grep '^one that wraps' text.txt)"
expect "4 a short one (up to a third of the slide): all of it" "a short one [100, 100, 420, 140]" \
  "$(grep '^a short one' text.txt)"
expect "4 its first word most of the line: all of it" "its first word most of it [100, 100, 560, 140]" \
  "$(grep '^its first word' text.txt)"
expect "4 without the words of the PDF: all of it" "no words [100, 100, 900, 140]" "$(grep '^no words' text.txt)"
expect "4 a table row: the start of its first cells" "a table row [110, 300, 220, 340]" "$(grep '^a table row' text.txt)"
expect "4 formulas: an equation, a relation or a big operator with at most two words" \
  "formulas [True, True, True, True, False, False] True" "$(grep '^formulas' text.txt)"
expect "4 an equation of PowerPoint (mc:AlternateContent) is a component, its text in plain letters" \
  "the equation of PowerPoint [('shape', [{'level': 0, 'text': 'F=m⋅a', 'eq': True}])]" \
  "$(grep '^the equation' text.txt)"
expect "4 a bullet at its start, also on a picture behind all; a box of a schema, a formula, a label whole" \
  "circled whole [('Die Pumpe fördert das Kühlwasser zum Wärmetauscher', False), ('Tank', True), ('Leistung: P = U · I', True), ('Ventil', True)]" \
  "$(grep '^circled whole' text.txt)"
expect "4 no time to circle an entry: the dot goes to its left all the same" \
  "no time to circle it: only the way, to its left ['loop', 'way', 'loop'] True" "$(grep '^no time' text.txt)"

echo "== 5 where the text of an element is"
python3 - <<'EOF' || exit 1
import subprocess
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.oxml import parse_xml
from pptx.util import Inches, Pt
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
s = prs.slides.add_slide(prs.slide_layouts[6])
tf = s.shapes.add_textbox(Inches(1), Inches(3.5), Inches(8), Inches(1)).text_frame
tf.word_wrap, tf.auto_size = True, MSO_AUTO_SIZE.NONE
for i, t in enumerate(('Erster Punkt im Kasten', 'Zweiter Punkt, schon darunter', 'Dritter Punkt mit Text',
                       'Vierter Punkt', 'Fünfter Punkt', 'Sechster Punkt', 'Siebter Punkt',
                       'Achter Punkt am unteren Rand', 'Neunter Punkt unter der Folie')):
    para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
    para.text = t
    para.runs[0].font.size = Pt(28)
s.notes_slide.notes_text_frame.text = 'Ein Kasten, aus dem der Text herausläuft.'
# a text box with an equation as PowerPoint keeps it: the text in mc:Choice, a picture of it in mc:Fallback,
# which LibreOffice shows - three paragraphs: two lines, one line, two lines
s = prs.slides.add_slide(prs.slide_layouts[6])
img = Image.new('RGBA', (1200, 500), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
fnt = ImageFont.truetype(subprocess.run(['fc-match', '-f', '%{file}', 'DejaVu Sans'], capture_output=True,
                                        text=True).stdout, 40)
for y, t in ((20, 'Erster Absatz, der über'), (70, 'zwei Zeilen geht'), (190, 'Zweiter Absatz → kurz'),
             (310, 'Dritter Absatz, auch'), (360, 'mit zwei Zeilen')):
    d.text((20, y), t, fill=(20, 20, 20, 255), font=fnt)
img.save('absatz.png')
x, y, cx, cy = Inches(1), Inches(2), Inches(6), Inches(2.5)
pic = s.shapes.add_picture('absatz.png', x, y, cx, cy)
rid = pic._element.xpath('.//a:blip/@r:embed')[0]
pic._element.getparent().remove(pic._element)
box = (f'<p:nvSpPr><p:cNvPr id="40" name="TextBox 39"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm>'
       f'<a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>')
pars = ('<a:p><a:r><a:rPr lang="de-DE" sz="2000"/><a:t>Erster Absatz, der über zwei Zeilen geht</a:t></a:r></a:p>'
        '<a:p><a:r><a:rPr lang="de-DE" sz="2000"/><a:t>Zweiter Absatz </a:t></a:r><a14:m><m:oMath><m:r>'
        '<m:t>→</m:t></m:r></m:oMath></a14:m><a:r><a:rPr lang="de-DE" sz="2000"/><a:t> kurz</a:t></a:r></a:p>'
        '<a:p><a:r><a:rPr lang="de-DE" sz="2000"/><a:t>Dritter Absatz, auch mit zwei Zeilen</a:t></a:r></a:p>')
s.shapes._spTree.append(parse_xml(
    '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
    '<mc:Choice xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main" Requires="a14">'
    f'<p:sp>{box}<a:noFill/></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/>{pars}</p:txBody></p:sp>'
    f'</mc:Choice><mc:Fallback><p:sp>{box}<a:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/>'
    '</a:stretch></a:blipFill></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="de-DE"><a:noFill/>'
    '</a:rPr><a:t> </a:t></a:r></a:p></p:txBody></p:sp></mc:Fallback></mc:AlternateContent>'))
s.notes_slide.notes_text_frame.text = 'Ein Text mit einer Formel, als Bild.'
prs.save('text.pptx')
EOF
W=1280 H=720 FPS=25 TTS=dummy MAP=lexical STOP_AFTER=map python3 "$ROOT/digilector.py" text.pptx -o text.mp4 \
  > run5.log 2>&1
expect "5 digilector run" 0 "$?"
python3 - "$ROOT/digilector.py" > text5.txt 2>&1 <<'EOF'
import glob, importlib.util, json, os, re, sys
os.environ.update(W='1280', H='720', FPS='25')
spec = importlib.util.spec_from_file_location('dl', sys.argv[1])
dl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dl)
els = [s['elements'] for s in json.load(open('text_digilector/elements.json'))]
html = open(glob.glob('text_digilector/bbox_*.html')[0]).read()
pdf = {}                                      # the lines of slide 1 as the PDF has them (pixels: 4/3 per point)
for ln in re.findall(r'<line[^>]*>.*?</line>', html.split('<page')[1], re.S):
    ws = re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>', ln)
    pdf[' '.join(w[4] for w in ws)] = [float(ws[0][0]) * 4 / 3, float(ws[0][1]) * 4 / 3,
                                         float(ws[-1][2]) * 4 / 3, float(ws[-1][3]) * 4 / 3]


def near(a, b, tol=4):
    return all(abs(u - v) <= tol for u, v in zip(a, b))


print('overflow', [e['text'] for e in els[0]] == ['Erster Punkt im Kasten', 'Zweiter Punkt, schon darunter',
      'Dritter Punkt mit Text', 'Vierter Punkt', 'Fünfter Punkt', 'Sechster Punkt', 'Siebter Punkt',
      'Achter Punkt am unteren Rand'], all(near(e['box'], pdf[e['text']]) for e in els[0]))
ys = [(192 + 0.48 * a, 192 + 0.48 * b) for a, b in ((20, 115), (190, 235), (310, 405))]
print('picture', [e['text'] for e in els[1]] == ['Erster Absatz, der über zwei Zeilen geht', 'Zweiter Absatz → kurz',
      'Dritter Absatz, auch mit zwei Zeilen'], all(abs(e['box'][1] - a) <= 6 and abs(e['box'][3] - b) <= 6
                                                  and 96 <= e['box'][0] <= 110 for e, (a, b) in zip(els[1], ys)))


def line(t, y, *ws):                          # a text line of the PDF, 40 px high: words (text, x0, x1)
    return {'n': dl.norm(t), 'b': [ws[0][1], y, ws[-1][2], y + 40], 'w': [[a, y, b, y + 40, w] for w, a, b in ws]}


print('shared line', dl.match_units(['Dürfen wir dann noch darauf verzichten?'], [
    line('Dürfen wir dann noch darauf', 100, ('Dürfen', 100, 200), ('darauf', 500, 600)),
    line('Hochschule verzichten?', 140, ('Hochschule', 20, 180), ('verzichten?', 220, 380))]))
print('not found', dl.fill_gaps([[100, 100, 600, 140], None, [100, 200, 500, 240]], [80, 90, 1200, 400]))
EOF
expect "5 text that runs out of its box: found where the PDF has it, what runs off the slide left out" \
  "overflow True True" "$(grep '^overflow' text5.txt || cat text5.txt)"
expect "5 a text the PDF has only as a picture: its paragraphs where the slide shows their lines" "picture True True" \
  "$(grep '^picture' text5.txt)"
expect "5 a line with other text beside it: only the words of the paragraph" \
  "shared line [[100, 100, 600, 180]]" "$(grep '^shared line' text5.txt)"
expect "5 a paragraph not found between two found: as wide as their text, a line high" \
  "not found [[100, 100, 600, 140], [100, 140, 600, 200], [100, 200, 500, 240]]" "$(grep '^not found' text5.txt)"

if [ "$FAILED" -gt 0 ]; then
  echo "$FAILED checks failed, logs in $OUT"
  exit 1
fi
echo "dot test passed: $OUT"
