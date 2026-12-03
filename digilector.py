#!/usr/bin/env python3
"""digilector - End the silence of the slides.

Turns a PowerPoint deck plus speaker notes into a narrated lecture video: every slide is
shown while its notes are spoken (Fish Audio Drama 3 or any other TTS), and the element that
is currently being talked about is highlighted (box, spotlight or laser dot). Runs fully local.

  digilector deck.pptx [-o deck.mp4] [--pdf export.pdf] [--notes notes.txt]

Speaker text: slide notes (default) or a --notes file with blocks starting with "--- 3" or
"## Slide 3" (number = slide number in the PPTX, 1-based, hidden slides included).
--pdf: PDF exported from PowerPoint instead of LibreOffice rendering (exact layout).

Markers inside the speaker text (apply from that sentence until the next marker):
  [[search text]]  highlight the element that contains this text
  [[#4]]           element 4 (numbers: DEBUG=1 -> WORK/debug/sNNN.png)
  [[-]]            highlight nothing
  [[auto]]         back to automatic matching

Local only: connects to localhost/LAN only (aborts otherwise, ALLOW_REMOTE=1 overrides).
digilector can start services itself and stop them afterwards (frees the VRAM):
  TTS_SERVER / LLM_SERVER           start command (run via bash, offline variables set)
  TTS_SERVER_CWD / LLM_SERVER_CWD   working directory     *_SERVER_KEEP=1  keep running
  SERVER_TIMEOUT (900 s)            logs: WORK/tts_server.log, WORK/llm_server.log
  If a service already answers at the URL, it is used and left alone.

Environment variables (default in brackets):
  WORK (<out>_digilector)  W (1920) H (1080) FPS (30) JOBS (4) BG (0xFFFFFF)
  TTS (fish): fish | cmd | dummy
    TTS_URL (http://127.0.0.1:8090/v1/tts)
    TTS_REF_WAV (voice sample; transcript from TTS_REF_TEXT or a .txt/.lab next to it)  TTS_REF_ID
    TTS_SEED (42)  TTS_TEMP  TTS_TOP_P  TTS_API_KEY  TTS_JOBS (1)  TTS_TRIM (1)
    TTS_EXPAND (1, expands German abbreviations such as "z. B.")
    TTS_CMD: shell command for TTS=cmd, text on stdin, {out} = target WAV
  MAP (auto): auto | llm | lexical | none     STICKY (1, lexical only)
    LLM_URL (http://127.0.0.1:8000/v1)  LLM_MODEL (first served model)  LLM_API_KEY
    LLM_VISION (0)  LLM_NOTHINK (1)
  STYLE (box): box | spot | dot | both
    HL_COLOR (0xE53935)  HL_FILL (0xFFEB3B@0.22, empty = off)  HL_T (5)  HL_PAD (10)
    SPOT_A (0.45)  HL_LEAD (0.15)  HL_HOLD (0.3)  DOT_MOVE (0.35)  DOT_SIZE (44)
  PAUSE_START (0.5) PAUSE_SENT (0.35) PAUSE_END (0.8) EMPTY_DUR (3.0)
  VENC (auto): auto | h264_nvenc | libx264   CQ (23)  CRF (20)
  SUBS (soft): soft | burn | off   SUB_LANG (ger)   LOUDNORM (1)
  AVATAR: talking-head video (made from WORK/narration.wav)  AVATAR_H (320)  AVATAR_POS (br)
  AI_LABEL: visible note in the video, e.g. "AI-generated voice"  AI_LABEL_SIZE (22)
    AI_LABEL_POS (bl, tl with SUBS=burn): tl | tr | bl | br
  AI_META (AI-generated narration and highlighting (digilector)): MP4 comment tag
  DEBUG (0)  STOP_AFTER: extract | map | tts
"""
import argparse
import base64
import hashlib
import ipaddress
import json
import math
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse


def E(k, d=''):
    return os.environ.get(k, d)


W, H, FPS = int(E('W', '1920')), int(E('H', '1080')), int(E('FPS', '30'))
SR = 48000
if SR % FPS:
    sys.exit('[digilector] FPS must divide 48000 (24/25/30/50/60)')
SPF = SR // FPS
BG = E('BG', '0xFFFFFF')


def log(*a):
    print('[digilector]', *a, file=sys.stderr, flush=True)


def die(msg):
    sys.exit(f'[digilector] ERROR: {msg}')


def run(cmd, cwd=None, inp=None):
    cmd = [str(c) for c in cmd]
    p = subprocess.run(cmd, cwd=cwd, input=inp, capture_output=True, text=True)
    if p.returncode:
        die(f"{' '.join(cmd)[:500]}\n{p.stderr[-3000:]}")
    return p.stdout


def hsh(*parts):
    return hashlib.sha1('\x1f'.join(map(str, parts)).encode()).hexdigest()[:16]


def fhash(p):
    return hashlib.sha1(Path(p).read_bytes()).hexdigest()[:16]


def norm(s):
    return re.sub(r'[\W_]+', '', s.lower())


def ubox(bs):
    return [min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)]


# ---------------------------------------------------------------- local services, offline

OFFLINE_ENV = {'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1', 'HF_DATASETS_OFFLINE': '1',
               'VLLM_NO_USAGE_STATS': '1', 'DO_NOT_TRACK': '1'}


def local_ok(url, what, fatal=True):
    """Allow localhost/LAN targets only."""
    if E('ALLOW_REMOTE') == '1':
        return True
    host = urlparse(url).hostname or ''
    try:
        addrs = {ai[4][0].split('%')[0] for ai in socket.getaddrinfo(host, None)}
    except OSError:
        addrs = set()
    bad = [a for a in addrs if not (lambda ip: ip.is_loopback or ip.is_private or ip.is_link_local)(
        ipaddress.ip_address(a))]
    if addrs and not bad:
        return True
    msg = f'{what} URL {url} is not local ({", ".join(bad) or "unresolvable"}); ALLOW_REMOTE=1 overrides'
    if fatal:
        die(msg)
    log('   ' + msg)
    return False


def tcp_up(url):
    u = urlparse(url)
    try:
        with socket.create_connection((u.hostname, u.port or 80), timeout=1):
            return True
    except OSError:
        return False


def tail(path, n=25):
    try:
        return '\n'.join(Path(path).read_text(errors='replace').splitlines()[-n:])
    except OSError:
        return ''


@contextmanager
def managed(name, cmd, cwd, ready, work):
    """Start a local service, wait until it answers, stop it afterwards (frees the VRAM)."""
    if not cmd or ready():
        yield
        return
    lf = work / f'{name.lower()}_server.log'
    log(f'   starting {name} server (log: {lf})')
    with open(lf, 'ab') as fh:
        p = subprocess.Popen(cmd, shell=True, executable='/bin/bash', cwd=cwd or None,
                             env={**os.environ, **OFFLINE_ENV}, stdout=fh, stderr=subprocess.STDOUT,
                             start_new_session=True)
    t0, tmo = time.time(), float(E('SERVER_TIMEOUT', '900'))
    try:
        while not ready():
            if p.poll() is not None:
                t = tail(lf)
                hint = ('\n-> VRAM in use? Is another GPU service still running (e.g. vLLM)?'
                        if 'out of memory' in t.lower() else '')
                die(f'{name} server exited (code {p.returncode}):\n{t}{hint}')
            if time.time() - t0 > tmo:
                die(f'{name} server not ready after {tmo:.0f} s:\n{tail(lf)}')
            time.sleep(2)
        log(f'   {name} server ready after {time.time() - t0:.0f} s')
        yield
    finally:
        if p.poll() is None and E(f'{name}_SERVER_KEEP') != '1':
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            log(f'   {name} server stopped')


# ---------------------------------------------------------------- read PPTX

SKIP_PH = {'FOOTER', 'SLIDE_NUMBER', 'DATE', 'HEADER'}
TITLE_PH = {'TITLE', 'CENTER_TITLE', 'VERTICAL_TITLE'}


def extract_pptx(path):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.oxml.ns import qn

    def walk(shapes, xf=None):
        for shp in shapes:
            try:
                x, y, w, h = shp.left, shp.top, shp.width, shp.height
            except Exception:
                continue
            if None in (x, y, w, h):
                continue
            yield shp, (xf(x, y, w, h) if xf else (x, y, w, h))
            if shp.shape_type == MSO_SHAPE_TYPE.GROUP:
                xfrm = shp._element.grpSpPr.find(qn('a:xfrm'))
                co = ce = None
                if xfrm is not None:
                    co, ce = xfrm.find(qn('a:chOff')), xfrm.find(qn('a:chExt'))
                if co is not None and ce is not None and int(ce.get('cx')) and int(ce.get('cy')):
                    c = (int(co.get('x')), int(co.get('y')), int(ce.get('cx')), int(ce.get('cy')))
                else:
                    c = (x, y, w, h)

                def cxf(a, b, cw, ch, g=(x, y, w, h), c=c, parent=xf):
                    sx, sy = g[2] / c[2], g[3] / c[3]
                    r = (g[0] + (a - c[0]) * sx, g[1] + (b - c[1]) * sy, cw * sx, ch * sy)
                    return parent(*r) if parent else r
                yield from walk(shp.shapes, cxf)

    def all_text(shapes):
        out = []
        for s in shapes:
            if s.shape_type == MSO_SHAPE_TYPE.GROUP:
                out.append(all_text(s.shapes))
            elif getattr(s, 'has_text_frame', False) and s.has_text_frame:
                out.append(s.text_frame.text)
        return ' '.join(t for t in out if t.strip())

    prs = Presentation(path)
    deck = {'w': prs.slide_width, 'h': prs.slide_height, 'slides': []}
    for idx, slide in enumerate(prs.slides, 1):
        notes = ''
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text
        shapes = []
        for shp, box in walk(slide.shapes):
            el = shp._element
            ph = None
            if shp.is_placeholder:
                try:
                    ph = shp.placeholder_format.type.name
                except Exception:
                    ph = None
            if ph in SKIP_PH:
                continue
            cnv = el.find('.//' + qn('p:cNvPr'))
            name = cnv.get('name', '') if cnv is not None else ''
            descr = (cnv.get('descr') or cnv.get('title') or '') if cnv is not None else ''
            tag = el.tag.split('}')[-1]
            if shp.shape_type == MSO_SHAPE_TYPE.GROUP:
                kind = 'group'
                descr = (descr + ' ' + all_text(shp.shapes)).strip()
            elif tag == 'pic':
                kind = 'picture'
            elif getattr(shp, 'has_table', False) and shp.has_table:
                kind = 'table'
            elif getattr(shp, 'has_chart', False) and shp.has_chart:
                kind = 'chart'
                try:
                    if shp.chart.has_title:
                        descr = descr or shp.chart.chart_title.text_frame.text
                except Exception:
                    pass
            elif tag == 'graphicFrame':
                kind = 'graphic'
            elif tag == 'cxnSp':
                continue
            else:
                kind = 'shape'
            pars, rows = [], []
            if getattr(shp, 'has_text_frame', False) and shp.has_text_frame:
                for p in shp.text_frame.paragraphs:
                    t = re.sub(r'\s+', ' ', p.text.replace('\v', ' ')).strip()
                    if t:
                        pars.append({'level': p.level, 'text': t})
            if kind == 'table':
                yy = 0
                for r in shp.table.rows:
                    cells = [re.sub(r'\s+', ' ', c.text).strip() for c in r.cells]
                    rows.append({'text': ' | '.join(c for c in cells if c), 'y': yy, 'h': r.height})
                    yy += r.height
            if kind == 'shape' and not pars:
                continue
            shapes.append({'sid': shp.shape_id, 'name': name, 'descr': descr, 'kind': kind,
                           'title': ph in TITLE_PH, 'box': [int(v) for v in box], 'pars': pars, 'rows': rows,
                           'auto': shp.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE})
        deck['slides'].append({'idx': idx, 'hidden': slide._element.get('show') == '0',
                               'notes': notes, 'shapes': shapes})
    return deck


def read_notes_file(p):
    blocks, cur = {}, None
    for line in Path(p).read_text(encoding='utf-8').splitlines():
        m = re.match(r'^\s*(?:-{3,}|#{1,3})\s*(?:folie|slide)?\s*(\d+)\s*-*\s*$', line, re.I)
        if m:
            cur = int(m.group(1))
            blocks[cur] = []
        elif cur is not None:
            blocks[cur].append(line)
    return {k: '\n'.join(v).strip() for k, v in blocks.items()}


# ---------------------------------------------------------------- render

def pptx_to_pdf(pptx, work):
    pdf = work / f'deck_{fhash(pptx)}.pdf'
    if pdf.exists():
        return pdf
    lo = work / 'lo'
    shutil.rmtree(lo, ignore_errors=True)
    run(['soffice', f"-env:UserInstallation=file://{work / 'lo_profile'}", '--headless',
         '--convert-to', 'pdf', '--outdir', lo, pptx])
    src = lo / (pptx.stem + '.pdf')
    if not src.exists():
        die('LibreOffice produced no PDF (is another soffice instance running?)')
    src.rename(pdf)
    return pdf


def pdf_pages(pdf, work):
    out = work / f'bbox_{fhash(pdf)}.html'
    if not out.exists():
        run(['pdftotext', '-bbox-layout', pdf, out])
    ns = '{http://www.w3.org/1999/xhtml}'
    pages = []
    for pg in ET.parse(out).getroot().iter(ns + 'page'):
        lines = []
        for ln in pg.iter(ns + 'line'):
            txt = ' '.join((w.text or '') for w in ln.iter(ns + 'word'))
            lines.append({'b': [float(ln.get(k)) for k in ('xMin', 'yMin', 'xMax', 'yMax')], 'raw': txt})
        pages.append({'w': float(pg.get('width')), 'h': float(pg.get('height')), 'lines': lines})
    return pages


def render_pngs(pdf, work, sw, sh):
    d = work / f'png_{fhash(pdf)}_{sw}x{sh}'
    if not d.exists():
        tmp = work / 'png_tmp'
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir()
        run(['pdftoppm', '-png', '-scale-to-x', sw, '-scale-to-y', sh, pdf, tmp / 'p'])
        tmp.rename(d)
    return sorted(d.glob('p-*.png'), key=lambda p: int(p.stem.split('-')[-1]))


# ---------------------------------------------------------------- elements + geometry

def match_units(units, lines):
    """Assign rendered PDF text lines to the paragraphs/rows of a shape."""
    U = [norm(u) for u in units]
    got = [[] for _ in U]
    if not U:
        return []
    k, rem = 0, U[0]
    for ln in lines:
        l = ln['n']
        if len(l) < 2:
            continue
        placed = False
        for kk in range(k, min(k + 3, len(U))):
            tgt = rem if kk == k else U[kk]
            for cut in range(4):
                frag = l[cut:]
                if len(frag) < 2:
                    break
                pos = tgt.find(frag)
                if pos >= 0 and (kk == k or pos <= 3):
                    if kk != k:
                        k, rem = kk, U[kk]
                        pos = rem.find(frag)
                    rem = rem[pos + len(frag):]
                    got[k].append(ln['b'])
                    placed = True
                    break
            if placed:
                break
        if not placed and len(l) >= 4:
            for kk, u in enumerate(U):
                if l in u:
                    got[kk].append(ln['b'])
                    break
    return [ubox(g) if g else None for g in got]


def fill_gaps(m, bx):
    """Place paragraphs without matched lines between their neighbours."""
    if not any(m):
        n = len(m)
        hh = (bx[3] - bx[1]) / max(1, n)
        return [[bx[0], bx[1] + i * hh, bx[2], bx[1] + (i + 1) * hh] for i in range(n)]
    out = list(m)
    for i, b in enumerate(out):
        if b is None:
            top = next((out[j][3] for j in range(i - 1, -1, -1) if out[j]), bx[1])
            bot = next((m[j][1] for j in range(i + 1, len(m)) if m[j]), bx[3])
            if bot - top < 8:
                bot = top + 24
            out[i] = [bx[0], top, bx[2], bot]
    return out


def build_elements(sl, g, plines):
    def emu_box(b):
        x, y, w, h = b
        return [g['ox'] + x * g['kx'], g['oy'] + y * g['ky'],
                g['ox'] + (x + w) * g['kx'], g['oy'] + (y + h) * g['ky']]

    def clip(b):
        return [max(g['ox'], b[0]), max(g['oy'], b[1]),
                min(g['ox'] + g['sw'], b[2]), min(g['oy'] + g['sh'], b[3])]

    els = []
    for s in sl['shapes']:
        bx = emu_box(s['box'])
        if bx[2] - bx[0] < 6 or bx[3] - bx[1] < 6:
            continue
        extra = (bx[3] - bx[1]) * 0.3 + 12
        cand = [ln for ln in plines
                if bx[0] - 12 <= (ln['b'][0] + ln['b'][2]) / 2 <= bx[2] + 12
                and bx[1] - 12 <= (ln['b'][1] + ln['b'][3]) / 2 <= bx[3] + extra]
        cand.sort(key=lambda ln: (round(ln['b'][1] / 4), ln['b'][0]))
        if s['kind'] == 'table' and s['rows']:
            m = match_units([r['text'] for r in s['rows']], cand)
            for r, mb in zip(s['rows'], m):
                if not r['text']:
                    continue
                y0 = g['oy'] + (s['box'][1] + r['y']) * g['ky']
                gb = [bx[0], y0, bx[2], y0 + r['h'] * g['ky']]
                # row geometry from the PPTX as long as the rendered text fits into it
                if mb is not None and not (mb[1] >= gb[1] - 4 and mb[3] <= gb[3] + 4):
                    gb = [bx[0], mb[1] - 6, bx[2], mb[3] + 6]
                els.append({'kind': 'row', 'text': r['text'], 'box': gb})
        elif s['pars'] and s.get('auto'):
            # shape with text (box in a diagram): highlight the whole shape
            els.append({'kind': 'text', 'text': ' '.join(p['text'] for p in s['pars']), 'box': bx, 'level': 0})
        elif s['pars']:
            texts = [p['text'] for p in s['pars']]
            if s['title'] or len(texts) == 1:
                mb = match_units([' '.join(texts)], cand)[0]
                els.append({'kind': 'title' if s['title'] else 'text', 'text': ' '.join(texts),
                             'box': mb or bx, 'level': 0})
            else:
                m = fill_gaps(match_units(texts, cand), bx)
                for p, mb in zip(s['pars'], m):
                    els.append({'kind': 'par', 'text': p['text'], 'box': mb, 'level': p['level']})
        elif s['kind'] in ('picture', 'chart', 'graphic', 'group', 'table'):
            els.append({'kind': s['kind'], 'text': (s['descr'] or s['name'])[:300], 'box': bx})
    out = []
    for e in els:
        e['box'] = [round(v, 1) for v in clip(e['box'])]
        if e['box'][2] - e['box'][0] >= 4 and e['box'][3] - e['box'][1] >= 4:
            out.append(e)
    out.sort(key=lambda e: (int((e['box'][1] - g['oy']) // 40), e['box'][0]))
    for i, e in enumerate(out, 1):
        e['n'] = i
    return out


_FONT = None


def font():
    global _FONT
    if _FONT is None:
        try:
            _FONT = subprocess.run(['fc-match', '-f', '%{file}', 'DejaVu Sans:bold'],
                                   capture_output=True, text=True).stdout.strip()
        except Exception:
            _FONT = ''
    return _FONT


def som_png(png, els, g, out):
    """Slide with numbered element boxes (debug + vision matching)."""
    f = [f"pad={W}:{H}:{g['ox']}:{g['oy']}:color={BG}"]
    for e in els:
        x0, y0, x1, y1 = [int(v) for v in e['box']]
        f.append(f'drawbox=x={x0}:y={y0}:w={max(2, x1 - x0)}:h={max(2, y1 - y0)}:color=0x1E88E5@0.9:t=3')
        if font():
            f.append(f"drawtext=fontfile='{font()}':text='{e['n']}':x={x0 + 4}:y={y0 + 4}:fontsize=28:"
                     f"fontcolor=white:box=1:boxcolor=0x1E88E5@0.9:boxborderw=5")
    run(['ffmpeg', '-y', '-v', 'error', '-i', png, '-vf', ','.join(f), '-frames:v', '1', out])


# ---------------------------------------------------------------- sentences + markers

ABBR = set(('z b d h u a o g e i s v ca bzw vgl usw etc evtl ggf inkl max min nr abb fig eq bspw bsp '
            'dr prof vs al sog jh mio mrd tab kap uvm ff mr mrs ms st no resp approx').split())
MRK = re.compile(r'\[\[(.*?)\]\]')


def split_sentences(text):
    prot = []

    def keep(m):
        prot.append(m.group(0))
        return f'\x00{len(prot) - 1}\x00'
    text = MRK.sub(keep, text)
    res = []
    for para in re.split(r'\n+', text):
        para = re.sub(r'\s+', ' ', para).strip()
        if not para:
            continue
        buf = ''
        for tok in re.split(r'(?<=[.!?…])\s+', para):
            buf = f'{buf} {tok}' if buf else tok
            m = re.search(r'(\w+)\.["“”»«\')\]]*$', buf)
            if m:
                orig = m.group(1)
                last = orig.lower()
                if len(orig) == 1 and orig.isupper():
                    # "z. B." / "o. Ä." = abbreviation, "3,7 V." at the end of a sentence = unit
                    if re.search(r'\b[a-zäöü]\.\s?\w\.$', buf):
                        continue
                elif last in ABBR or (last.isdigit() and len(last) <= 2) or len(last) == 1:
                    continue
            res.append(buf)
            buf = ''
        if buf:
            res.append(buf)
    merged = []
    for s in res:
        if merged and len(MRK.sub('', merged[-1])) < 25:
            merged[-1] += ' ' + s
        else:
            merged.append(s)
    return [re.sub(r'\x00(\d+)\x00', lambda m: prot[int(m.group(1))], s) for s in merged]


def apply_markers(sents, els):
    """-> [(text, forced)]; forced: None = auto, 0 = nothing, n = element n."""
    out, cur = [], None
    for s in sents:
        for m in MRK.finditer(s):
            arg = m.group(1).strip()
            if arg.lower() in ('-', '0', 'none', 'off', 'aus'):
                cur = 0
            elif arg.lower() == 'auto':
                cur = None
            elif re.fullmatch(r'#\d+', arg):
                cur = int(arg[1:]) if int(arg[1:]) <= len(els) else cur
            else:
                na = norm(arg)
                pri = {'title': 3, 'group': 2, 'picture': 1, 'chart': 1, 'graphic': 1, 'table': 1}
                hits = sorted((e for e in els if na and na in norm(e['text'])),
                              key=lambda e: (not norm(e['text']).startswith(na), pri.get(e['kind'], 0),
                                             len(e['text'])))
                if hits:
                    cur = hits[0]['n']
                else:
                    log(f'   marker [[{arg}]] matches no element')
        clean = re.sub(r'\s+', ' ', MRK.sub('', s)).strip()
        if clean:
            out.append((clean, cur))
    return out


EXPAND = [(r'\bz\.\s?B\.', 'zum Beispiel'), (r'\bd\.\s?h\.', 'das heißt'), (r'\bu\.\s?a\.', 'unter anderem'),
          (r'\bbzw\.', 'beziehungsweise'), (r'\busw\.', 'und so weiter'), (r'\bca\.', 'circa'),
          (r'\bvgl\.', 'vergleiche'), (r'\bggf\.', 'gegebenenfalls'), (r'\bevtl\.', 'eventuell'),
          (r'\binkl\.', 'inklusive'), (r'\bAbb\.', 'Abbildung'), (r'\bNr\.', 'Nummer')]


def tts_text(s):
    if E('TTS_EXPAND', '1') == '1':
        for a, b in EXPAND:
            s = re.sub(a, b, s)
    return s


# ---------------------------------------------------------------- sentence -> element matching

SCHEMA = {'type': 'object', 'required': ['map'], 'properties': {'map': {'type': 'array', 'items': {
    'type': 'object', 'required': ['s', 'e'],
    'properties': {'s': {'type': 'integer'}, 'e': {'type': 'integer'}}}}}}
KIND_LABEL = {'title': 'title', 'text': 'text', 'par': 'bullet', 'row': 'table row', 'picture': 'picture',
              'chart': 'chart', 'graphic': 'graphic', 'group': 'group', 'table': 'table'}
LLM_MODEL = None
RF_OK = True


def llm_url():
    return E('LLM_URL', 'http://127.0.0.1:8000/v1').rstrip('/')


def http_json(url, body=None, timeout=300):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data)
    if data:
        req.add_header('content-type', 'application/json')
    if E('LLM_API_KEY'):
        req.add_header('authorization', f"Bearer {E('LLM_API_KEY')}")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def llm_up():
    try:
        http_json(llm_url() + '/models', timeout=3)
        return True
    except Exception:
        return False


def llm_ready():
    global LLM_MODEL
    try:
        r = http_json(llm_url() + '/models', timeout=5)
        LLM_MODEL = E('LLM_MODEL') or r['data'][0]['id']
        log(f'   LLM: {LLM_MODEL} @ {llm_url()}')
        return True
    except Exception as ex:
        log(f'   LLM not reachable ({ex})')
        return False


def el_desc(e, g):
    cx = (e['box'][0] + e['box'][2]) / 2 - g['ox']
    cy = (e['box'][1] + e['box'][3]) / 2 - g['oy']
    pos = ['top', 'middle', 'bottom'][min(2, int(3 * cy / g['sh']))] + '-' + \
          ['left', 'center', 'right'][min(2, int(3 * cx / g['sw']))]
    lvl = f", level {e['level'] + 1}" if e.get('level') else ''
    return f"{e['n']} [{KIND_LABEL.get(e['kind'], e['kind'])}{lvl}, {pos}] {e['text'][:220]}"


def llm_map(no, els, sents, g, som=None):
    sysmsg = ('You synchronize lecture slides with the speaker text. For every sentence, choose the slide '
              'element a presenter would point at with a laser pointer while saying that sentence. '
              'e=0 means: point at nothing (greeting, transition, general remark). Choose the slide title only '
              'if the sentence explicitly refers to exactly that title. Sentences that elaborate on a point '
              'keep its element. The slides and the speaker text may be in any language. Answer with JSON only.')
    user = (f'Slide {no}. Elements (number [type, position] content):\n'
            + '\n'.join(el_desc(e, g) for e in els)
            + '\n\nSentences:\n' + '\n'.join(f'{i + 1}: {s}' for i, s in enumerate(sents))
            + '\n\nAnswer: {"map":[{"s":1,"e":0}, ...]} with exactly one entry per sentence.')
    content = user
    if som:
        b64 = base64.b64encode(Path(som).read_bytes()).decode()
        content = [{'type': 'text', 'text': user + '\nThe blue numbers in the image are the element numbers.'},
                   {'type': 'image_url', 'image_url': {'url': f'data:image/png;base64,{b64}'}}]
    global RF_OK
    body = {'model': LLM_MODEL, 'temperature': 0, 'max_tokens': 4096,
            'messages': [{'role': 'system', 'content': sysmsg}, {'role': 'user', 'content': content}]}
    if RF_OK:
        body['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'map', 'schema': SCHEMA}}
    if E('LLM_NOTHINK', '1') == '1':
        body['chat_template_kwargs'] = {'enable_thinking': False}
    for attempt in range(2):
        try:
            r = http_json(llm_url() + '/chat/completions', body)
            txt = r['choices'][0]['message'].get('content') or ''
            data = json.loads(re.search(r'\{.*\}', txt, re.S).group(0))
            res = {int(x['s']): int(x['e']) for x in data.get('map', [])}
            return [v if 0 <= v <= len(els) else 0 for v in (res.get(i + 1, 0) for i in range(len(sents)))]
        except urllib.error.HTTPError as ex:
            if ex.code in (400, 422) and 'response_format' in body:
                log('   LLM server without json_schema support -> free-form JSON')
                RF_OK = False
                body.pop('response_format')
                continue
            log(f'   LLM HTTP {ex.code}, slide {no}: {ex.read()[:200]!r}')
        except Exception as ex:
            log(f'   unusable LLM answer, slide {no}: {ex}')
        body.pop('response_format', None)
    return None


STOP = set(('der die das und oder ein eine einer eines einem einen den dem des ist sind wird werden wurde wurden '
            'mit von zu zur zum im in am an auf fuer für bei aus als auch nicht noch nur hier wir sie es er man dass '
            'wie was wenn dann also sehr mehr diese dieser dieses diesen diesem sich sowie über ueber unter durch '
            'kann können muss müssen hat haben sehen sieht zeigt folie heute jetzt nun etwa rund ihnen '
            'the and or of to in on for with is are this that these those we you it as by from be at can see here '
            'now').split())
CUES = {'picture': ('bild', 'abbildung', 'foto', 'grafik', 'schema', 'skizze', 'image', 'picture', 'figure'),
        'chart': ('diagramm', 'kurve', 'plot', 'chart', 'graph', 'verlauf'),
        'graphic': ('grafik', 'schema', 'diagramm', 'darstellung'),
        'table': ('tabelle', 'table'), 'row': ('tabelle', 'table')}


def keys(s):
    out = set()
    for w in re.findall(r'\d+(?:[.,]\d+)?|[^\W\d_]+', s.lower()):
        if w[0].isdigit():
            if len(w) >= 2:
                out.add(w.replace(',', '.'))
        elif len(w) >= 3 and w not in STOP:
            out.add(w[:6])
    return out


def lex_map(els, sents):
    ek = [keys(e['text']) for e in els]
    df = {}
    for ks in ek:
        for k in ks:
            df[k] = df.get(k, 0) + 1
    n, res, prev = len(els), [], 0
    for s in sents:
        sk, sl = keys(s), s.lower()
        best, bs = 0, 0.0
        for e, ks in zip(els, ek):
            if e['kind'] == 'title':
                continue
            sc = sum(math.log(1 + n / df[k]) for k in sk & ks)
            if any(c in sl for c in CUES.get(e['kind'], ())):
                sc += 1.0
            if sc > bs:
                best, bs = e['n'], sc
        if bs < 0.9:
            best = prev if E('STICKY', '1') == '1' else 0
        res.append(best)
        prev = best
    return res


# ---------------------------------------------------------------- TTS

def mp_pack(o):
    """Minimal msgpack encoder (fish-speech /v1/tts expects msgpack)."""
    if o is None:
        return b'\xc0'
    if o is True:
        return b'\xc3'
    if o is False:
        return b'\xc2'
    if isinstance(o, int):
        if 0 <= o < 128:
            return bytes([o])
        if -32 <= o < 0:
            return struct.pack('b', o)
        for lo, hi, code, fmt in ((0, 2**8, 0xcc, '>B'), (0, 2**16, 0xcd, '>H'), (0, 2**32, 0xce, '>I'),
                                  (0, 2**64, 0xcf, '>Q'), (-2**7, 2**7, 0xd0, '>b'), (-2**15, 2**15, 0xd1, '>h'),
                                  (-2**31, 2**31, 0xd2, '>i')):
            if lo <= o < hi:
                return bytes([code]) + struct.pack(fmt, o)
        return b'\xd3' + struct.pack('>q', o)
    if isinstance(o, float):
        return b'\xcb' + struct.pack('>d', o)
    if isinstance(o, str):
        b, n = o.encode(), len(o.encode())
        if n < 32:
            return bytes([0xa0 | n]) + b
        return (b'\xd9' + struct.pack('>B', n) if n < 2**8 else
                b'\xda' + struct.pack('>H', n) if n < 2**16 else b'\xdb' + struct.pack('>I', n)) + b
    if isinstance(o, (bytes, bytearray)):
        n = len(o)
        return (b'\xc4' + struct.pack('>B', n) if n < 2**8 else
                b'\xc5' + struct.pack('>H', n) if n < 2**16 else b'\xc6' + struct.pack('>I', n)) + bytes(o)
    if isinstance(o, (list, tuple)):
        n = len(o)
        hd = bytes([0x90 | n]) if n < 16 else (b'\xdc' + struct.pack('>H', n) if n < 2**16 else
                                               b'\xdd' + struct.pack('>I', n))
        return hd + b''.join(mp_pack(x) for x in o)
    if isinstance(o, dict):
        n = len(o)
        hd = bytes([0x80 | n]) if n < 16 else (b'\xde' + struct.pack('>H', n) if n < 2**16 else
                                               b'\xdf' + struct.pack('>I', n))
        return hd + b''.join(mp_pack(k) + mp_pack(v) for k, v in o.items())
    raise TypeError(f'msgpack: {type(o)}')


_REFS = None


def tts_refs():
    """Send the voice sample inline: no registration on the server needed."""
    global _REFS
    if _REFS is None:
        _REFS = []
        if E('TTS_REF_WAV'):
            wav = Path(E('TTS_REF_WAV'))
            txt = E('TTS_REF_TEXT')
            for ext in ('.txt', '.lab'):
                if not txt and wav.with_suffix(ext).exists():
                    txt = wav.with_suffix(ext).read_text(encoding='utf-8').strip()
            if not txt:
                die(f'transcript of the voice sample missing: TTS_REF_TEXT or {wav.with_suffix(".txt")}')
            _REFS = [{'audio': wav.read_bytes(), 'text': txt}]
    return _REFS


def tts_url():
    return E('TTS_URL', 'http://127.0.0.1:8090/v1/tts')


def tts_fish(text, out):
    body = {'text': text, 'references': tts_refs(), 'reference_id': E('TTS_REF_ID') or None, 'format': 'wav',
            'streaming': False, 'use_memory_cache': 'on'}
    if E('TTS_SEED', '42'):
        body['seed'] = int(E('TTS_SEED', '42'))
    for k, ek, conv in (('temperature', 'TTS_TEMP', float), ('top_p', 'TTS_TOP_P', float),
                        ('max_new_tokens', 'TTS_MAX_TOKENS', int)):
        if E(ek):
            body[k] = conv(E(ek))
    url = tts_url()
    req = urllib.request.Request(url + ('&' if '?' in url else '?') + 'format=msgpack', data=mp_pack(body))
    req.add_header('content-type', 'application/msgpack')
    req.add_header('authorization', f"Bearer {E('TTS_API_KEY', 'YOUR_API_KEY')}")
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            data = r.read()
    except urllib.error.HTTPError as ex:
        die(f'TTS HTTP {ex.code}: {ex.read()[:400]!r}')
    except urllib.error.URLError as ex:
        die(f'TTS server not reachable ({url}): {ex}')
    if data[:4] != b'RIFF':
        die(f'TTS returned no WAV: {data[:200]!r}')
    out.write_bytes(data)


def tts_one(text, out):
    mode = E('TTS', 'fish')
    raw = out.with_suffix('.raw.wav')
    t = tts_text(text)
    if mode == 'fish':
        tts_fish(t, raw)
    elif mode == 'cmd':
        if not E('TTS_CMD'):
            die('TTS=cmd needs TTS_CMD')
        p = subprocess.run(E('TTS_CMD').replace('{out}', str(raw)), shell=True, input=t, text=True,
                           capture_output=True)
        if p.returncode or not raw.exists():
            die(f'TTS_CMD failed: {p.stderr[-800:]}')
    elif mode == 'dummy':
        dur = max(0.8, len(t) / 14.0)
        run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
             f'sine=frequency=220:sample_rate={SR}:duration={dur:.2f}', '-af', 'volume=0.05', raw])
    else:
        die(f'unknown TTS={mode}')
    af = []
    if E('TTS_TRIM', '1') == '1':
        sr = 'silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05'
        af = ['-af', f'{sr},areverse,{sr},areverse']
    run(['ffmpeg', '-y', '-v', 'error', '-i', raw, *af, '-ac', '1', '-ar', SR, '-sample_fmt', 's16', out])
    raw.unlink()


def synth_all(texts, work):
    d = work / 'tts'
    d.mkdir(exist_ok=True)
    mode = E('TTS', 'fish')
    ref = E('TTS_REF_WAV') if mode == 'fish' else ''
    if ref and not Path(ref).is_file():
        die(f'voice sample not found: {ref} (TTS_REF_WAV)')
    model = re.search(r'--llama-checkpoint-path\s+(\S+)', E('TTS_SERVER'))
    tag = hsh(mode, E('TTS_REF_ID'), fhash(ref) if ref else '', E('TTS_REF_TEXT'), E('TTS_SEED', '42'),
              E('TTS_TEMP'), E('TTS_TOP_P'), E('TTS_TRIM', '1'), E('TTS_EXPAND', '1'),
              model.group(1) if model else '', E('TTS_CMD') if mode == 'cmd' else '')
    paths, todo = {}, []
    for t in dict.fromkeys(texts):
        p = d / f'{hsh(tag, t)}.wav'
        paths[t] = p
        if not p.exists():
            todo.append((t, p))
    if todo:
        log(f'   {len(todo)} sentences to synthesize ({len(paths) - len(todo)} cached)')
        done = [0]

        def job(tp):
            tts_one(*tp)
            done[0] += 1
            if done[0] % 10 == 0 or done[0] == len(todo):
                log(f'   TTS {done[0]}/{len(todo)}')
        srv = E('TTS_SERVER') if mode == 'fish' else ''
        with managed('TTS', srv, E('TTS_SERVER_CWD'), lambda: tcp_up(tts_url()), work):
            with ThreadPoolExecutor(int(E('TTS_JOBS', '1'))) as ex:
                list(ex.map(job, todo))
    return paths


def pcm(p):
    with wave.open(str(p)) as w:
        if w.getframerate() != SR or w.getnchannels() != 1 or w.getsampwidth() != 2:
            die(f'unexpected WAV format: {p}')
        return w.readframes(w.getnframes())


def silence(sec):
    return b'\x00\x00' * int(round(sec * SR))


# ---------------------------------------------------------------- Video

def pick_venc():
    v = E('VENC', 'auto')
    if v != 'auto':
        return v
    p = subprocess.run(['ffmpeg', '-hide_banner', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=256x256:d=0.2',
                        '-c:v', 'h264_nvenc', '-f', 'null', '-'], capture_output=True)
    return 'h264_nvenc' if p.returncode == 0 else 'libx264'


def venc_args(v):
    if v == 'h264_nvenc':
        a = ['-c:v', 'h264_nvenc', '-preset', 'p5', '-rc', 'vbr', '-cq', E('CQ', '23'), '-b:v', '0']
    else:
        a = ['-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'stillimage', '-crf', E('CRF', '20')]
    return a + ['-pix_fmt', 'yuv420p', '-r', str(FPS), '-g', str(FPS * 2)]


DOT = int(E('DOT_SIZE', '44'))


def make_dot(work):
    p = work / f'dot_{DOT}.png'
    if not p.exists():
        c, d = DOT / 2, f'hypot(X-{DOT / 2},Y-{DOT / 2})'
        core, outer, fade = DOT * 0.18, DOT * 0.48, DOT * 0.11
        run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', f'color=c=black@0:s={DOT}x{DOT},format=rgba',
             '-vf', f"geq=r='255':g='235*clip(({core}-{d})/{core},0,1)':b='235*clip(({core}-{d})/{core},0,1)':"
                    f"a='255*clip(({outer}-{d})/{fade},0,1)'",
             '-frames:v', '1', p])
    return p


def anchor(seg):
    x0, y0, x1, y1 = seg[2]
    if seg[3] in ('par', 'text', 'title', 'row'):
        return max(4, x0 - 8 - DOT / 2), (y0 + y1) / 2 - DOT / 2
    return (x0 + x1) / 2 - DOT / 2, (y0 + y1) / 2 - DOT / 2


def dot_cmds(segs):
    mv = float(E('DOT_MOVE', '0.35'))
    ev = [(0.0, -200, -200)]
    cur, prev_end = None, 0.0
    for i, sg in enumerate(segs):
        tx, ty = anchor(sg)
        if cur is None:
            ev.append((sg[0], tx, ty))
        else:
            ts = max(prev_end - 0.05, sg[0] - mv)
            n = max(1, int(round((sg[0] - ts) * FPS)))
            for f in range(1, n + 1):
                a = f / n
                e = a * a * (3 - 2 * a)
                ev.append((ts + f / FPS, cur[0] + (tx - cur[0]) * e, cur[1] + (ty - cur[1]) * e))
        cur, prev_end = (tx, ty), sg[1]
        nxt = segs[i + 1][0] if i + 1 < len(segs) else None
        if nxt is None or nxt - sg[1] > 1.0:
            ev.append((sg[1], -200, -200))
            cur = None
    ev.sort(key=lambda x: x[0])
    return ''.join(f'{t:.4f} overlay@p x {x:.1f}, overlay@p y {y:.1f};\n' for t, x, y in ev)


def render_clip(job):
    png, segs, nframes, out, g, venc, dot = job
    if out.exists():
        return out
    style = E('STYLE', 'box')
    pad, col, fill = int(E('HL_PAD', '10')), E('HL_COLOR', '0xE53935'), E('HL_FILL', '0xFFEB3B@0.22')
    thick = E('HL_T', '5')
    f = [f"[0:v]pad={W}:{H}:{g['ox']}:{g['oy']}:color={BG},format=yuv444p"]
    for t0, t1, (x0, y0, x1, y1), _ in segs:
        x, y = max(0, int(x0) - pad), max(0, int(y0) - pad)
        w, h = min(W, int(x1) + pad) - x, min(H, int(y1) + pad) - y
        en = f"enable='between(t,{t0:.3f},{t1:.3f})'"
        if style in ('box', 'both'):
            if fill:
                f.append(f'drawbox=x={x}:y={y}:w={w}:h={h}:color={fill}:t=fill:{en}')
            f.append(f'drawbox=x={x}:y={y}:w={w}:h={h}:color={col}:t={thick}:{en}')
        elif style == 'spot':
            a = E('SPOT_A', '0.45')
            for rx, ry, rw, rh in ((0, 0, W, y), (0, y + h, W, H - y - h), (0, y, x, h), (x + w, y, W - x - w, h)):
                if rw > 0 and rh > 0:
                    f.append(f'drawbox=x={rx}:y={ry}:w={rw}:h={rh}:color=black@{a}:t=fill:{en}')
            f.append(f'drawbox=x={x}:y={y}:w={w}:h={h}:color={col}:t=3:{en}')
    ins = ['-loop', '1', '-framerate', FPS, '-i', png]
    if style in ('dot', 'both'):
        cmdf = out.with_suffix('.cmd')
        cmdf.write_text(dot_cmds(segs))
        ins += ['-loop', '1', '-framerate', FPS, '-i', dot]
        graph = (','.join(f) + f",sendcmd=f='{cmdf.name}'[bg];"
                 f'[bg][1:v]overlay@p=x=-200:y=-200:format=yuv444,format=yuv420p[v]')
    else:
        graph = ','.join(f) + ',format=yuv420p[v]'
    tmp = out.with_name(out.stem + '.tmp.mp4')
    run(['ffmpeg', '-y', '-v', 'error', *ins, '-filter_complex', graph, '-map', '[v]', '-frames:v', nframes,
         *venc_args(venc), '-an', tmp.name], cwd=out.parent)
    tmp.rename(out)
    return out


def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'


def write_srt(cues, path):
    out, n = [], 0
    for t0, t1, text in cues:
        parts, cur = [], ''
        for w in text.split():
            if cur and len(cur) + len(w) > 84:
                parts.append(cur)
                cur = w
            else:
                cur = f'{cur} {w}'.strip()
        parts.append(cur)
        tot = sum(len(p) for p in parts)
        t = t0
        for p in parts:
            dt = (t1 - t0) * len(p) / tot
            n += 1
            lines = p if len(p) <= 42 else p[:p.rfind(' ', 0, 43)] + '\n' + p[p.rfind(' ', 0, 43) + 1:] \
                if p.rfind(' ', 0, 43) > 0 else p
            out.append(f'{n}\n{srt_time(t)} --> {srt_time(t + dt)}\n{lines}\n')
            t += dt
    path.write_text('\n'.join(out), encoding='utf-8')


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description='digilector - End the silence of the slides. '
                                             'PPTX + speaker notes -> narrated video with highlighting')
    ap.add_argument('pptx', help='PowerPoint deck (.pptx)')
    ap.add_argument('-o', '--out', help='output video (default: <deck>.mp4)')
    ap.add_argument('--pdf', help='PDF export of the deck (instead of LibreOffice rendering)')
    ap.add_argument('--notes', help='speaker text file instead of slide notes')
    a = ap.parse_args()
    pptx = Path(a.pptx).resolve()
    out = Path(a.out).resolve() if a.out else pptx.with_suffix('.mp4')
    work = Path(E('WORK', str(out.parent / (out.stem + '_digilector')))).resolve()
    work.mkdir(parents=True, exist_ok=True)
    stop = E('STOP_AFTER')

    log('1/6 reading PPTX')
    deck = extract_pptx(pptx)
    if a.notes:
        nf = read_notes_file(a.notes)
        for s in deck['slides']:
            s['notes'] = nf.get(s['idx'], '')
    (work / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False, indent=1))
    if stop == 'extract':
        return

    log('2/6 rendering + geometry')
    pdf = Path(a.pdf).resolve() if a.pdf else pptx_to_pdf(pptx, work)
    pages = pdf_pages(pdf, work)
    slides = deck['slides']
    vis = [s for s in slides if not s['hidden']]
    if len(pages) == len(slides):
        pairs = [(s, i) for i, s in enumerate(slides) if not s['hidden']]
    elif len(pages) == len(vis):
        pairs = list(zip(vis, range(len(vis))))
    else:
        log(f'   WARNING: {len(pages)} PDF pages, {len(slides)} slides ({len(vis)} visible) - pairing in order')
        pairs = list(zip(vis, range(min(len(vis), len(pages)))))
    pw, ph = pages[0]['w'], pages[0]['h']
    s = min(W / pw, H / ph)
    sw, sh = int(pw * s) // 2 * 2, int(ph * s) // 2 * 2
    if abs(pw / ph - W / H) < 0.005:          # 16:9 slide on 16:9 video: avoid rounding border
        sw, sh = W, H
    g = {'sw': sw, 'sh': sh, 'ox': (W - sw) // 2, 'oy': (H - sh) // 2,
         'kx': sw / deck['w'], 'ky': sh / deck['h'], 'px': sw / pw, 'py': sh / ph}
    pngs = render_pngs(pdf, work, sw, sh)
    dbg = work / 'debug'
    want_som = E('DEBUG', '0') == '1' or E('LLM_VISION', '0') == '1'
    if want_som:
        dbg.mkdir(exist_ok=True)
    items = []
    for sl, pi in pairs:
        plines = [{'b': [g['ox'] + ln['b'][0] * g['px'], g['oy'] + ln['b'][1] * g['py'],
                         g['ox'] + ln['b'][2] * g['px'], g['oy'] + ln['b'][3] * g['py']],
                   'n': norm(ln['raw'])} for ln in pages[pi]['lines']]
        els = build_elements(sl, g, plines)
        som = None
        if want_som:
            som = dbg / f"s{sl['idx']:03d}.png"
            som_png(pngs[pi], els, g, som)
        sents = apply_markers(split_sentences(sl['notes']), els)
        items.append({'idx': sl['idx'], 'png': pngs[pi], 'els': els, 'sents': sents, 'som': som})
    (work / 'elements.json').write_text(json.dumps(
        [{'slide': it['idx'], 'elements': it['els'], 'sentences': it['sents']} for it in items],
        ensure_ascii=False, indent=1, default=str))

    log('3/6 matching sentences -> elements')
    mode = E('MAP', 'auto')
    mcache = work / 'map_cache'
    mcache.mkdir(exist_ok=True)
    stats = {'llm': 0, 'lexical': 0, 'marker': 0}
    srv = E('LLM_SERVER')
    use_llm = mode in ('auto', 'llm') and local_ok(llm_url(), 'LLM', fatal=mode == 'llm')
    up = use_llm and llm_up()
    if use_llm and not up and not srv:
        if mode == 'llm':
            die(f'MAP=llm, but no LLM at {llm_url()} and no LLM_SERVER set')
        log(f'   no LLM at {llm_url()} -> keyword matching')
        use_llm = False
    if up and not srv:
        llm_ready()
    tag = E('LLM_MODEL') or (hsh(srv) if srv else LLM_MODEL)
    todo = [it for it in items if it['sents'] and it['els'] and mode != 'none']
    llm_res = {}

    def ckey(it):
        return mcache / (hsh(tag, E('LLM_VISION', '0'), json.dumps([el_desc(e, g) for e in it['els']]),
                             [t for t, _ in it['sents']]) + '.json')
    if use_llm:
        for it in todo:
            if ckey(it).exists():
                llm_res[it['idx']] = json.loads(ckey(it).read_text())
        miss = [it for it in todo if it['idx'] not in llm_res]
        if miss:
            with managed('LLM', srv, E('LLM_SERVER_CWD'), llm_up, work):
                if LLM_MODEL or llm_ready():
                    for it in miss:
                        r = llm_map(it['idx'], it['els'], [t for t, _ in it['sents']], g,
                                    it['som'] if E('LLM_VISION') == '1' else None)
                        if r is not None:
                            ckey(it).write_text(json.dumps(r))
                            llm_res[it['idx']] = r
    for it in items:
        texts = [t for t, _ in it['sents']]
        forced = [f for _, f in it['sents']]
        auto = [0] * len(texts)
        if it['idx'] in {t['idx'] for t in todo}:
            if it['idx'] in llm_res:
                auto = llm_res[it['idx']]
                stats['llm'] += 1
            else:
                auto = lex_map(it['els'], texts)
                stats['lexical'] += 1
        if any(f is not None for f in forced):
            stats['marker'] += 1
        it['map'] = [f if f is not None else a_ for f, a_ in zip(forced, auto)]
    log(f"   slides via LLM: {stats['llm']}, via keywords: {stats['lexical']}, with markers: {stats['marker']}")

    def write_tsv(with_times):
        rows = ['slide\tsentence\tt_start\tt_end\telement\tkind\telement_text\tsentence_text']
        for it in items:
            for j, ((t, _), e) in enumerate(zip(it['sents'], it['map'])):
                el = it['els'][e - 1] if e else None
                ts = it['times'][j] if with_times else ('', '')
                rows.append('\t'.join(map(str, [it['idx'], j + 1, *[f'{x:.2f}' if x != '' else '' for x in ts],
                                                e, el['kind'] if el else '-',
                                                (el['text'][:60] if el else '').replace('\t', ' '), t[:120]])))
        (work / 'mapping.tsv').write_text('\n'.join(rows) + '\n', encoding='utf-8')
    write_tsv(False)
    if stop == 'map':
        log(f"   mapping: {work / 'mapping.tsv'}")
        return

    log('4/6 TTS')
    if E('TTS', 'fish') == 'fish':
        local_ok(tts_url(), 'TTS')
    paths = synth_all([t for it in items for t, _ in it['sents']], work)
    ps, pe, pz = float(E('PAUSE_START', '0.5')), float(E('PAUSE_SENT', '0.35')), float(E('PAUSE_END', '0.8'))
    narration, cues, gt = [], [], 0.0
    lead, hold = float(E('HL_LEAD', '0.15')), float(E('HL_HOLD', '0.3'))
    for it in items:
        if it['sents']:
            buf, t, times = [silence(ps)], ps, []
            for j, (txt, _) in enumerate(it['sents']):
                a_ = pcm(paths[txt])
                d = len(a_) / 2 / SR
                times.append((t, t + d))
                cues.append((gt + t, gt + t + d, txt))
                buf += [a_, silence(pz if j == len(it['sents']) - 1 else pe)]
                t += d + (pz if j == len(it['sents']) - 1 else pe)
            audio = b''.join(buf)
        else:
            audio, times = silence(float(E('EMPTY_DUR', '3.0'))), []
        n = -(-len(audio) // 2 // SPF)
        audio += b'\x00\x00' * (n * SPF - len(audio) // 2)
        it['nframes'], it['times'], it['dur'] = n, times, n / FPS
        narration.append(audio)
        gt += it['dur']
        segs, prev = [], 0
        for (t0, t1), e in zip(times, it['map']):
            if e and e == prev and segs:
                segs[-1][1] = t1
            elif e:
                segs.append([t0, t1, e])
            prev = e
        it['segs'] = []
        for k, (t0, t1, e) in enumerate(segs):
            st = max(0.0, t0 - lead)
            nx = segs[k + 1][0] - lead if k + 1 < len(segs) else it['dur']
            el = it['els'][e - 1]
            it['segs'].append([round(st, 3), round(min(t1 + hold, nx, it['dur']), 3),
                               [int(v) for v in el['box']], el['kind']])
    write_tsv(True)
    raw = work / 'narration_raw.wav'
    with wave.open(str(raw), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        for a_ in narration:
            w.writeframes(a_)
    total = sum(len(a_) for a_ in narration) // 2
    narr = work / 'narration.wav'
    if E('LOUDNORM', '1') == '1':
        run(['ffmpeg', '-y', '-v', 'error', '-i', raw, '-af',
             f'loudnorm=I=-16:TP=-1.5:LRA=11,aresample={SR},apad=whole_len={total},atrim=end_sample={total}',
             '-ac', '1', '-ar', SR, '-sample_fmt', 's16', narr])
    else:
        shutil.copy(raw, narr)
    srt = work / 'subs.srt'
    write_srt(cues, srt)
    if stop == 'tts':
        return

    log('5/6 rendering slide clips')
    venc = pick_venc()
    dot = make_dot(work)
    cdir = work / 'clips'
    cdir.mkdir(exist_ok=True)
    jobs = []
    for it in items:
        key = hsh(fhash(it['png']), json.dumps(it['segs']), it['nframes'], W, H, FPS, venc, BG,
                  *[E(k) for k in ('STYLE', 'HL_PAD', 'HL_COLOR', 'HL_FILL', 'HL_T', 'SPOT_A', 'DOT_MOVE',
                                   'DOT_SIZE', 'CQ', 'CRF')])
        jobs.append((it['png'], it['segs'], it['nframes'], cdir / f"s{it['idx']:03d}_{key}.mp4", g, venc, dot))
    with ThreadPoolExecutor(int(E('JOBS', '4'))) as ex:
        clips = list(ex.map(render_clip, jobs))
    keep = {c.stem for c in clips}
    for f in cdir.iterdir():
        if f.stem not in keep:
            f.unlink()
    log(f'   Encoder: {venc}')

    log('6/6 assembling video')
    lst = work / 'clips.txt'
    lst.write_text(''.join(f"file '{c}'\n" for c in clips))
    cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-i', narr]
    subs, graph, nin = E('SUBS', 'soft'), None, 2
    if E('AVATAR'):
        cmd += ['-i', Path(E('AVATAR')).resolve()]
        nin = 3
        m = 30
        pos = {'br': (f'W-w-{m}', f'H-h-{m}'), 'bl': (str(m), f'H-h-{m}'), 'tr': (f'W-w-{m}', str(m)),
               'tl': (str(m), str(m))}[E('AVATAR_POS', 'br')]
        graph = (f"[2:v]scale=-2:{E('AVATAR_H', '320')},setsar=1[av];"
                 f'[0:v][av]overlay=x={pos[0]}:y={pos[1]}:eof_action=pass')
    if subs == 'burn':
        sf = ("subtitles=filename=subs.srt:force_style='FontName=DejaVu Sans,FontSize=20,Outline=2,MarginV=30'")
        graph = f'{graph},{sf}' if graph else f'[0:v]{sf}'
    if E('AI_LABEL'):
        # visible note that the narration is AI-generated (for sharing the video)
        (work / 'ai_label.txt').write_text(E('AI_LABEL'), encoding='utf-8')
        fnt = f"fontfile='{font()}'" if font() else 'font=Sans'
        pos = E('AI_LABEL_POS') or ('tl' if subs == 'burn' else 'bl')
        x = 'w-tw-24' if pos.endswith('r') else '24'
        y = '24' if pos.startswith('t') else 'h-th-24'
        dt = (f"drawtext={fnt}:textfile=ai_label.txt:expansion=none:x={x}:y={y}:fontsize={E('AI_LABEL_SIZE', '22')}:"
              f'fontcolor=white@0.9:box=1:boxcolor=black@0.45:boxborderw=8')
        graph = f'{graph},{dt}' if graph else f'[0:v]{dt}'
    if subs == 'soft':
        cmd += ['-i', srt]
    if graph:
        cmd += ['-filter_complex', graph + '[v]', '-map', '[v]', *venc_args(venc)]
    else:
        cmd += ['-map', '0:v', '-c:v', 'copy']
    cmd += ['-map', '1:a', '-c:a', 'aac', '-b:a', '192k']
    if subs == 'soft':
        cmd += ['-map', f'{nin}:s', '-c:s', 'mov_text', '-metadata:s:s:0', f"language={E('SUB_LANG', 'ger')}"]
    # machine-readable note that the content is AI-generated
    cmd += ['-metadata', f"comment={E('AI_META', 'AI-generated narration and highlighting (digilector)')}"]
    cmd += ['-movflags', '+faststart', out]
    run(cmd, cwd=work)
    shutil.copy(srt, out.with_suffix('.srt'))
    nsent = sum(len(it['sents']) for it in items)
    nmark = sum(1 for it in items for e in it['map'] if e)
    log(f'done: {out}  ({gt / 60:.1f} min, {len(items)} slides, {nsent} sentences, {nmark} highlighted)')
    log(f"   check the mapping: {work / 'mapping.tsv'}" + (f", elements: {dbg}" if want_som else ''))


if __name__ == '__main__':
    main()
