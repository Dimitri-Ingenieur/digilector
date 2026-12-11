#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""digilector - End the silence of the slides.

Turns a PowerPoint deck plus speaker notes into a narrated lecture video: every slide is
shown while its notes are spoken (Drama 3 via audilekt, or any other TTS), and the element that
is currently being talked about is highlighted (box, spotlight or laser dot). Optionally a portrait
photo talks along in a corner (animated in ComfyUI). Runs fully local.

  digilector deck.pptx [-o deck.mp4] [--pdf export.pdf] [--notes notes.txt]
  ./digilector.sh --web    the same in the browser (digilector_web.py): upload, settings, download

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
  TTS_SERVER / LLM_SERVER / COMFY_SERVER   start command (run via bash, offline variables set)
  TTS_SERVER_CWD / LLM_SERVER_CWD / COMFY_SERVER_CWD   working directory   *_SERVER_KEEP=1  keep running
  SERVER_TIMEOUT (900 s)   logs: WORK/tts_server.log, WORK/llm_server.log, WORK/comfy_server.log
  If a service already answers at the URL, it is used and left alone (TTS: GET /health -> 200).
  audilekt is asked to unload its model (POST /api/backend/stop) before digilector starts an LLM,
  before ComfyUI animates the avatar and after the TTS stage (TTS_RELEASE).

Environment variables (default in brackets):
  WORK (<out>_digilector)  W (1920) H (1080) FPS (30) JOBS (4) BG (0xFFFFFF)
  TTS (speech): speech | cmd | dummy
    TTS_URL (http://127.0.0.1:8090/v1/audio/speech): speech API of audilekt (or of sgl-omni serve)
    TTS_VOICE: voice from audilekt's voices/ (empty: audilekt's first voice)
    TTS_REF_WAV: inline voice sample instead (transcript from TTS_REF_TEXT or a .txt/.lab next to it)
    TTS_TEMP  TTS_TOP_P  TTS_TOP_K  TTS_MAX_TOKENS (sent only if set)  TTS_API_KEY (Bearer token)
    TTS_JOBS (8, cmd/dummy: 1)  TTS_TIMEOUT (1500 s per sentence, the first one loads the model)
    TTS_RELEASE (1)  TTS_RETRY_WARNED (0, 1 = synthesize the sentences in WORK/tts_warnings.tsv again)
    TTS_TRIM (1)  TTS_EXPAND (1, expands German abbreviations such as "z. B.")
    TTS_CMD: shell command for TTS=cmd, text on stdin, {out} = target WAV
  MAP (auto): auto | llm | lexical | none     STICKY (1, lexical only)
    LLM_URL (http://127.0.0.1:8000/v1)  LLM_MODEL (first served model)  LLM_API_KEY
    LLM_VISION (0)  LLM_NOTHINK (1)
  STYLE (box): box | spot | dot | both | spotdot (spotlight and laser dot)
    HL_COLOR (0xE53935)  HL_FILL (0xFFEB3B@0.22, empty = off)  HL_T (5)  HL_PAD (10)
    SPOT_A (0.45)  HL_LEAD (0.15)  HL_HOLD (0.3)  DOT_SIZE (44)
    DOT_MOVE (0.35): shortest time of a move of the laser dot (a longer way takes longer, at most 1.3 s)
  PAUSE_START (0.5) PAUSE_SENT (0.35) PAUSE_END (0.8) EMPTY_DUR (3.0)
  VENC (auto): auto | h264_nvenc | libx264   CQ (23)  CRF (20)
  SUBS (soft): soft | burn | off   SUB_LANG (ger)   LOUDNORM (1)
  AVATAR: portrait photo (.png .jpg .jpeg .webp) that ComfyUI animates with the narration, or a
    ready talking-head video (made from WORK/narration.wav)   AVATAR_H (320)  AVATAR_POS (br)
    COMFY_URL (http://127.0.0.1:8188)   COMFY_RELEASE (1): unload ComfyUI's models afterwards
    AVATAR_WORKFLOW (longcat): longcat = LongCat-Video-Avatar 1.6, h3 = MiniMax H3 (note its license),
      any name of comfyui/avatar_<name>.json, or the path of a ComfyUI workflow in API format
    AVATAR_CHUNK (120, MiniMax H3: 14, at most 15): longest piece of speech per ComfyUI job in seconds,
      one piece per slide, longer slides are cut in a pause (MiniMax H3: a piece shorter than 5.2 s is
      animated with silence after its speech, the clip is cut again)
    AVATAR_OFFSET (0): the avatar this many seconds later than the speech (negative: earlier), for a
      mouth that moves ahead of the speech; default: picture and sound as in the workflow's own video
      (audio_offset_frames of H3 Audio Drive)
    AVATAR_FADE (0.4): where one piece ends and the next begins, the one fades into the other within
      this many seconds, in the pause around the cut (0: hard cut)
    AVATAR_RETRY (2): a piece of a cut-out photo whose screen the model replaced (a background of its own)
      is animated again with another seed, up to this many times; the best take stays
    AVATAR_SEED: every piece is animated with a seed of its own, from its speech and the photo (the same
      piece the same seed, so it stays cached; the inputs seed and noise_seed of the workflow); a number:
      another take of every piece; workflow: the seed saved in the workflow for all pieces
    AVATAR_KEY (auto): a photo with a transparent background is animated in front of a green screen
      (blue if the person shows green) and keyed out again: the head appears without a background on
      the slides, at the bottom edge; away from the person nothing of what the model drew into the
      screen shows. auto | green | blue | off (keep the photo's own background)
  AI_LABEL: visible note in the video, e.g. "AI-generated voice"  AI_LABEL_SIZE (22)
    AI_LABEL_POS (bl, tl with SUBS=burn): tl | tr | bl | br
  AI_META (AI-generated narration and highlighting (digilector), with a photo avatar: narration,
    avatar and highlighting): MP4 comment tag
  DEBUG (0)  STOP_AFTER: extract | map | tts
"""
import argparse
import base64
import bisect
import hashlib
import http.client
import io
import ipaddress
import json
import math
import mimetypes
import os
import random
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
import wave
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode, urlparse


def E(k, d=''):
    return os.environ.get(k, d)


W, H, FPS = int(E('W', '1920')), int(E('H', '1080')), int(E('FPS', '30'))
SR = 48000
if SR % FPS:
    sys.exit('[digilector] FPS must divide 48000 (24/25/30/50/60)')
SPF = SR // FPS
BG = E('BG', '0xFFFFFF')


def log(*a):
    try:
        print('[digilector]', *a, file=sys.stderr, flush=True)
    except (OSError, ValueError):     # terminal gone (SSH session ended): stopping the services comes first
        pass


def die(msg):
    sys.exit(f'[digilector] ERROR: {msg}')


def progress(total, label, every=10):
    """Counter for parallel work: call it after each finished item, logs every 10th and the last."""
    lock, done = threading.Lock(), [0]

    def tick():
        with lock:
            done[0] += 1
            n = done[0]
        if n % every == 0 or n == total:
            log(f'   {label} {n}/{total}')
    return tick


def clock(t):
    """Position in the video as m:ss (h:mm:ss from one hour)."""
    t = int(t)
    return f'{t // 3600}:{t // 60 % 60:02d}:{t % 60:02d}' if t >= 3600 else f'{t // 60}:{t % 60:02d}'


def write_atomic(path, text):
    """Caches are shared (web UI): never leave a half-written file behind."""
    tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    tmp.write_text(text, encoding='utf-8')
    tmp.replace(path)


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
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', s).lower())    # NFKC: ligatures as letters


def ubox(bs):
    return [min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)]


# ---------------------------------------------------------------- local services, offline

OFFLINE_ENV = {'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1', 'HF_DATASETS_OFFLINE': '1',
               'VLLM_NO_USAGE_STATS': '1', 'DO_NOT_TRACK': '1'}


def local_ok(url, what, fatal=True, quiet=False):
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
    if not quiet:
        log('   ' + msg)
    return False


def on_this_machine(url):
    """True if the host of url is this machine (loopback)."""
    try:
        return all(ipaddress.ip_address(ai[4][0].split('%')[0]).is_loopback
                   for ai in socket.getaddrinfo(urlparse(url).hostname or '', None))
    except (OSError, ValueError):
        return False


def tail(path, n=25):
    try:
        return '\n'.join(Path(path).read_text(errors='replace').splitlines()[-n:])
    except OSError:
        return ''


# Stops a service started by digilector if digilector ends without its own clean-up (kill -9, OOM killer,
# a second Ctrl+C at the wrong moment): it waits until its stdin, a pipe only digilector holds, is closed.
GUARD = r'''
import os, signal, sys, time
pid = int(sys.argv[1])
sys.stdin.buffer.read()
try:
    os.killpg(pid, signal.SIGTERM)
    end = time.time() + 60
    while time.time() < end:
        time.sleep(0.5)
        os.killpg(pid, 0)
    os.killpg(pid, signal.SIGKILL)
except ProcessLookupError:
    pass
'''


def guard(pid):
    """Start the guard for the process group pid -> (guard process, write end of its pipe)."""
    r, w = os.pipe()                 # not inherited by later child processes (PEP 446)
    try:
        g = subprocess.Popen([sys.executable, '-I', '-c', GUARD, str(pid)], stdin=r, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        os.close(w)
        return None, None
    finally:
        os.close(r)
    return g, w


@contextmanager
def managed(name, cmd, cwd, ready, work, before_start=None):
    """Start a local service, wait until it answers, stop it afterwards (frees the VRAM).
    before_start runs only if the service is really started here."""
    if not cmd or ready():
        yield
        return
    if before_start:
        before_start()
    lf = work / f'{name.lower()}_server.log'
    log(f'   starting {name} server (log: {lf})')
    with open(lf, 'ab') as fh:
        p = subprocess.Popen(cmd, shell=True, executable='/bin/bash', cwd=cwd or None,
                             env={**os.environ, **OFFLINE_ENV}, stdout=fh, stderr=subprocess.STDOUT,
                             start_new_session=True)
    keep = E(f'{name}_SERVER_KEEP') == '1'
    g, w = (None, None) if keep else guard(p.pid)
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
        if p.poll() is None and not keep:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            log(f'   {name} server stopped')
        if g:                        # the service is gone: the guard is not needed any more
            g.kill()
            g.wait()
            os.close(w)


# ---------------------------------------------------------------- read PPTX

SKIP_PH = {'FOOTER', 'SLIDE_NUMBER', 'DATE', 'HEADER'}
TITLE_PH = {'TITLE', 'CENTER_TITLE', 'VERTICAL_TITLE'}


def extract_pptx(path):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.oxml.ns import qn

    def walk(shapes, xf=None, up=()):
        for shp in shapes:
            try:
                x, y, w, h = shp.left, shp.top, shp.width, shp.height
            except Exception:
                continue
            if None in (x, y, w, h):
                continue
            yield shp, (xf(x, y, w, h) if xf else (x, y, w, h)), up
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
                yield from walk(shp.shapes, cxf, up + (shp.shape_id,))

    def all_text(shapes):
        out = []
        for s in shapes:
            if s.shape_type == MSO_SHAPE_TYPE.GROUP:
                out.append(all_text(s.shapes))
            elif getattr(s, 'has_text_frame', False) and s.has_text_frame:
                out.append(' '.join(par_text(p)[0] for p in s.text_frame.paragraphs))
        return ' '.join(t for t in out if t.strip())

    mc, omml = ('{http://schemas.openxmlformats.org/markup-compatibility/2006}',
                '{http://schemas.openxmlformats.org/officeDocument/2006/math}')
    kinds = {qn(t) for t in ('p:sp', 'p:grpSp', 'p:graphicFrame', 'p:cxnSp', 'p:pic')}

    def unwrap(tree):
        """Shapes that PowerPoint keeps in mc:AlternateContent - a text box with an equation, say - and python-pptx
        skips: in their place the shapes of mc:Choice, else those of mc:Fallback (for an equation a picture of it)."""
        for ac in list(tree.iter(mc + 'AlternateContent')):
            up = ac.getparent()
            if up is None or up.tag not in (qn('p:spTree'), qn('p:grpSp')):
                continue
            for alt in (ac.find(mc + 'Choice'), ac.find(mc + 'Fallback')):
                got = [k for k in alt if k.tag in kinds] if alt is not None else []
                for k in got:
                    ac.addprevious(k)
                if got:
                    break
            up.remove(ac)

    def par_text(p):
        """The text of a paragraph with its equations, which python-pptx leaves out -> (text, has an equation)."""
        out, eq = [], False
        for el in p._p.iterchildren('*'):
            if el.tag in (qn('a:r'), qn('a:fld')):
                out.append(''.join(t.text or '' for t in el.iter(qn('a:t'))))
            elif el.tag == qn('a:br'):
                out.append(' ')
            elif next(el.iter(omml + 'oMath'), None) is not None:
                eq = True                    # P = U · I, its letters in plain type
                out.append(f" {unicodedata.normalize('NFKC', ''.join(t.text or '' for t in el.iter(omml + 't')))} ")
        return re.sub(r'\s+', ' ', ''.join(out)).strip(), eq

    prs = Presentation(path)
    deck = {'w': prs.slide_width, 'h': prs.slide_height, 'slides': []}
    for idx, slide in enumerate(prs.slides, 1):
        notes = ''
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text
        shapes, gparts = [], {}
        unwrap(slide.shapes._spTree)
        for shp, box, up in walk(slide.shapes):
            el = shp._element
            if shp.shape_type != MSO_SHAPE_TYPE.GROUP and el.tag.split('}')[-1] != 'cxnSp':
                for gid in up:                   # components of a schema: the leaf shapes of its groups
                    gparts.setdefault(gid, []).append([int(v) for v in box])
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
                    t, eq = par_text(p)
                    if t:
                        pars.append({'level': p.level, 'text': t, **({'eq': True} if eq else {})})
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
                           'auto': shp.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE,
                           **({'parts': gparts.setdefault(shp.shape_id, [])} if kind == 'group' else {})})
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
            ws = list(ln.iter(ns + 'word'))
            lines.append({'b': [float(ln.get(k)) for k in ('xMin', 'yMin', 'xMax', 'yMax')],
                          'raw': ' '.join((w.text or '') for w in ws),
                          'w': [[float(w.get(k)) for k in ('xMin', 'yMin', 'xMax', 'yMax')] + [w.text or '']
                                for w in ws]})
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
    """Assign rendered PDF text lines to the paragraphs/rows of a shape, in order. A line that holds other text as
    well - a footer or another column at the same height - counts with the words at its start or end that go on
    with the paragraph just where it stands."""
    U = [norm(u) for u in units]
    got = [[] for _ in U]
    if not U:
        return []
    k, rem = 0, U[0]

    def place(l, box, cuts=4, strict=False):
        nonlocal k, rem
        for kk in range(k, min(k + 3, len(U))):
            tgt = rem if kk == k else U[kk]
            for cut in range(cuts):
                frag = l[cut:]
                if len(frag) < 2:
                    break
                pos = tgt.find(frag)
                if pos >= 0 and (kk == k and not strict or pos <= 3):
                    if kk != k:
                        k, rem = kk, U[kk]
                        pos = rem.find(frag)
                    rem = rem[pos + len(frag):]
                    got[k].append(box)
                    return True
        return False
    for ln in lines:
        l = ln['n']
        if len(l) < 2 or place(l, ln['b']):
            continue
        ws = ln.get('w') or []
        runs = sorted([ws[j:] for j in range(1, len(ws))] + [ws[:j] for j in range(1, len(ws))], key=len, reverse=True)
        if any(len(norm(' '.join(w[4] for w in r))) >= 4 and place(norm(' '.join(w[4] for w in r)), ubox(r), 1, True)
               for r in runs):
            continue
        if len(l) >= 4:
            for kk, u in enumerate(U):
                if l in u:
                    got[kk].append(ln['b'])
                    break
    return [ubox(g) if g else None for g in got]


def fill_gaps(m, bx):
    """Place paragraphs without matched lines between their neighbours, as wide as the text found and at least a
    line high (the lowest paragraph found)."""
    if not any(m):
        n = len(m)
        hh = (bx[3] - bx[1]) / max(1, n)
        return [[bx[0], bx[1] + i * hh, bx[2], bx[1] + (i + 1) * hh] for i in range(n)]
    out, found = list(m), [b for b in m if b]
    x0, x1, line = min(b[0] for b in found), max(b[2] for b in found), min(b[3] - b[1] for b in found)
    for i, b in enumerate(out):
        if b is None:
            top = next((out[j][3] for j in range(i - 1, -1, -1) if out[j]), bx[1])
            bot = next((m[j][1] for j in range(i + 1, len(m)) if m[j]), bx[3])
            if bot - top < line:
                bot = top + line
            out[i] = [x0, top, x1, bot]
    return out


def build_elements(sl, g, plines, png=None):
    """The elements of a slide that a sentence can point at, with their boxes from the rendered PDF (its text lines
    plines; where the PDF has no text of a shape, the rendered slide png shows where it is: place_unseen)."""
    def overflow(cand, bx, y):
        """Text that runs out of its shape below (taller than the shape, the slide shows it all): the lines below y
        in the column of the shape's lines cand - starting where they start -, one after another without a gap."""
        if not cand:
            return []
        lefts = [ln['b'][0] for ln in cand]
        step = 2 * sorted(ln['b'][3] - ln['b'][1] for ln in cand)[len(cand) // 2]
        out, last = [], max(ln['b'][3] for ln in cand)
        for ln in sorted((ln for ln in plines if (ln['b'][1] + ln['b'][3]) / 2 > y), key=lambda ln: ln['b'][1]):
            if ln['b'][1] > last + step:
                break
            if bx[0] - 12 <= (ln['b'][0] + ln['b'][2]) / 2 <= bx[2] + 12 and min(lefts) - 40 <= ln['b'][0] <= max(
                    lefts) + 40:
                out.append(ln)
                last = max(last, ln['b'][3])
        return out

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
        cand += overflow(cand, bx, bx[3] + extra)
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
            els.append({'kind': 'text', 'text': ' '.join(p['text'] for p in s['pars']), 'box': bx, 'level': 0,
                        'shape': True})
        elif s['pars']:
            texts = [p['text'] for p in s['pars']]
            if s['title'] or len(texts) == 1:
                mb = match_units([' '.join(texts)], cand)[0]
                els.append({'kind': 'title' if s['title'] else 'text', 'text': ' '.join(texts),
                             'box': mb or bx, 'level': 0, **formula(s['pars']),
                             **({} if mb else {'unseen': (s['sid'], bx)})})
            else:
                m = match_units(texts, cand)
                last = max((i for i, b in enumerate(m) if b), default=-1)
                line = min((b[3] - b[1] for b in m if b), default=0)
                for i, (p, mb) in enumerate(zip(s['pars'], fill_gaps(m, bx))):
                    if i > last >= 0 and mb[1] >= g['oy'] + g['sh'] - 1.5 * line:
                        continue             # its text runs out of the slide below: not to be seen, not to be shown
                    els.append({'kind': 'par', 'text': p['text'], 'box': mb, 'level': p['level'], **formula([p]),
                                **({} if last >= 0 else {'unseen': (s['sid'], bx)})})
        elif s['kind'] in ('picture', 'chart', 'graphic', 'group', 'table'):
            e = {'kind': s['kind'], 'text': (s['descr'] or s['name'])[:300], 'box': bx}
            if s.get('parts'):
                e['parts'] = [clip(emu_box(b)) for b in s['parts']]
            els.append(e)
    els = place_unseen(els, png, g)
    out = []
    for e in els:
        e['box'] = [round(v, 1) for v in clip(e['box'])]
        if 'parts' in e:
            e['parts'] = tidy_parts(e['parts'], e['box'])
        if e['box'][2] - e['box'][0] >= 4 and e['box'][3] - e['box'][1] >= 4:
            out.append(e)
    out.sort(key=lambda e: (int((e['box'][1] - g['oy']) // 40), e['box'][0]))
    for i, e in enumerate(out, 1):
        e['n'] = i
    return out


def ink_bands(png, box, g, masks):
    """The lines of something the PDF has no text of - a picture of a text (PowerPoint keeps one of a text box with
    an equation, and LibreOffice shows that), Fontwork - as the rendered slide png shows them in box (pixels of the
    video): runs of rows with ink, colors other than the background, the boxes masks left out -> [[x0, y0, x1, y1]]
    top to bottom."""
    from PIL import Image, ImageChops, ImageDraw
    x0, y0 = max(0, int(box[0] - g['ox'])), max(0, int(box[1] - g['oy']))
    x1, y1 = min(g['sw'], int(box[2] - g['ox'])), min(g['sh'], int(box[3] - g['oy']))
    if x1 - x0 < 8 or y1 - y0 < 8:
        return []
    with Image.open(png) as im:
        im = im.convert('RGB').crop((x0, y0, x1, y1))
    w, h = im.size
    small = im.resize((max(1, w // 8), max(1, h // 8)), Image.BOX)
    bg = max(small.getcolors(small.width * small.height), key=lambda c: c[0])[1]
    ch = ImageChops.difference(im, Image.new('RGB', im.size, bg)).split()
    ink = ImageChops.add(ImageChops.add(ch[0], ch[1]), ch[2]).point(lambda v: 255 if v > 60 else 0)
    d = ImageDraw.Draw(ink)
    for m in masks:
        d.rectangle((m[0] - g['ox'] - x0, m[1] - g['oy'] - y0, m[2] - g['ox'] - x0, m[3] - g['oy'] - y0), fill=0)
    rows = ink.convert('F').resize((1, h), Image.BOX).load()
    runs, start = [], None
    for y in range(h + 1):
        if y < h and rows[0, y] > 0.5:
            start = y if start is None else start
        elif start is not None:
            if runs and start - runs[-1][1] <= 2:
                runs[-1][1] = y
            else:
                runs.append([start, y])
            start = None
    out = []
    for a, b in runs:
        bb = ink.crop((0, a, w, b)).getbbox()
        if bb and b - a >= 3:
            out.append([x0 + bb[0] + g['ox'], y0 + a + g['oy'], x0 + bb[2] + g['ox'], y0 + b + g['oy']])
    return out


def place_unseen(els, png, g):
    """Elements whose text the PDF does not have (flagged unseen: shape id, shape box), placed where the rendered
    slide png shows ink in the shape's box (ink_bands), the other elements left out: the paragraphs of a shape split
    at the widest gaps between its lines if these are clearly wider than the others, else the shape as one element,
    as wide and high as its ink; without png as they are."""
    if png is None or not any('unseen' in e for e in els):
        return [{k: v for k, v in e.items() if k != 'unseen'} for e in els]
    masks = [e['box'] for e in els if 'unseen' not in e
             and (e['box'][2] - e['box'][0]) * (e['box'][3] - e['box'][1]) < 0.5 * g['sw'] * g['sh']]
    out, done = [], set()
    for e in els:
        if 'unseen' not in e:
            out.append(e)
            continue
        sid, bx = e['unseen']
        if sid in done:
            continue
        done.add(sid)
        group = [x for x in els if x.get('unseen', (None,))[0] == sid]
        bands = ink_bands(png, bx, g, masks)

        def gap(i):
            return bands[i][1] - bands[i - 1][3]
        cut = sorted(range(1, len(bands)), key=gap, reverse=True)[:len(group) - 1]
        rest = [i for i in range(1, len(bands)) if i not in cut]
        if 1 < len(group) <= len(bands) and (not rest or min(map(gap, cut)) > 1.25 * max(map(gap, rest))):
            edges = [0, *sorted(cut), len(bands)]
            for x, a, b in zip(group, edges, edges[1:]):
                out.append({**x, 'box': ubox(bands[a:b])})
        elif len(group) == 1:
            out.append({**e, 'box': ubox(bands) if bands else bx})
        else:                                # the shape as one element
            out.append({'kind': 'text', 'text': ' '.join(x['text'] for x in group), 'box': ubox(bands) if bands else bx,
                        'level': 0, **({'formula': True} if all(x.get('formula') for x in group) else {})})
    return [{k: v for k, v in e.items() if k != 'unseen'} for e in out]


DIAGRAMS = ('picture', 'chart', 'graphic', 'group')
MAX_PARTS = 8
MATH = set('=≈≠≤≥≡∝∑∏∫∮√∂∇')


def formula(pars):
    """{'formula': True} for paragraphs that are a formula: an equation of PowerPoint in them, or text with a
    relation or a big operator (=, ≈, ≤, ∑, ∫, √ ...) and at most two words of three letters or more (P = U · I;
    Leistung: P = U · I) - else {}."""
    t = unicodedata.normalize('NFKC', ' '.join(p['text'] for p in pars))
    eq = any(p.get('eq') for p in pars) or any(c in MATH for c in t) and len(re.findall(r'[^\W\d_]{3,}', t)) <= 2
    return {'formula': True} if eq else {}


def tidy_parts(parts, box):
    """Components of a schema: inside the schema, not tiny, not the whole schema, nested ones merged."""
    bw, bh = box[2] - box[0], box[3] - box[1]
    keep = []
    for b in parts:
        b = [max(box[0], b[0]), max(box[1], b[1]), min(box[2], b[2]), min(box[3], b[3])]
        w, h = b[2] - b[0], b[3] - b[1]
        if w < 8 or h < 8 or w * h < 0.004 * bw * bh or w * h > 0.6 * bw * bh:
            continue
        keep.append(b)
    keep.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    out = []
    for b in keep:                       # a label on a box: the box only
        if not any(b[0] >= o[0] - 4 and b[1] >= o[1] - 4 and b[2] <= o[2] + 4 and b[3] <= o[3] + 4 for o in out):
            out.append(b)
    out = out[:MAX_PARTS]
    out.sort(key=lambda b: (int((b[1] + b[3]) / 2 // max(30, bh / 4)), b[0]))
    return [[round(v, 1) for v in b] for b in out]


def image_parts(png, box, g):
    """Components of a picture/chart found in the rendered slide: blobs that differ from the background."""
    from PIL import Image, ImageFilter
    x0, y0, x1, y1 = [int(v) for v in (box[0] - g['ox'], box[1] - g['oy'], box[2] - g['ox'], box[3] - g['oy'])]
    if x1 - x0 < 40 or y1 - y0 < 40:
        return []
    with Image.open(png) as im:
        im = im.convert('RGB').crop((x0, y0, x1, y1))
    k = min(1.0, 160 / max(im.size))
    sw, sh = max(1, round(im.width * k)), max(1, round(im.height * k))
    im = im.resize((sw, sh), Image.BOX)
    px = im.load()
    border = [px[i, j] for i in range(sw) for j in (0, sh - 1)] + [px[i, j] for j in range(sh) for i in (0, sw - 1)]
    bg = max(set(c[:3] for c in border), key=border.count)
    mask = Image.new('L', (sw, sh))
    raw = im.tobytes()                       # RGB, pixel by pixel (getdata is going away in Pillow)
    mask.putdata([255 if sum(abs(a - b) for a, b in zip(raw[i:i + 3], bg)) > 60 else 0 for i in range(0, len(raw), 3)])

    def blobs(m):
        d = m.tobytes()
        seen, found = bytearray(sw * sh), []
        for i0 in range(sw * sh):
            if not d[i0] or seen[i0]:
                continue
            st, seen[i0] = [i0], 1
            bx0, by0, bx1, by1, n = sw, sh, 0, 0, 0
            while st:
                i = st.pop()
                x, y = i % sw, i // sw
                bx0, by0, bx1, by1, n = min(bx0, x), min(by0, y), max(bx1, x), max(by1, y), n + 1
                for j in ((i - 1) if x else -1, (i + 1) if x < sw - 1 else -1, i - sw, i + sw):
                    if 0 <= j < sw * sh and d[j] and not seen[j]:
                        seen[j] = 1
                        st.append(j)
            if n >= 6:
                found.append([box[0] + bx0 / k, box[1] + by0 / k, box[0] + (bx1 + 1) / k, box[1] + (by1 + 1) / k])
        return tidy_parts(found, box)

    parts = blobs(mask.filter(ImageFilter.MaxFilter(5)))
    if len(parts) < 2:                   # parts connected by lines (wires, arrows): drop the thin lines
        parts = blobs(mask.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(7)))
    return parts if len(parts) >= 2 else []


def add_image_parts(els, png, g):
    for e in els:
        if e["kind"] in DIAGRAMS and not e.get('parts'):
            try:
                e['parts'] = image_parts(png, e['box'], g)
            except Exception as ex:
                log(f'   no components found in element {e["n"]} ({ex})')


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
    kind = 'formula' if e.get('formula') else KIND_LABEL.get(e['kind'], e['kind'])
    return f"{e['n']} [{kind}{lvl}, {pos}] {e['text'][:220]}"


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
        'table': ('tabelle', 'table'), 'row': ('tabelle', 'table'), 'formula': ('formel', 'gleichung', 'formula',
                                                                                'equation')}


WORD = re.compile(r'\d+(?:[.,]\d+)?|[^\W\d_]+')


def word_key(w):
    """Key of a lower case word for keyword matching: a number as it is, a word by its first 6 letters; None for
    short words and stop words."""
    if w[0].isdigit():
        return w.replace(',', '.') if len(w) >= 2 else None
    return w[:6] if len(w) >= 3 and w not in STOP else None


def keys(s):
    return {k for k in map(word_key, WORD.findall(s.lower())) if k}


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
            if any(c in sl for c in CUES.get('formula' if e.get('formula') else e['kind'], ())):
                sc += 1.0
            if sc > bs:
                best, bs = e['n'], sc
        if bs < 0.9:
            best = prev if E('STICKY', '1') == '1' else 0
        res.append(best)
        prev = best
    return res


# ---------------------------------------------------------------- TTS

SAMPLING = (('temperature', 'TTS_TEMP', float), ('top_p', 'TTS_TOP_P', float), ('top_k', 'TTS_TOP_K', int),
            ('max_new_tokens', 'TTS_MAX_TOKENS', int))
_SPEECH = None
RELEASED = False                     # audilekt confirmed the release after the last sentence of this run


def tts_url():
    return E('TTS_URL', 'http://127.0.0.1:8090/v1/audio/speech')


def tts_base():
    """Scheme, host and port of TTS_URL, for /health, /v1/audio/voices and /api/backend/stop."""
    u = urlparse(tts_url())
    return f"{u.scheme}://{u.netloc.rpartition('@')[2]}"


def tts_http(url, body=None, timeout=10):
    """Request to audilekt -> (status, headers, data). HTTP errors are returned, not raised;
    no connection or a timeout raises OSError."""
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode())
    if body is not None:
        req.add_header('content-type', 'application/json')
    if E('TTS_API_KEY'):
        req.add_header('authorization', f"Bearer {E('TTS_API_KEY')}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as ex:
        return ex.code, ex.headers, ex.read()
    except http.client.HTTPException as ex:          # connection broken in the middle of the answer
        raise OSError(f'{type(ex).__name__}: {ex}') from ex


def timed_out(ex):
    return isinstance(ex, TimeoutError) or isinstance(getattr(ex, 'reason', None), TimeoutError)


def api_error(data):
    """Message of {"error": "..."} (audilekt) or {"error": {"message": "..."}} (sgl-omni serve)."""
    try:
        err = json.loads(data)['error']
        err = err.get('message') if isinstance(err, dict) else err
        if err:
            return str(err)
    except (ValueError, KeyError, TypeError):
        pass
    return data[:300].decode('utf-8', 'replace').strip() or '(empty answer)'


def speech_health(timeout=3):
    """HTTP status of GET /health, None if nothing answers."""
    try:
        return tts_http(tts_base() + '/health', timeout=timeout)[0]
    except OSError:
        return None


def speech_up():
    return speech_health() == 200


def speech_setup():
    """Fields sent with every sentence and their part of the cache key, determined once (before the
    worker threads start): the voice - inline sample (TTS_REF_WAV), voice name (TTS_VOICE) or none
    (audilekt takes its first voice) - and the sampling values that are set."""
    global _SPEECH
    if _SPEECH is None:
        body, key = {'response_format': 'wav'}, []
        ref, name = E('TTS_REF_WAV'), E('TTS_VOICE')
        if ref:
            wav = Path(ref)
            if not wav.is_file():
                die(f'voice sample not found: {ref} (TTS_REF_WAV)')
            txt = E('TTS_REF_TEXT')
            for ext in ('.txt', '.lab'):
                if not txt and wav.with_suffix(ext).exists():
                    txt = wav.with_suffix(ext).read_text(encoding='utf-8').strip()
            if not txt:
                die(f'transcript of the voice sample missing: TTS_REF_TEXT or {wav.with_suffix(".txt")}')
            mt = mimetypes.guess_type(wav.name)[0] or ''
            if mt in ('audio/x-wav', 'audio/wave') or not mt.startswith('audio/'):
                mt = 'audio/wav'
            data = wav.read_bytes()
            body['references'] = [{'data': base64.b64encode(data).decode(), 'media_type': mt, 'text': txt}]
            key += ['', hashlib.sha1(data).hexdigest()[:16], txt]
            if name:
                log(f'   TTS_REF_WAV is set, TTS_VOICE={name} is ignored')
        else:
            if name:
                body['voice'] = name
            key += [name, '', '']
        for k, ek, conv in SAMPLING:
            if E(ek):
                try:
                    body[k] = conv(E(ek))
                except ValueError:
                    die(f'{ek} must be {"an integer" if conv is int else "a number"}, not {E(ek)!r}')
            key.append(body.get(k, ''))
        _SPEECH = body, key
    return _SPEECH


def check_voice():
    """Abort before the first sentence if TTS_VOICE is not one of audilekt's voices. Skipped if
    /v1/audio/voices gives no JSON with "voices" (e.g. sgl-omni serve)."""
    name = speech_setup()[0].get('voice')
    if not name or name == 'default':             # "default" = audilekt's first voice
        return
    try:
        code, _, data = tts_http(tts_base() + '/v1/audio/voices')
        voices = json.loads(data)['voices'] if code == 200 else None
    except (OSError, ValueError, KeyError, TypeError):
        voices = None
    if isinstance(voices, list) and name not in voices:
        die(f"voice {name!r} (TTS_VOICE) not found at {tts_base()}, available: "
            f"{', '.join(map(str, voices)) or 'none'} (a voice is name.wav + name.txt in audilekt/voices/)")


def tts_release(before=''):
    """Ask audilekt to unload its model and free the VRAM (POST /api/backend/stop), best effort.
    before: what needs the VRAM next, for the warning if audilekt is busy."""
    global RELEASED
    if not local_ok(tts_url(), 'TTS', fatal=False):
        return
    try:
        code, _, data = tts_http(tts_base() + '/api/backend/stop', {}, timeout=60)
    except OSError as ex:                         # nothing answers: no audilekt running
        if timed_out(ex):
            log('   audilekt did not confirm that the TTS model was unloaded (timeout)')
        return
    try:
        r = json.loads(data)
    except ValueError:
        r = None
    r = r if isinstance(r, dict) else {}
    RELEASED = code == 200
    if code == 200 and r.get('stopped'):
        free = r.get('free_gib')
        log('   TTS model unloaded' + (f', {free} GiB VRAM free' if free is not None else ''))
    elif code == 200 and r.get('state') == 'extern':
        log('   audilekt uses a TTS backend it did not start (extern), its VRAM stays in use')
    elif code == 409:
        log(f"   WARNING: audilekt is busy ({r.get('busy', '?')} running), the TTS model stays loaded"
            + (f' - {before} may not find enough VRAM' if before else ''))
    elif code == 403:
        log('   audilekt refused to free the VRAM (HTTP 403): set TTS_API_KEY to its api_token')
    elif code not in (200, 404):
        log(f'   freeing the VRAM failed: HTTP {code}: {api_error(data)}')


def gpu_users():
    """Processes on the GPU, largest first -> [(MiB, pid, command line)]; [] without nvidia-smi."""
    try:
        out = subprocess.run(['nvidia-smi', '--query-compute-apps=pid,process_name,used_memory',
                              '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    procs = []
    for line in out.splitlines():
        f = [x.strip() for x in line.split(',')]
        if len(f) < 3 or not f[0].isdigit() or not f[-1].isdigit():
            continue
        try:
            cmd = Path(f'/proc/{f[0]}/cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace').strip()
        except OSError:                  # another container, or already gone
            cmd = ''
        procs.append((int(f[-1]), int(f[0]), (cmd or ','.join(f[1:-1]))[:120]))
    return sorted(procs, reverse=True)


_VRAM = None
_VRAM_LOCK = threading.Lock()


def vram_hint():
    """audilekt found too little free VRAM for its speech model -> what holds the GPU: its processes (if
    audilekt runs on this machine), an LLM or ComfyUI that still answers. Determined once: all TTS
    threads fail at the same moment."""
    global _VRAM
    with _VRAM_LOCK:
        if _VRAM is not None:
            return _VRAM
        lines = ['-> too little free VRAM for the speech model of audilekt: other programs use the GPU']
        procs = gpu_users() if on_this_machine(tts_url()) else []
        lines += [f'   PID {pid}: {mib / 1024:.1f} GiB  {cmd}' for mib, pid, cmd in procs[:8]]
        if local_ok(llm_url(), 'LLM', fatal=False, quiet=True) and llm_up():
            if E('LLM_SERVER') and E('LLM_SERVER_KEEP') == '1':
                lines.append(f'-> an LLM answers at {llm_url()}: LLM_SERVER_KEEP=1 keeps it running after the matching')
            else:
                lines.append(f'-> an LLM answers at {llm_url()}: digilector only stops an LLM it started itself - stop '
                             'it, or put its start command into LLM_SERVER (see digilector.env.example)')
        if local_ok(comfy_url(), 'ComfyUI', fatal=False, quiet=True) and comfy_up():
            lines.append(f'-> ComfyUI answers at {comfy_url()}: unload its models or stop it while the speech is made')
        if not procs:
            lines.append('-> nvidia-smi shows which processes use the GPU')
        lines.append('-> free the VRAM, then start again: finished sentences come from the cache')
        _VRAM = '\n'.join(lines)
        return _VRAM


def tts_speech(text, out):
    """One sentence via audilekt (POST /v1/audio/speech) -> out; returns X-Audilekt-Warning or ''."""
    url, tmo = tts_url(), float(E('TTS_TIMEOUT', '1500'))
    try:
        code, hdr, data = tts_http(url, {'input': text, **speech_setup()[0]}, timeout=tmo)
    except OSError as ex:
        if timed_out(ex):
            die(f'TTS: no answer within {tmo:.0f} s (TTS_TIMEOUT) for: {text[:80]}')
        die(f'TTS service not reachable ({url}): {ex}')
    if code != 200:                  # 403 with a voice name: TTS is switched off in audilekt (enable_tts = 0)
        msg, hint = api_error(data), ''
        if code == 403 and 'references' in speech_setup()[0]:
            hint = '\n-> set TTS_API_KEY to the api_token of audilekt'
        elif code == 503 and re.search(r'\d GB (frei|free)', msg):   # "... 51 GB frei, 85 GB nötig."
            hint = '\n' + vram_hint()
        die(f'TTS HTTP {code}: {msg}{hint}')
    if data[:4] != b'RIFF':
        die(f'TTS returned no WAV (HTTP {code}): {data[:200]!r}')
    out.write_bytes(data)
    return hdr.get('X-Audilekt-Warning', '')


def tts_one(text, out):
    """Synthesize one sentence -> out (48 kHz mono WAV); a warning of audilekt is kept in out.warn."""
    mode = E('TTS', 'speech')
    raw = out.with_suffix('.raw.wav')
    t = tts_text(text)
    warning = ''
    if mode == 'speech':
        warning = tts_speech(t, raw)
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
    tmp, warn = out.with_suffix('.tmp.wav'), out.with_suffix('.warn')
    run(['ffmpeg', '-y', '-v', 'error', '-i', raw, *af, '-ac', '1', '-ar', SR, '-sample_fmt', 's16', tmp])
    raw.unlink()
    if warning:                      # .warn first: a cached WAV must never lose its warning
        warn.write_text(warning + '\n', encoding='utf-8')
    tmp.replace(out)                 # only complete WAVs in the cache, also when a run is interrupted
    if not warning:
        warn.unlink(missing_ok=True)


def synth_all(texts, work):
    """Synthesize every distinct sentence once (cached in WORK/tts) -> {text: WAV}."""
    global RELEASED
    d = work / 'tts'
    d.mkdir(exist_ok=True)
    mode = E('TTS', 'speech')
    if mode not in ('speech', 'cmd', 'dummy'):
        die(f'unknown TTS={mode} (speech | cmd | dummy)')
    # cache key: what the mode uses - not TTS_URL, another port must not discard the cache
    parts = speech_setup()[1] if mode == 'speech' else [E('TTS_CMD')] if mode == 'cmd' else []
    tag = hsh(mode, E('TTS_TRIM', '1'), E('TTS_EXPAND', '1'), *parts)
    retry = E('TTS_RETRY_WARNED') == '1'
    paths, todo, redo = {}, [], 0
    for t in dict.fromkeys(texts):
        p = d / f'{hsh(tag, t)}.wav'
        paths[t] = p
        if not p.exists():
            todo.append((t, p))
        elif retry and p.with_suffix('.warn').exists():
            todo.append((t, p))
            redo += 1
    if not todo:
        return paths
    RELEASED = False
    log(f'   {len(todo)} sentences to synthesize ({len(paths) - len(todo)} cached'
        + (f', {redo} again because of a TTS warning' if redo else '') + ')')
    tick = progress(len(todo), 'TTS')

    def job(tp):
        tts_one(*tp)
        tick()
    srv = ''
    if mode == 'speech':
        srv = E('TTS_SERVER')
        if not srv:
            st = speech_health(timeout=10)       # a busy audilekt may answer slowly
            if st is None:
                die(f'no TTS service answers at {tts_base()}: start audilekt (python tts_webui.py) '
                    'or set TTS_SERVER to its start command')
            if st != 200:
                die(f'TTS service at {tts_base()} is not ready: GET /health -> HTTP {st}')
        if not {'voice', 'references'} & speech_setup()[0].keys():
            log('   no TTS_VOICE or TTS_REF_WAV: audilekt speaks with its first voice')
    with managed('TTS', srv, E('TTS_SERVER_CWD'), speech_up, work):
        if mode == 'speech':
            check_voice()
        ex = ThreadPoolExecutor(int(E('TTS_JOBS', '8' if mode == 'speech' else '1')))
        try:
            list(ex.map(job, todo))
        finally:                     # Ctrl+C or a cancel in the web UI: do not wait for sentences in flight
            ex.shutdown(wait=False, cancel_futures=True)
        if mode == 'speech' and E('TTS_RELEASE', '1') == '1':
            tts_release()
    return paths


def tts_warnings(items, paths, work):
    """Sentences audilekt had no clean take for (kept in <hash>.warn): a log line each with its position
    in the video and WORK/tts_warnings.tsv (an old one is deleted if there are none) -> summary for the
    end of the run. Needs the timings (it['start'], it['times'])."""
    rows = []
    for it in items:
        for j, (t, _) in enumerate(it['sents'], 1):
            w = paths[t].with_suffix('.warn')
            if w.exists():
                rows.append((it['idx'], j, it['start'] + it['times'][j - 1][0],
                             w.read_text(encoding='utf-8').strip().replace('\t', ' '), t))
    tsv = work / 'tts_warnings.tsv'
    if not rows:
        tsv.unlink(missing_ok=True)
        return ''
    for s, j, at, why, t in rows:
        log(f'   TTS warning: slide {s}, sentence {j} at {clock(at)} ({why}): {t[:60]}{"…" if len(t) > 60 else ""}')
    tsv.write_text('slide\tsentence\ttime\twarning\tsentence_text\n'
                   + ''.join(f'{s}\t{j}\t{at:.2f}\t{why}\t{t}\n' for s, j, at, why, t in rows), encoding='utf-8')
    return (f'   {len(rows)} sentence{"s" * (len(rows) != 1)} with TTS warnings, listen to them: {tsv} '
            '(TTS_RETRY_WARNED=1 synthesizes them again)')


def pcm(p):
    with wave.open(str(p)) as w:
        if w.getframerate() != SR or w.getnchannels() != 1 or w.getsampwidth() != 2:
            die(f'unexpected WAV format: {p}')
        return w.readframes(w.getnframes())


def silence(sec):
    return b'\x00\x00' * int(round(sec * SR))


def wav_bytes(data):
    """PCM (SR, mono, 16 bit) -> a WAV file in memory."""
    b = io.BytesIO()
    with wave.open(b, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data)
    return b.getvalue()


# ---------------------------------------------------------------- Video

def pick_venc():
    v = E('VENC', 'auto')
    if v != 'auto':
        return v
    p = subprocess.run(['ffmpeg', '-hide_banner', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=256x256:d=0.2',
                        '-c:v', 'h264_nvenc', '-f', 'null', '-'], capture_output=True)
    return 'h264_nvenc' if p.returncode == 0 else 'libx264'


def venc_args(v, still=True):
    if v == 'h264_nvenc':
        a = ['-c:v', 'h264_nvenc', '-preset', 'p5', '-rc', 'vbr', '-cq', E('CQ', '23'), '-b:v', '0']
    else:
        a = ['-c:v', 'libx264', '-preset', 'veryfast', *(['-tune', 'stillimage'] * still), '-crf', E('CRF', '20')]
    return a + ['-pix_fmt', 'yuv420p', '-r', str(FPS), '-g', str(FPS * 2)]


DOT = int(E('DOT_SIZE', '44'))
DOT_OFF = -(DOT + 40)                    # position of the dot while it is not shown


def make_dot(work):
    p = work / f'dot_{DOT}.png'
    if not p.exists():
        d = f'hypot(X-{DOT / 2},Y-{DOT / 2})'
        core, outer, fade = DOT * 0.18, DOT * 0.48, DOT * 0.11
        run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', f'color=c=black@0:s={DOT}x{DOT},format=rgba',
             '-vf', f"geq=r='255':g='235*clip(({core}-{d})/{core},0,1)':b='235*clip(({core}-{d})/{core},0,1)':"
                    f"a='255*clip(({outer}-{d})/{fade},0,1)'",
             '-frames:v', '1', p])
    return p


DOT_STYLES = ('dot', 'both', 'spotdot')


def word_at(s, ks):
    """Where in sentence s (0..1) the first word with one of the keys ks stands, None if none does."""
    low = s.lower()
    for m in WORD.finditer(low):
        if word_key(m.group()) in ks:
            return m.start() / max(1, len(low))
    return None


def text_start(e, plines, sw):
    """What of a line of text the laser dot circles - a bullet, a table row, a title, a paragraph, also one that
    wraps: the start of its first line, about a quarter of it in whole words (the text lines of the PDF, plines,
    give the words), at least its first word; all of it if it is a single line of at most a third of the slide
    width sw, if its first words make most of the line, or without the words."""
    x0, y0, x1, y1 = e['box']
    own = sorted((ln for ln in plines if x0 - 2 <= (ln['b'][0] + ln['b'][2]) / 2 <= x1 + 2
                  and ln['b'][1] >= y0 - 4 and ln['b'][3] <= y1 + 4), key=lambda ln: ln['b'][1])
    first = [ln for ln in own if (ln['b'][1] + ln['b'][3]) / 2 <= own[0]['b'][3]]   # all cells of a table row
    words = sorted((w for ln in first for w in ln.get('w', ()) if any(c.isalnum() for c in w[4])),
                   key=lambda w: w[0])
    if not words:
        return e['box']
    lb, more = ubox([ln['b'] for ln in first]), len(first) < len(own)
    end = min((w[2] for w in words), key=lambda x: abs(x - (lb[0] + 0.25 * (lb[2] - lb[0]))))
    if not more and (lb[2] - lb[0] <= sw / 3 or end - lb[0] >= 0.6 * (lb[2] - lb[0])):
        return e['box']
    return [lb[0], lb[1], end, lb[3]]


def dot_targets(it, g=None):
    """What the laser dot circles on a slide, and when: [(local time, box of the component, text, start)]. A
    sentence that turns to another element (as the LLM or the keywords matched it) names that element - in a
    schema or chart the label whose words it uses, if it uses any (a text box of the schema, or text of a vector
    graphic as the PDF has it), else the schema as a whole; a sentence that stays with a schema can name another
    of its labels. The loop starts as the sentence says the first word of it (from its position in the sentence),
    otherwise as the sentence starts. Sentences that stay with what was shown last leave the dot where it is.
    start: for a line of text - an entry of a list, a table row, a title or a paragraph, not a formula and not a
    label in a schema - the part of it that the dot circles before it rests on its left (text_start); None for a
    component that it circles whole: a formula, a schema, a picture, a chart, a label in a schema. g: the slide
    on the video (sw, sh), default the whole video."""
    els = it['els']
    sw, sh = (g['sw'], g['sh']) if g else (W, H)

    def inside(b, c):
        x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        return c[0] <= x <= c[2] and c[1] <= y <= c[3]

    def area(b):
        return (b[2] - b[0]) * (b[3] - b[1])
    texts = [e['box'] for e in els if e['kind'] in ('title', 'text', 'par', 'row')]
    diagrams = [e['box'] for e in els if e['kind'] in DIAGRAMS]
    units = [(e['text'], e['box']) for e in els] + [
        (ln['raw'], ln['b']) for ln in it.get('plines', [])
        if any(inside(ln['b'], d) for d in diagrams) and not any(inside(ln['b'], t) for t in texts)]
    uk = [keys(t) for t, _ in units]
    df = {}
    for ks in uk:
        for k in ks:
            df[k] = df.get(k, 0) + 1
    lead = float(E('HL_LEAD', '0.15'))
    out, prev, last = [], 0, -1
    for (txt, _), m, (t0, t1) in zip(it['sents'], it['map'], it['times']):
        if not m or m > len(els):
            prev, last = 0, -1
            continue
        e, sk, u = els[m - 1], keys(txt), m - 1
        if e['kind'] in DIAGRAMS:            # a label inside the schema that the sentence names
            best = 0.9
            for j, (_, b) in enumerate(units):
                if j == m - 1 or not inside(b, e['box']) or j < len(els) and els[j]['kind'] not in ('text', 'par',
                                                                                                   'row'):
                    continue
                sc = sum(math.log(1 + len(units) / df[k]) for k in sk & uk[j])
                if sc > best:
                    u, best = j, sc
        new = u != last and (m != prev or u != m - 1)
        prev = m
        if not new:
            continue
        last, box, start = u, units[u][1], None
        if u != m - 1:                       # the component of the schema that carries the label
            own = [p for p in e.get('parts', []) if p[0] - 6 <= box[0] and p[1] - 6 <= box[1]
                   and p[2] + 6 >= box[2] and p[3] + 6 >= box[3] and area(p) <= 0.25 * area(e['box'])]
            if own:
                box = min(own, key=area)
        elif e['kind'] in ('title', 'text', 'par', 'row') and not e.get('shape') and not e.get('formula') and not any(
                inside(box, d) and area(d) < 0.5 * sw * sh for d in diagrams):   # not a label (a backdrop is none)
            start = [round(v, 1) for v in text_start(e, it.get('plines', []), sw)]
        w = word_at(txt, sk & uk[u]) or 0.0
        out.append((round(max(0.0, t0 + (t1 - t0) * w - lead), 3), [round(v, 1) for v in box], units[u][0], start))
    return out


def along(pts, step):
    """Points along the polyline pts, about step apart, its first and last point included."""
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    if cum[-1] <= 0:
        return [pts[0]]
    n, out, j = max(1, round(cum[-1] / step)), [], 0
    for i in range(n + 1):
        s = cum[-1] * i / n
        while j + 2 < len(cum) and cum[j + 1] < s:
            j += 1
        a, b, seg = pts[j], pts[j + 1], cum[j + 1] - cum[j]
        u = (s - cum[j]) / seg if seg > 0 else 0.0
        out.append((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u))
    return out


def dot_area(g):
    """Where the center of the dot may go: the dot stays fully on the slide -> x0, x1, y0, y1."""
    return (g['ox'] + DOT / 2 + 2, g['ox'] + g['sw'] - DOT / 2 - 2, g['oy'] + DOT / 2 + 2,
            g['oy'] + g['sh'] - DOT / 2 - 2)


def dot_ring(box, g, rnd=None):
    """The loop of the dot around a box -> (points about 2 px apart, clockwise from its left end, not closed;
    margin: how far it passes the box; clearance: how close it comes to the box, None for a loop over it). A
    superellipse the same distance off the box on all sides: around a small compact box nearly a circle, around
    a long or large one a rounded rectangle that keeps close to it; over a box that fills much of the slide or
    is too wide or high to go around it. With rnd (random.Random) a loop drawn by hand, every one different:
    a little tilted, off center, wider or narrower, slightly dented - smooth, and never into the box. The dot
    stays fully on the slide."""
    x0, y0, x1, y1 = box
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    pad = max(6.0, 0.25 * DOT)
    A, B = w / 2 + pad, h / 2 + pad

    def margin(n):                           # how far off the padded corners the loop |x/a|^n + |y/b|^n = 1 passes
        lo, hi = 0.0, 4 * max(A, B)
        for _ in range(50):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if (A / (A + m)) ** n + (B / (B + m)) ** n > 1 else (lo, m)
        return hi
    want = min(1.5 * DOT, max(0.5 * DOT, 0.25 * min(A, B)))
    lo, hi = 2.0, 6.0                        # the roundest loop (n = 2: an ellipse) that keeps that close
    if margin(hi) >= want:
        lo = hi
    elif margin(lo) > want:
        for _ in range(30):
            n = (lo + hi) / 2
            lo, hi = (n, hi) if margin(n) > want else (lo, n)
        lo = hi
    n = lo
    m = margin(n)
    a, b = A + m, B + m
    over = w * h > 0.25 * g['sw'] * g['sh'] or 2 * a > g['sw'] - DOT - 4 or 2 * b > g['sh'] - DOT - 4
    if over:                                 # too large to go around on the slide: a loop over it
        n, a, b = 2.0, 0.38 * w, 0.38 * h
        m = max(0.5 * DOT, 0.08 * min(a, b))
    a, b = max(a, 0.7 * DOT), max(b, 0.7 * DOT)
    lx0, lx1, ly0, ly1 = dot_area(g)
    tilt = math.radians(8) if over else min(math.radians(8), 0.5 * math.atan2(m, max(A, B)))   # ends stay off
    hand = (rnd.uniform(-1, 1) * tilt,
            rnd.uniform(-0.25, 0.25) * m, rnd.uniform(-0.25, 0.25) * m, rnd.uniform(-0.2, 0.3),
            rnd.uniform(-0.2, 0.3), [(rnd.uniform(0, 0.15) * m, k, rnd.uniform(0, 2 * math.pi)) for k in (2, 3)]
            ) if rnd else (0, 0, 0, 0, 0, [])

    def shape(f):                            # the hand at strength f (0: the exact loop)
        tilt, dx, dy, sa, sb, dents = hand
        aa, bb = (a * (1 + 0.3 * sa * f), b * (1 + 0.3 * sb * f)) if over else (a + m * sa * f, b + m * sb * f)
        th = [math.pi + 2 * math.pi * i / 1440 for i in range(1440)]
        raw = [(aa * math.copysign(abs(math.cos(t)) ** (2 / n), math.cos(t)),
                bb * math.copysign(abs(math.sin(t)) ** (2 / n), math.sin(t))) for t in th]
        ct, st, pts = math.cos(tilt * f), math.sin(tilt * f), []
        for i, (x, y) in enumerate(raw):
            (px, py), (qx, qy) = raw[i - 1], raw[(i + 1) % 1440]
            d = f * sum(amp * math.sin(k * th[i] + ph) for amp, k, ph in dents) / (math.hypot(qx - px, qy - py) or 1)
            x, y = x + (qy - py) * d, y - (qx - px) * d          # dented outwards or inwards
            pts.append((min(lx1, max(lx0, cx + dx * f + x * ct - y * st)),
                        min(ly1, max(ly0, cy + dy * f + x * st + y * ct))))
        return along(pts + pts[:1], 2.0)[:-1]

    def clearance(pts):
        c = math.inf
        for x, y in pts:
            ex, ey = max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)
            c = min(c, math.hypot(ex, ey) if ex or ey else -min(x - x0, x1 - x, y - y0, y1 - y))
        return c
    for f in ((1.0, 0.6, 0.3, 0.0) if rnd else (0.0,)):
        pts = shape(f)
        c = None if over else clearance(pts)
        if c is None or c >= 0.5 * pad or not f:
            return pts, m, c


def entry(ring, p, s=1):
    """Index of the ring point where the dot coming from p joins the loop as it goes round in direction s (1:
    clockwise, -1: counterclockwise): where its straight way runs along the loop (a tangent), so that it circles
    on without a kink."""
    k = len(ring)
    best, bi = -2.0, min(range(k), key=lambda i: (ring[i][0] - p[0]) ** 2 + (ring[i][1] - p[1]) ** 2)
    if math.hypot(ring[bi][0] - p[0], ring[bi][1] - p[1]) < 4:
        return bi
    for i in range(k):
        dx, dy = ring[i][0] - p[0], ring[i][1] - p[1]
        tx, ty = s * (ring[(i + 1) % k][0] - ring[i - 1][0]), s * (ring[(i + 1) % k][1] - ring[i - 1][1])
        d, t = math.hypot(dx, dy), math.hypot(tx, ty)
        if d > 0 and t > 0 and (dx * tx + dy * ty) / (d * t) > best + 1e-9:
            best, bi = (dx * tx + dy * ty) / (d * t), i
    return bi


def dot_times(pts, iq, va, vl, vmod=None):
    """When the dot passes the points pts, from rest to rest (seconds from the start): before point iq (the way
    there) at up to va px/s, from it on (the loop) at up to vl times vmod(share of the loop behind it); it gets
    up to speed within 0.3 s and slows down within 0.4 s, at constant acceleration - no jerk at the start, no
    sudden stop."""
    k = len(pts)
    ds = [0.0] + [math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]) for i in range(1, k)]
    v, up = [0.0] * k, max(va, vl) / 0.3
    for i in range(1, k):
        cap = va if i < iq else vl * (vmod((i - iq) / max(1, k - 1 - iq)) if vmod else 1.0)
        v[i] = min(cap, math.sqrt(v[i - 1] ** 2 + 2 * up * ds[i]))
    v[-1] = 0.0
    for i in range(k - 2, -1, -1):
        v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * (va if i < iq else vl) / 0.4 * ds[i + 1]))
    t = [0.0]
    for i in range(1, k):
        t.append(t[-1] + ds[i] / max(10.0, (v[i - 1] + v[i]) / 2))
    return t


def dot_plan(items, g, work=None):
    """The laser dot over the whole video, one calm path. It fades in where it first circles something. When
    the narration names the next component, it moves there in a gentle curve, joins the loop around it along
    the loop, circles it once by hand - every loop a little different in shape and pace, ending a little
    before or past where it began - and stands still where it ended, without a tremor, across slide changes,
    until the narration names the next one. A line of text - an entry of a list, say - it circles at its start
    (dot_targets), the way round that brings it back to the left of the text after about one turn, and rests
    there, beside the text. A move fits into its slide and ends before the next one is due (up to 1.6 times
    faster; else only the way there - for a line of text to its left -, else not at all). The same deck gives
    the same path. Returns at(t) - the dot center at time t of the video, None before it appears - and the time
    it appears (None: never)."""
    mv = float(E('DOT_MOVE', '0.35'))
    lx0, lx1, ly0, ly1 = dot_area(g)
    trig = [(it['start'] + t, box, what, start, it) for it in items for t, box, what, start in dot_targets(it, g)]
    moves, p, free, appear, rows = [], None, 0.0, None, []
    for k, (T, box, text, start, it) in enumerate(trig):
        s0, s1 = it['start'], it['start'] + it['dur']
        limit = min(s1 - 0.05, trig[k + 1][0] - 0.1 if k + 1 < len(trig) else s1)
        how = 'whole' if start is None else 'line' if start == box else 'start'
        rnd = random.Random(hsh('dot', f'{T:.3f}', start or box, text))
        ring, m, clear = dot_ring(start or box, g, rnd)
        n = len(ring)
        per = sum(math.hypot(ring[i][0] - ring[i - 1][0], ring[i][1] - ring[i - 1][1]) for i in range(n))
        vl = per / (min(3.0, max(1.5, 1.2 + 0.6 * per / H)) * rnd.uniform(0.88, 1.15))
        more = rnd.uniform(-0.03, 0.12)      # the loop ends a little before or past where it began,
        drift = rnd.uniform(-min(0.3 * m, max(0.0, clear - 3)) if clear is not None else -0.3 * m, 0.4 * m)
        pace, phase, bow = rnd.uniform(0.08, 0.16), rnd.uniform(0, 2 * math.pi), rnd.uniform(-0.08, 0.08)
        if start is not None:                # ... a line of text: close to its left end, where the dot rests
            more = rnd.uniform(-0.02, 0.02)

        def loop(i, steps, s=1):             # ... and a little inside or outside of it (drift)
            idx = [(i + s * j) % n for j in range(steps + 1)]
            out = []
            for j, r in enumerate(idx):
                (px, py), (qx, qy) = ring[r - 1], ring[(r + 1) % n]
                d = drift * j / (len(idx) - 1) / (math.hypot(qx - px, qy - py) or 1)
                out.append((min(lx1, max(lx0, ring[r][0] + (qy - py) * d)),
                            min(ly1, max(ly0, ring[r][1] - (qx - px) * d))))
            return out

        def way(q):                          # from p to q, bent to one side, joining q along it all the same
            d = math.hypot(q[0] - p[0], q[1] - p[1])
            line = along([p, q], 2.0)[:-1] if d >= 4 else []
            for j, (x, y) in enumerate(line):
                u = j / len(line)
                b = bow * u * (1 - u) ** 2 / 0.148
                line[j] = (min(lx1, max(lx0, x - (q[1] - p[1]) * b)), min(ly1, max(ly0, y + (q[0] - p[0]) * b)))
            return line, max(vl, d / max(0.15, min(1.3, mv + 0.55 * d / H) - 0.2))
        if p is None:                        # first appearance: at the left end of the loop
            ways = [(loop(0, n + round(more * n)), 0, vl), (ring[:1], 0, vl)]
        elif start is None:
            i = entry(ring, p)
            line, va = way(ring[i])
            ways = [(line + loop(i, n + round(more * n)), len(line), va)] + (
                [(line + [ring[i]], len(line), va)] if line else [])
        else:                                # back at the left end (ring[0]) after 0.75 to 1.75 turns, nearest one
            turns = []
            for s in (1, -1):
                i = entry(ring, p, s)
                st = (-s * i) % n
                turns.append((abs(st + n * (st < 0.75 * n) - n), -s, i, s, st + n * (st < 0.75 * n)))
            _, _, i, s, st = min(turns)
            line, va = way(ring[i])
            rest, ra = way(ring[0])
            ways = [(line + loop(i, max(1, st + round(more * n)), s), len(line), va)] + (
                [(rest + ring[:1], len(rest), ra)] if rest else [])
        s_min = max(free, s0)
        done = None

        def vmod(u):
            return 1 + pace * math.sin(2 * math.pi * u + phase)
        for pts, iq, va in ways:
            ts = dot_times(pts, iq, va, vl, vmod) if len(pts) > 1 else [0.0]
            tq, tt = ts[iq], ts[-1]
            if limit <= T or limit <= s_min or (p is None and limit - max(T, s_min) < 0.3):
                break
            f = max(1.0, (tt - tq) / (limit - T), tt / (limit - s_min))
            if f <= 1.6:
                what = 'loop' if pts is ways[0][0] else 'appear' if p is None else 'way'
                done = (max(T - tq / f, s_min), [x / f for x in ts], pts, what)
                break
        if done is None:
            rows.append((it['idx'], T, '', '', '', 'skipped', how, start or box, text))
            continue
        S, ts, pts, what = done
        if p is None:
            appear = max(s0, S - 0.3)
        moves.append((S, ts, pts))
        p, free = pts[-1], S + ts[-1]
        rows.append((it['idx'], T, S, S + ts[iq], free, what, how, start or box, text))
    if work is not None:                     # what the dot circled and when (seconds of the video)
        write_atomic(work / 'dot.tsv', 'slide\tt_named\tt_move\tt_loop\tt_still\tdone\thow\tbox\ttext\n' + ''.join(
            '\t'.join([str(s), *[f'{x:.3f}' if x != '' else '' for x in (T, S, L, F)], what, how,
                       ','.join(f'{v:.0f}' for v in box), re.sub(r'\s+', ' ', text)[:60]]) + '\n'
            for s, T, S, L, F, what, how, box, text in rows))
    starts = [m[0] for m in moves]

    def at(t):
        if appear is None or t < appear:
            return None
        k = bisect.bisect_right(starts, t) - 1
        if k < 0:
            return moves[0][2][0]
        s, ts, ps = moves[k]
        u = t - s
        if u >= ts[-1]:
            return ps[-1]
        j = bisect.bisect_right(ts, u)
        a = (u - ts[j - 1]) / (ts[j] - ts[j - 1])
        return ps[j - 1][0] + (ps[j][0] - ps[j - 1][0]) * a, ps[j - 1][1] + (ps[j][1] - ps[j - 1][1]) * a
    return at, appear


def dot_cmds(at, it):
    """sendcmd lines of one slide clip: the dot (overlay@p) frame by frame, and while it moves two fainter
    copies a third and two thirds of a frame behind it (overlay@q1, @q2: motion blur); None if it is not shown."""
    lines, last, seen = [], {}, False
    for f in range(int(it['nframes'])):
        t = it['start'] + f / FPS
        p = at(t)
        pos = {'p': p, 'q1': None, 'q2': None}
        if p is not None:
            seen, b = True, at(t - 1 / FPS)
            if b is not None and math.hypot(p[0] - b[0], p[1] - b[1]) >= 1.5:
                pos['q1'], pos['q2'] = at(t - 1 / (3 * FPS)), at(t - 2 / (3 * FPS))
        cmd = []
        for o, q in pos.items():
            xy = (DOT_OFF, DOT_OFF) if q is None else (round(q[0] - DOT / 2), round(q[1] - DOT / 2))
            if last.get(o) != xy:
                cmd.append(f'overlay@{o} x {xy[0]}, overlay@{o} y {xy[1]}')
                last[o] = xy
        if cmd:                              # half a frame early: a frame time is never rounded past
            lines.append(f'{max(0.0, (f - 0.5) / FPS):.4f} ' + ', '.join(cmd) + ';')
    return '\n'.join(lines) + '\n' if seen else None


def render_clip(job):
    png, segs, nframes, out, g, venc, dot, cmds, fade = job
    if out.exists():
        return out
    style = E('STYLE', 'box')
    pad, col, fill = int(E('HL_PAD', '10')), E('HL_COLOR', '0xE53935'), E('HL_FILL', '0xFFEB3B@0.22')
    thick = E('HL_T', '5')
    f = [f"[0:v]pad={W}:{H}:{g['ox']}:{g['oy']}:color={BG},format=yuv444p"]
    for t0, t1, (x0, y0, x1, y1), *_ in segs:
        x, y = max(0, int(x0) - pad), max(0, int(y0) - pad)
        w, h = min(W, int(x1) + pad) - x, min(H, int(y1) + pad) - y
        en = f"enable='between(t,{t0:.3f},{t1:.3f})'"
        if style in ('box', 'both'):
            if fill:
                f.append(f'drawbox=x={x}:y={y}:w={w}:h={h}:color={fill}:t=fill:{en}')
            f.append(f'drawbox=x={x}:y={y}:w={w}:h={h}:color={col}:t={thick}:{en}')
        elif style in ('spot', 'spotdot'):
            a = E('SPOT_A', '0.45')
            for rx, ry, rw, rh in ((0, 0, W, y), (0, y + h, W, H - y - h), (0, y, x, h), (x + w, y, W - x - w, h)):
                if rw > 0 and rh > 0:
                    f.append(f'drawbox=x={rx}:y={ry}:w={rw}:h={rh}:color=black@{a}:t=fill:{en}')
            f.append(f'drawbox=x={x}:y={y}:w={w}:h={h}:color={col}:t=3:{en}')
    ins = ['-loop', '1', '-framerate', FPS, '-i', png]
    if cmds:
        cmdf = out.with_suffix('.cmd')
        cmdf.write_text(cmds)
        ins += ['-loop', '1', '-framerate', FPS, '-i', dot]
        o = f'x={DOT_OFF}:y={DOT_OFF}:format=yuv444'
        graph = (','.join(f) + f",sendcmd=f='{cmdf.name}'[bg];[1:v]format=rgba"
                 + (f',fade=t=in:st={fade:.3f}:d=0.25:alpha=1' if fade is not None else '')
                 + ',split=3[d0][d1][d2];[d1]colorchannelmixer=aa=0.45[g1];[d2]colorchannelmixer=aa=0.22[g2];'
                 f'[bg][g2]overlay@q2={o}[o2];[o2][g1]overlay@q1={o}[o1];[o1][d0]overlay@p={o},format=yuv420p[v]')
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


# ---------------------------------------------------------------- avatar: a photo animated in ComfyUI

PHOTO_EXT = ('.png', '.jpg', '.jpeg', '.webp')
VIDEO_EXT = ('.mp4', '.mov', '.m4v', '.webm', '.mkv')


def avatar_kind():
    """'photo', 'video' or '' without AVATAR; aborts if the file is missing or of another type."""
    a = E('AVATAR')
    if not a:
        return ''
    if not Path(a).expanduser().is_file():
        die(f'avatar not found: {a} (AVATAR)')
    suf = Path(a).suffix.lower()
    if suf not in PHOTO_EXT + VIDEO_EXT:
        die(f'AVATAR must be a photo ({" ".join(PHOTO_EXT)}) or a video ({" ".join(VIDEO_EXT)}): {a}')
    return 'photo' if suf in PHOTO_EXT else 'video'


WORKFLOWS = Path(__file__).resolve().parent / 'comfyui'     # avatar_<name>.json, AVATAR_WORKFLOW=<name>
H3_LICENSE = 'https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE'


def workflow_names():
    return sorted(f.stem.removeprefix('avatar_') for f in WORKFLOWS.glob('avatar_*.json'))


def workflow_path():
    """AVATAR_WORKFLOW: a name (comfyui/avatar_<name>.json) or the path of a workflow."""
    w = E('AVATAR_WORKFLOW') or 'longcat'
    return WORKFLOWS / f'avatar_{w}.json' if re.fullmatch(r'[\w-]+', w) else Path(w).expanduser()


def avatar_profile(wf):
    """What the model of a workflow can do: MiniMax H3 is trained on clips of 124 to 362 frames at 24 fps
    (5.2 to 15 s) -> {'name', 'chunk' (s), 'max' (s, 0 = no limit), 'min' (s: a shorter piece is animated
    with silence after its speech, the clip cut again), 'offset' (s)}. The offset keeps picture and sound as
    in the video the workflow saves itself, which is how it looks in ComfyUI: H3 Audio Drive returns the
    sound audio_offset_frames (at 24 fps) later than the picture, so the avatar comes that much earlier."""
    lag = next((n['inputs'].get('audio_offset_frames') for n in wf.values()
                if n['class_type'].startswith('H3AudioDrive')), 0)
    offset = 0.0 if isinstance(lag, bool) or not isinstance(lag, (int, float)) else 0.0 - lag / 24
    if any(n['class_type'].startswith(('MiniMaxH3', 'H3Audio')) for n in wf.values()):
        return {'name': 'MiniMax H3', 'chunk': 14.0, 'max': 15.0, 'min': 5.16, 'offset': offset}
    return {'name': '', 'chunk': 120.0, 'max': 0.0, 'min': 0.0, 'offset': offset}


def load_workflow():
    """AVATAR_WORKFLOW, a ComfyUI workflow in API format -> {wf, img (photo node), aud (speech node), seeds
    ((node, input) of every seed), key (cache key), profile}. The photo goes into the node titled "digilector
    image", else into the only LoadImage node, the speech into the node titled "digilector audio", else into the
    only LoadAudio node."""
    p = workflow_path()
    if not p.is_file():
        w = E('AVATAR_WORKFLOW')
        if w and re.fullmatch(r'[\w-]+', w):
            die(f"unknown avatar workflow {w!r} (AVATAR_WORKFLOW): {', '.join(workflow_names()) or 'none'} "
                f'(comfyui/avatar_<name>.json) or the path of a workflow in API format')
        die(f'ComfyUI workflow not found: {p} (AVATAR_WORKFLOW)')
    try:
        wf = json.loads(p.read_text(encoding='utf-8'))
    except (ValueError, UnicodeDecodeError) as ex:
        die(f'{p} is not JSON: {ex}')
    if isinstance(wf, dict) and 'nodes' in wf and 'links' in wf:
        die(f'{p} is a workflow in UI format: save it in ComfyUI with Workflow > Export (API)')
    if not (isinstance(wf, dict) and wf and all(isinstance(n, dict) and isinstance(n.get('class_type'), str)
                                                and isinstance(n.get('inputs'), dict) for n in wf.values())):
        die(f'{p} is not a ComfyUI workflow in API format (Workflow > Export (API))')

    def node(what, cls, key):
        titled = [k for k, n in wf.items() if title(n) == f'digilector {what}']
        found = titled or [k for k, n in wf.items() if n['class_type'] == cls]
        if len(found) != 1:
            die(f'{p}: {"no" if not found else "more than one"} {cls} node - give the one for the '
                f'{"photo" if what == "image" else "speech"} the title "digilector {what}"')
        if not isinstance(wf[found[0]]['inputs'].get(key), str):
            die(f'{p}: node {found[0]} ({wf[found[0]]["class_type"]}) has no input "{key}" for a file name')
        return found[0]
    img, aud = node('image', 'LoadImage', 'image'), node('audio', 'LoadAudio', 'audio')
    # cache key: what changes the video - not the titles, not the example files the workflow was saved with
    plain = json.loads(json.dumps({k: {'class_type': n['class_type'], 'inputs': n['inputs']} for k, n in wf.items()}))
    plain[img]['inputs']['image'] = plain[aud]['inputs']['audio'] = ''
    seeds = [(k, x) for k, n in wf.items() for x in ('seed', 'noise_seed')
             if isinstance(n['inputs'].get(x), int) and not isinstance(n['inputs'][x], bool)]
    return {'wf': wf, 'img': img, 'aud': aud, 'seeds': seeds,
            'key': hsh(json.dumps(plain, sort_keys=True)), 'profile': avatar_profile(wf)}


def title(n):
    return str(((n or {}).get('_meta') or {}).get('title', '')).strip().lower()


def comfy_url():
    return E('COMFY_URL', 'http://127.0.0.1:8188').rstrip('/')


def comfy_http(path, body=None, timeout=30, data=None, ctype='application/json'):
    """Request to ComfyUI -> (status, data). HTTP errors are returned, no connection raises OSError."""
    if body is not None:
        data = json.dumps(body).encode()
    req = urllib.request.Request(comfy_url() + path, data=data)
    if data is not None:
        req.add_header('content-type', ctype)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as ex:
        return ex.code, ex.read()
    except http.client.HTTPException as ex:
        raise OSError(f'{type(ex).__name__}: {ex}') from ex


def comfy_up():
    try:
        return comfy_http('/system_stats', timeout=3)[0] == 200
    except OSError:
        return False


def comfy_upload(name, data):
    """A file into ComfyUI's input/digilector/ (POST /upload/image takes any file) -> the name a LoadImage
    or LoadAudio node takes."""
    b = secrets.token_hex(16)
    body = b''.join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                    for k, v in (('type', 'input'), ('subfolder', 'digilector'), ('overwrite', 'true')))
    body += (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
             'Content-Type: application/octet-stream\r\n\r\n').encode() + data + f'\r\n--{b}--\r\n'.encode()
    try:
        code, resp = comfy_http('/upload/image', data=body, ctype=f'multipart/form-data; boundary={b}', timeout=300)
    except OSError as ex:
        die(f'ComfyUI not reachable ({comfy_url()}): {ex}')
    try:
        r = json.loads(resp)
        return f"{r['subfolder']}/{r['name']}" if r.get('subfolder') else r['name']
    except (ValueError, KeyError, TypeError, AttributeError):
        die(f'ComfyUI refused the upload of {name}: HTTP {code}: {resp[:300]!r}')


# where the nodes of the shipped workflows come from (prefix of the class name)
NODE_PACKS = (('LongCatAvatar', 'the node pack "LongCat Avatar Native" (ComfyUI-Manager)'),
              ('H3Audio', 'the node pack comfyui-h3-audio-drive-auto (git clone into ComfyUI/custom_nodes, '
                          'see README)'),
              ('MiniMaxH3', 'the MiniMax H3 nodes (update ComfyUI)'))


def comfy_problem(data):
    """Answer of a refused POST /prompt ({"error": ..., "node_errors": ...}) -> readable text with a hint."""
    try:
        r = json.loads(data)
    except ValueError:
        r = None
    if not isinstance(r, dict):
        return data[:300].decode('utf-8', 'replace').strip() or '(empty answer)'
    def text(e):
        return f"{e.get('message') or ''} ({e['details']})".strip() if e.get('details') else str(e.get('message') or '')
    err, lines, types = r.get('error'), [], set()
    if isinstance(err, dict):
        lines.append(text(err))
        types.add(err.get('type'))
    elif err:
        lines.append(str(err))
    for nid, ne in (r.get('node_errors') or {}).items():
        if not isinstance(ne, dict):
            continue
        for e in ne.get('errors') or []:
            if isinstance(e, dict):
                lines.append(f"node {nid} ({ne.get('class_type', '?')}): {text(e)[:400]}")
                types.add(e.get('type'))
    msg = '\n'.join(x for x in lines if x) or '(no details)'
    # older ComfyUI: "node X does not exist", newer: type missing_node_type, "... may not be installed"
    if 'missing_node_type' in types or 'does not exist' in msg or 'not be installed' in msg:
        need = [what for prefix, what in NODE_PACKS if prefix in msg]
        msg += ('\n-> ComfyUI lacks ' + ' and '.join(need) if need else
                '\n-> a node pack is missing in ComfyUI (install it, e.g. with the ComfyUI-Manager)')
        msg += ', restart ComfyUI afterwards'
    elif 'value_not_in_list' in types or 'not in' in msg:
        msg += '\n-> a model file is missing in ComfyUI/models or has another name, see README (Avatar)'
    return msg


def comfy_failure(st, what):
    """Status of a failed prompt -> message."""
    for m in st.get('messages') or []:
        if not (isinstance(m, list) and len(m) == 2 and isinstance(m[1], dict)):
            continue
        ev, d = m
        if ev == 'execution_error':
            msg = ': '.join(str(x) for x in (d.get('exception_type'), d.get('exception_message')) if x).strip()
            hint = ('\n-> VRAM in use? Is another GPU service still running (e.g. an LLM)?'
                    if 'out of memory' in msg.lower() else '')
            return f"ComfyUI failed on {what}: node {d.get('node_id')} ({d.get('node_type')}): {msg[:1500]}{hint}"
        if ev == 'execution_interrupted':
            return f'ComfyUI interrupted the job for {what} (cancelled in ComfyUI?)'
    return f"ComfyUI failed on {what} ({st.get('status_str')})"


def comfy_wait(pid, what):
    """Until ComfyUI has run the prompt -> its history entry. Aborts if it failed or ComfyUI lost it."""
    pause, lost, down = 0.25, 0, None
    while True:
        try:
            code, data = comfy_http(f'/history/{pid}')
            entry = json.loads(data).get(pid) if code == 200 else None
            if not entry:            # queued or running - or gone (ComfyUI restarted, queue cleared)
                code, data = comfy_http('/queue')
                q = json.loads(data) if code == 200 else {}
                ids = [x[1] for k in ('queue_running', 'queue_pending') for x in q.get(k) or [] if len(x) > 1]
                lost = 0 if pid in ids else lost + 1
            down = None
        except (OSError, ValueError, AttributeError, TypeError) as ex:
            down = down or time.time()
            if time.time() - down > 120:
                die(f'ComfyUI stopped answering ({comfy_url()}) while it animated {what}: {ex}')
            entry = None
        if entry:
            break
        if lost >= 3:
            die(f'ComfyUI lost the job for {what} (restarted?)')
        time.sleep(pause)
        pause = min(2.0, pause * 1.5)
    st = entry.get('status') or {}
    if st.get('status_str', 'success') != 'success':
        die(comfy_failure(st, what))
    return entry


def comfy_cancel(pid):
    """Take the prompt out of ComfyUI's queue, interrupt it if it runs (only this one), best effort."""
    try:
        comfy_http('/queue', {'delete': [pid]}, timeout=5)
        code, data = comfy_http('/queue', timeout=5)
        if code == 200 and pid in [x[1] for x in json.loads(data).get('queue_running') or [] if len(x) > 1]:
            comfy_http('/interrupt', {'prompt_id': pid}, timeout=5)
            log('   ComfyUI job interrupted')
    except (OSError, ValueError, AttributeError, TypeError):
        pass


def comfy_run(job, what):
    """Queue a workflow and wait until ComfyUI has run it -> its history entry. Ctrl+C or a cancel in the
    web UI takes it out of ComfyUI's queue again."""
    pid = str(uuid.uuid4())           # known before ComfyUI answers: a cancel can always reach it
    try:
        try:
            code, data = comfy_http('/prompt', {'prompt': job, 'client_id': 'digilector', 'prompt_id': pid})
        except OSError as ex:
            die(f'ComfyUI not reachable ({comfy_url()}): {ex}')
        if code != 200:
            die(f'ComfyUI refused the workflow {workflow_path().name} (HTTP {code}): {comfy_problem(data)}')
        try:
            pid = str(json.loads(data).get('prompt_id') or pid)
        except (ValueError, AttributeError):
            pass
        return comfy_wait(pid, what)
    except KeyboardInterrupt:
        comfy_cancel(pid)
        raise


def comfy_output(entry, wf):
    """The video in a history entry: saved by the node titled "digilector video", else the first video
    saved to ComfyUI's output folder (Save Video, Video Combine), else a preview."""
    found = []
    for nid, out in (entry.get('outputs') or {}).items():
        mine = title(wf.get(nid)) == 'digilector video'
        for v in out.values() if isinstance(out, dict) else []:
            for f in v if isinstance(v, list) else []:
                if isinstance(f, dict) and str(f.get('filename', '')).lower().endswith(VIDEO_EXT):
                    found.append(((not mine, f.get('type') != 'output', len(found)), f))
    if not found:
        die(f'the ComfyUI workflow {workflow_path().name} saved no video: it needs a Save Video (or Video '
            'Combine) node at the end')
    return min(found, key=lambda x: x[0])[1]


def comfy_download(f, dest):
    q = urlencode({'filename': f['filename'], 'subfolder': f.get('subfolder', ''), 'type': f.get('type', 'output')})
    tmp = dest.with_name(f'{dest.name}.{os.getpid()}.tmp')
    try:
        with urllib.request.urlopen(f'{comfy_url()}/view?{q}', timeout=300) as r, open(tmp, 'wb') as fh:
            shutil.copyfileobj(r, fh, 1 << 20)
        tmp.replace(dest)            # only complete videos in the cache
    except OSError as ex:
        die(f"could not fetch {f['filename']} from ComfyUI: {ex}")
    finally:
        tmp.unlink(missing_ok=True)


def comfy_free():
    """Ask ComfyUI to unload its models (POST /free): audilekt needs nearly all of the VRAM."""
    try:
        if comfy_http('/free', {'unload_models': True, 'free_memory': True})[0] == 200:
            log('   ComfyUI models unloaded')
    except OSError:
        pass


SCREENS = {'green': (0, 255, 0), 'blue': (0, 0, 255)}     # AVATAR_KEY: the color behind a cut-out photo


def avatar_key():
    k = (E('AVATAR_KEY') or 'auto').strip().lower()
    if k not in ('auto', 'off', *SCREENS):
        die(f"AVATAR_KEY must be auto, {', '.join(SCREENS)} or off, not {E('AVATAR_KEY')!r}")
    return k


def dominance(p, c):
    """How far channel c of an RGB color stands above the other two (green screen: G - max(R, B))."""
    return p[c] - max(v for i, v in enumerate(p) if i != c)


def cutout(photo):
    """The photo as RGBA if it has a transparent background (a cut-out person), else None."""
    from PIL import Image, ImageOps
    try:
        with Image.open(photo) as im:
            if not (im.mode in ('RGBA', 'LA', 'PA') or 'transparency' in im.info):
                return None
            rgba = ImageOps.exif_transpose(im).convert('RGBA')     # turned like ComfyUI's Load Image does
    except (OSError, ValueError) as ex:
        die(f'cannot read the avatar photo {photo}: {ex}')
    hist = rgba.getchannel('A').histogram()
    return rgba if sum(hist[:128]) >= 0.02 * sum(hist) else None   # else (almost) all opaque: its own background


def on_screen(photo, screen):
    """A cut-out photo in front of the screen color -> PNG."""
    from PIL import Image
    rgba = cutout(photo)
    flat = Image.new('RGBA', rgba.size, SCREENS[screen] + (255,))
    flat.alpha_composite(rgba)
    buf = io.BytesIO()
    flat.convert('RGB').save(buf, 'PNG')
    return buf.getvalue()


def avatar_photo(photo):
    """The photo as ComfyUI gets it -> {name, data() (its bytes), pkey (cache key), screen (None, 'green' or 'blue')}.
    A cut-out photo (transparent background) is put in front of a screen of one color that avatar_keyer keys out
    of the animated video again: green, or blue if more of the person is greenish than bluish (AVATAR_KEY=auto).
    Other photos, and every photo with AVATAR_KEY=off, go as they are."""
    want, pkey = avatar_key(), fhash(photo)
    rgba = None if want == 'off' else cutout(photo)
    if rgba is None:
        return {'name': pkey + photo.suffix.lower(), 'data': photo.read_bytes, 'pkey': pkey, 'screen': None}
    screen = want
    if want == 'auto':
        rgba.thumbnail((128, 128))
        raw = rgba.tobytes()
        person = [tuple(raw[i:i + 3]) for i in range(0, len(raw), 4) if raw[i + 3] >= 128]

        def risk(c):                         # share of the person that a screen of channel c would eat into
            return sum(1 for p in person if dominance(p, c) > 30) / max(1, len(person))
        screen = 'green' if risk(1) <= max(0.01, risk(2)) else 'blue'
    pkey = hsh(pkey, 'screen', screen)
    return {'name': pkey + '.png', 'data': lambda: on_screen(photo, screen), 'pkey': pkey, 'screen': screen}


def clip_size(f):
    """Width and height of the video f, rounded down to even numbers (as the avatar track has them)."""
    wh = run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
              '-of', 'csv=p=0', f]).strip().split('\n')[0].split(',')
    try:
        return tuple(int(v) // 2 * 2 for v in wh[:2])
    except ValueError:
        die(f'no video in {f}')


def video_seconds(f):
    """How long the video f is (s), 0.0 if ffprobe cannot tell."""
    dur = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]).strip()
    return float(dur) if re.fullmatch(r'[\d.]+', dur) else 0.0


def video_frame(f, at, w, h):
    """The frame of the video f at second `at`, scaled to w x h -> PIL RGB image, None if there is none."""
    from PIL import Image
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{at:.3f}', '-i', str(f), '-frames:v', '1',
                          '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         capture_output=True).stdout
    return Image.frombytes('RGB', (w, h), raw) if len(raw) == w * h * 3 else None


def screen_dom(im, c):
    """How strongly channel c, the screen's, dominates in every pixel of the image im -> 'L' (0 where it does not)."""
    from PIL import ImageChops
    ch = im.split()
    return ImageChops.subtract(ch[c], ImageChops.lighter(*(ch[i] for i in range(3) if i != c)))


def screen_level(doms, dn):
    """The screen's dominance as the model drew it: the median of the pixels with 45 % of the nominal one (dn) or
    more in the dominance images doms; dn if there are none."""
    hist = [sum(x) for x in zip(*(d.histogram() for d in doms))] if doms else []
    lit, acc = hist[round(0.45 * dn):], 0
    for v, k in enumerate(lit):
        acc += k
        if acc >= sum(lit) / 2 > 0:
            return v + round(0.45 * dn)
    return dn


def widen(mask, r):
    """The white of a mask ('L') widened by about r px."""
    from PIL import ImageFilter
    return mask.filter(ImageFilter.GaussianBlur(r / 2)).point(lambda v: 255 if v > 6 else 0)


def screen_left(f, screen):
    """How much of the screen an animated piece f keeps away from the person - the person as its first frame shows
    it, where the model starts from the photo, widened by a twelfth of the height: of the rest, the share that still
    is the screen at a quarter, half and three quarters of the piece, the least of them; 1.0 if it cannot tell."""
    from PIL import ImageChops
    c = 1 if screen == 'green' else 2
    dn, (w, h) = dominance(SCREENS[screen], c), clip_size(f)
    first = video_frame(f, 0, w, h)
    if first is None:
        return 1.0
    d0 = screen_dom(first, c)
    level = screen_level([d0], dn)
    away = widen(d0.point(lambda v: 255 if v < 0.25 * level else 0), h / 12).point(lambda v: 255 - v)
    n, left, dur = away.histogram()[255], 1.0, video_seconds(f)
    if n < 0.02 * w * h:
        return 1.0
    for u in (0.25, 0.5, 0.75):
        im = video_frame(f, dur * u, w, h)
        if im is not None:
            kept = screen_dom(im, c).point(lambda v: 255 if v >= 0.45 * level else 0)
            left = min(left, ImageChops.multiply(kept, away).histogram()[255] / n)
    return left


def avatar_keyer(pieces, screen, work):
    """Key the screen out of the avatar. Up to twelve pieces show where the person is: in the first frame of each,
    where the model starts from the photo, what is clearly not the screen, and what is joined to that in the frames
    at a quarter, half and three quarters of it, up to a twelfth of the height away (the head turned); around it a
    margin of about a twentieth of the height, soft at its edge: WORK/key_matte.png. Outside of it nothing of the
    avatar shows, whatever the model drew into the background there (a spot, a shadow, a light, a whole other
    background). The background outside of it gives the screen as the model drew it: its color (the median) and how
    far its darker parts go; two 3D LUTs for ffmpeg: WORK/key_alpha.cube, the alpha from how strongly the screen's
    channel dominates a color (fully transparent from where nearly all of that background is, 50 to 70 % of the
    screen's dominance; opaque below 12 %), and WORK/key_color.cube, the colors without the screen's share at the
    soft edges (unmixed) and without the screen's color spilled on the person -> {'alpha', 'color', 'matte'}, file
    names in WORK."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    c, nominal = (1 if screen == 'green' else 2), SCREENS[screen]
    dn, (w, h) = dominance(nominal, c), clip_size(pieces[0]['file'])
    frames, first = [], []
    for p in pieces[::max(1, -(-len(pieces) // 12))][:12]:
        dur = video_seconds(p['file'])
        for u in (0, 0.25, 0.5, 0.75):
            im = video_frame(p['file'], dur * u, w, h)
            if im is not None:
                frames.append(im)
                first.append(not u)

    def share(hist, q):                      # the value below which the share q of a histogram lies
        n, acc = sum(hist), 0
        for v, k in enumerate(hist):
            acc += k
            if acc >= q * n:
                return v
        return len(hist) - 1
    doms = [screen_dom(f, c) for f in frames]
    level = screen_level(doms, dn)
    region, core = Image.new('L', (w, h)), Image.new('L', (w, h))
    for d, f0 in zip(doms, first):           # clearly not the screen: in any frame, in a first frame
        m = d.point(lambda v: 255 if v < 0.25 * level else 0)
        region = ImageChops.lighter(region, m)
        core = ImageChops.lighter(core, m) if f0 else core
    if not core.getbbox():                   # no first frame to go by: the person may be anywhere
        region = Image.new('L', (w, h), 255)
    else:                                    # the person: as it starts, and what is joined to it near it in any frame
        region = ImageChops.multiply(region, widen(core, h / 12))
        px = region.load()
        for i, v in enumerate(core.tobytes()):
            if v and px[i % w, i // w] == 255:
                ImageDraw.floodfill(region, (i % w, i // w), 128)
        region = region.point(lambda v: 255 if v == 128 else 0)
    matte = region.filter(ImageFilter.GaussianBlur(h / 40)).point(lambda v: min(255, v * 12))
    far = matte.point(lambda v: 255 if v == 0 else 0)
    room = far.histogram()[255]              # the background away from the person, if there is enough of it
    if room < 0.02 * w * h:
        far = Image.new('L', (w, h), 255)
    near = [ImageChops.multiply(far, d.point(lambda v: 255 if v >= 0.45 * dn else 0)) for d in doms]
    cols = [sum(x) for x in zip(*(f.histogram(mask=m) for f, m in zip(frames, near)))] if frames else [0] * 768
    n = sum(cols[256:512])
    key = tuple(share(cols[i * 256:(i + 1) * 256], 0.5) for i in range(3)) if n else nominal
    if n < (0.2 * room if room >= 0.02 * w * h else 0.05 * w * h) * len(frames) or dominance(key, c) < 80:
        log(f'   WARNING: hardly any {screen} left behind the animated avatar (did the model change the background?): '
            'parts of it may stay visible')
        key = nominal
    dk = dominance(key, c)
    back = [sum(x) for x in zip(*(d.histogram(mask=far) for d in doms))] if room >= 0.02 * w * h else []
    lo, hi, k = 0.12 * dk, min(0.7 * dk, max(0.5 * dk, share(back, 0.05) if sum(back) else 0.7 * dk)), 33
    alpha, color = [f'LUT_3D_SIZE {k}\n'], [f'LUT_3D_SIZE {k}\n']

    def despill(f):
        f = list(f)
        f[c] = min(f[c], max(v for i, v in enumerate(f) if i != c))
        return f
    for b in range(k):                       # .cube: red changes fastest
        for g in range(k):
            for r in range(k):
                p = (r * 255 / (k - 1), g * 255 / (k - 1), b * 255 / (k - 1))
                u = min(1.0, max(0.0, (dominance(p, c) - lo) / (hi - lo)))
                a = 1 - u * u * (3 - 2 * u)
                f = despill(p)
                if a > 0:                    # an edge pixel is a * person + (1 - a) * screen: take the screen out
                    m = [min(255.0, max(0.0, (p[i] - (1 - a) * key[i]) / a)) for i in range(3)]
                    wt = min(1.0, a / 0.3)   # nearly transparent: too little left to unmix reliably
                    f = despill([wt * m[i] + (1 - wt) * f[i] for i in range(3)])
                alpha.append(f'{a:.4f} {a:.4f} {a:.4f}\n')
                color.append(' '.join(f'{v / 255:.4f}' for v in f) + '\n')
    write_atomic(work / 'key_alpha.cube', ''.join(alpha))
    write_atomic(work / 'key_color.cube', ''.join(color))
    tmp = work / f'key_matte.{os.getpid()}.png'
    matte.save(tmp)
    tmp.replace(work / 'key_matte.png')
    log(f"   avatar background keyed out: {screen} screen, drawn as #{''.join(f'{v:02X}' for v in key)}, "
        f"transparent from {100 * hi / dk:.0f} % of its {screen}; nothing of it shows away from the person")
    return {'alpha': 'key_alpha.cube', 'color': 'key_color.cube', 'matte': 'key_matte.png'}


def cut_frames(times, nframes, limit, most=0):
    """Where the speech of a slide longer than `limit` frames is cut for the avatar: in the middle of
    pauses between sentences, into pieces of about equal length. A piece still longer than `most` frames
    (one long sentence; the model cannot make longer clips) is cut into equal parts -> frame numbers
    within the slide."""
    cuts = []
    if 0 < limit < nframes and len(times) > 1:
        pauses = [round((a[1] + b[0]) / 2 * FPS) for a, b in zip(times, times[1:])]
        k = -(-nframes // limit)
        for j in range(1, k):
            left = [c for c in pauses if c > (cuts[-1] if cuts else 0)]
            if not left:
                break
            cuts.append(min(left, key=lambda c: abs(c - j * nframes / k)))
    if most > 0:
        edges, cuts = [0, *cuts, nframes], []
        for a, b in zip(edges, edges[1:]):
            n = -(-(b - a) // most)
            cuts += [a + (b - a) * j // n for j in range(1, n)] + [b]
        cuts.pop()
    return cuts


def seconds(k, default):
    try:
        return float(E(k) or default)
    except ValueError:
        die(f'{k} must be a number of seconds, not {E(k)!r}')


def avatar_pieces(items, narration, prof):
    """The narration in pieces for ComfyUI: one per slide, slides longer than AVATAR_CHUNK seconds cut in
    pauses, none longer than the model can animate, none shorter (silence appended) -> [{slide, frame
    (first frame in the video), n (frames), pcm, quiet (frames without speech at its start and at its end)}]."""
    chunk = seconds('AVATAR_CHUNK', prof['chunk'])
    if prof['max'] and chunk > prof['max']:
        log(f"   AVATAR_CHUNK={chunk:g}: {prof['name']} animates at most {prof['max']:g} s at once, "
            f"pieces of up to {prof['max']:g} s")
        chunk = prof['max']
    limit, most, least = round(chunk * FPS), round(prof['max'] * FPS), round(prof['min'] * SR) * 2
    out, f0 = [], 0
    for it, audio in zip(items, narration):
        cuts = [0, *cut_frames(it['times'], it['nframes'], limit, most), it['nframes']]
        speech = [(int(t0 * FPS), math.ceil(t1 * FPS)) for t0, t1 in it['times']]
        for a, b in zip(cuts, cuts[1:]):
            pcm = audio[a * SPF * 2:b * SPF * 2]
            said = [(max(a, s0), min(b, s1)) for s0, s1 in speech if s0 < b and s1 > a]
            out.append({'slide': it['idx'], 'frame': f0 + a, 'n': b - a,
                        'pcm': pcm + bytes(max(0, least - len(pcm))),
                        'quiet': (said[0][0] - a, b - said[-1][1]) if said else (b - a, b - a)})
        f0 += it['nframes']
    return out


def avatar_retries():
    """AVATAR_RETRY -> how often a piece of a cut-out photo whose screen the model replaced (a background of its own,
    a slide, a room) is animated again with another seed (2; 0: never)."""
    v = (E('AVATAR_RETRY') or '2').strip()
    if not re.fullmatch(r'\d', v):
        die(f"AVATAR_RETRY must be a number from 0 to 9, not {E('AVATAR_RETRY')!r}")
    return int(v)


def avatar_seed():
    """AVATAR_SEED -> None: every piece the seed saved in the workflow (workflow); else what the seeds of the
    pieces come from besides the pieces themselves: '' (default) or a number, another one for another take."""
    s = (E('AVATAR_SEED') or '').strip()
    if s.lower() == 'workflow':
        return None
    if s and not re.fullmatch(r'\d{1,18}', s):
        die(f"AVATAR_SEED must be a number or workflow, not {E('AVATAR_SEED')!r}")
    return s


def make_avatar(look, items, narration, work, wfl):
    """ComfyUI animates the photo (look, see avatar_photo) with every piece of the narration; cached in WORK/avatar
    by workflow, photo and speech, so a changed slide only costs its own pieces -> the pieces with their video.
    Every piece has a seed of its own (AVATAR_SEED, see avatar_seed)."""
    wf, img, aud, wkey = wfl['wf'], wfl['img'], wfl['aud'], wfl['key']
    pieces = avatar_pieces(items, narration, wfl['profile'])
    d = work / 'avatar'
    d.mkdir(exist_ok=True)
    pkey = look['pkey']
    base = avatar_seed() if wfl['seeds'] else None
    for p in pieces:
        p['key'] = hsh(wkey, pkey, hashlib.sha1(p['pcm']).hexdigest(), *(['seed', base] if base is not None else []))
        p['seed'] = int(p['key'], 16) % 2_000_000_000 if base is not None else None   # room for seed + segment
        p['file'] = next((f for f in (d / (p['key'] + x) for x in VIDEO_EXT) if f.is_file()), None)
        if p['file']:
            os.utime(p['file'])      # in use: the housekeeping of the web UI keeps it
    own = next((wf[n]['inputs'][k] for n, k in wfl['seeds']), '')        # AVATAR_SEED=workflow

    def seed(p):                             # the seed the piece was animated with: another one for another take
        f = d / (p['key'] + '.seed')
        if f.is_file():
            os.utime(f)
            return f.read_text().strip()
        return own if p['seed'] is None else p['seed']

    def listed():
        (work / 'avatar.tsv').write_text('piece\tslide\tt_start\tt_end\tkey\tseed\n' + ''.join(
            f"{i}\t{p['slide']}\t{p['frame'] / FPS:.2f}\t{(p['frame'] + p['n']) / FPS:.2f}\t{p['key']}\t{seed(p)}\n"
            for i, p in enumerate(pieces, 1)), encoding='utf-8')
    listed()
    todo = [p for p in pieces if p['file'] is None]
    if not todo:
        return pieces
    tries = avatar_retries() if look['screen'] and base is not None else 0
    log(f'   {len(todo)} avatar pieces to animate ({len(pieces) - len(todo)} cached), '
        f"{sum(p['n'] for p in todo) / FPS / 60:.1f} min of speech")
    if E('TTS', 'speech') == 'speech' and not RELEASED:     # e.g. all sentences cached, or TTS_RELEASE=0
        tts_release(before='ComfyUI')
    srv = E('COMFY_SERVER')
    if not srv and not comfy_up():
        die(f'no ComfyUI answers at {comfy_url()}: start ComfyUI or set COMFY_SERVER to its start command')
    with managed('COMFY', srv, E('COMFY_SERVER_CWD'), comfy_up, work):
        try:
            photo_name = comfy_upload(look['name'], look['data']())
            tick = progress(len(todo), 'avatar', every=1)
            for p in todo:
                job = json.loads(json.dumps(wf))
                job[img]['inputs']['image'] = photo_name
                job[aud]['inputs']['audio'] = comfy_upload(p['key'] + '.wav', wav_bytes(p['pcm']))
                for n, k in wfl['seeds'] if p['seed'] is not None else ():
                    job[n]['inputs'][k] = p['seed']
                what = f"slide {p['slide']} at {clock(p['frame'] / FPS)}"
                f = comfy_output(comfy_run(job, what), wf)
                p['file'] = d / (p['key'] + Path(f['filename']).suffix.lower())
                comfy_download(f, p['file'])
                (d / (p['key'] + '.seed')).unlink(missing_ok=True)
                kept, t = screen_left(p['file'], look['screen']) if tries else 1.0, 0
                while kept < 0.5 and t < tries:      # the model replaced the screen: another take, the best one stays
                    t += 1
                    other = (p['seed'] + t * 7_919_993) % 2_000_000_000
                    log(f"   {what}: the model replaced the {look['screen']} screen ({kept:.0%} of it left), "
                        f'animating it again with another seed ({t} of {tries})')
                    for n, k in wfl['seeds']:
                        job[n]['inputs'][k] = other
                    f = comfy_output(comfy_run(job, f'{what}, again'), wf)
                    again = d / f"{p['key']}.again{Path(f['filename']).suffix.lower()}"
                    comfy_download(f, again)
                    left = screen_left(again, look['screen'])
                    if left > kept:
                        write_atomic(d / (p['key'] + '.seed'), str(other))
                        p['file'].unlink(missing_ok=True)
                        p['file'], kept = again.replace(d / (p['key'] + Path(f['filename']).suffix.lower())), left
                    else:
                        again.unlink(missing_ok=True)
                if kept < 0.5:
                    log(f"   WARNING: {what}: the model replaced the {look['screen']} screen in every take ({kept:.0%} "
                        'of it left): close to the person it may show; another AVATAR_SEED gives other takes')
                tick()
        finally:                     # after a failure as well: the next run needs the VRAM for audilekt
            if E('COMFY_RELEASE', '1') == '1':
                comfy_free()
    listed()
    return pieces


def avatar_track(pieces, work, venc, prof):
    """The avatar as one take: a clip per piece at the frame rate of the video, exactly as long as its speech and
    AVATAR_OFFSET seconds later -> list for ffmpeg's concat demuxer. Around every cut, inside the pause there,
    the end of the one piece fades into the start of the next (AVATAR_FADE seconds, at least two frames), and
    where the offset leaves room the previous piece goes on (its clip runs past its speech, else its last frame is
    held) rather than the next one waiting on its first frame."""
    shift = round(seconds('AVATAR_OFFSET', prof['offset']) * FPS)
    half = max(0.0, seconds('AVATAR_FADE', 0.4)) * FPS / 2
    d = work / 'avatar_clips'
    d.mkdir(exist_ok=True)
    w, h = clip_size(pieces[0]['file'])
    starts = [p['frame'] + shift for p in pieces]       # frame of the video that shows a clip's first frame
    total = pieces[-1]['frame'] + pieces[-1]['n']
    fades, end = [None], 0                  # fades[i]: frames [a, b) of the video where clip i-1 fades into clip i
    for i in range(1, len(pieces)):
        if half <= 0:
            fades.append(None)
            continue
        lo = max(1, min(round(half), pieces[i - 1]['quiet'][1], pieces[i - 1]['n'] // 3))
        hi = max(1, min(round(half), pieces[i]['quiet'][0], pieces[i]['n'] // 3))
        a, b = max(end, starts[i] - lo, 0), min(starts[i] + hi, total)
        fades.append((a, b) if a < b else None)
        end = max(end, b)

    def plan(k):
        """The frames of the clip of piece k in runs [what, t0, t1) (frames of the video): ('one', j) shows clip j,
        ('mix', i) fades clip i-1 into clip i."""
        runs = []
        for t in range(pieces[k]['frame'], pieces[k]['frame'] + pieces[k]['n']):
            j = max(0, bisect.bisect_right(starts, t) - 1)
            i = next((i for i in (j, j + 1) if 0 < i < len(pieces) and fades[i] and fades[i][0] <= t < fades[i][1]), 0)
            what = ('mix', i) if i else ('one', j)
            if runs and runs[-1][0] == what:
                runs[-1][2] = t + 1
            else:
                runs.append([what, t, t + 1])
        return runs

    def graph(k):
        """ffmpeg inputs and filter graph of the clip of piece k: frame i of clip j is shown at starts[j] + i, a
        clip holds its first frame before it and its last frame after it."""
        uses, segs = {}, []

        def take(j, t0, t1):
            uses.setdefault(j, []).append((t0 - starts[j], t1 - starts[j]))
            return f'p{j}_{len(uses[j]) - 1}'
        for n, ((kind, j), t0, t1) in enumerate(plan(k)):
            if kind == 'one':
                segs.append(f'[{take(j, t0, t1)}]null[s{n}]')
            else:                           # smoothstep from the earlier clip (A) to the later one (B)
                u = f'(N+{t0 - fades[j][0] + 0.5:g})/{fades[j][1] - fades[j][0]}'
                segs.append(f"[{take(j - 1, t0, t1)}][{take(j, t0, t1)}]blend=all_expr='A+(B-A)*{u}*{u}*(3-2*{u})'[s{n}]")
        ins, chains = [], []
        for x, (j, spans) in enumerate(sorted(uses.items())):
            if j > k:                       # only the start of a later clip is needed
                ins += ['-t', f'{max(i1 for _, i1 in spans) / FPS + 1:.3f}']
            ins += ['-i', pieces[j]['file']]
            outs = ''.join(f'[r{j}_{m}]' for m in range(len(spans)))
            chains.append(f'[{x}:v]fps={FPS},split={len(spans)}{outs}' if len(spans) > 1 else f'[{x}:v]fps={FPS}{outs}')
            for m, (i0, i1) in enumerate(spans):
                pre = max(0, -i0)
                chains.append(f'[r{j}_{m}]tpad=start={pre}:start_mode=clone:stop=-1:stop_mode=clone,'
                              f'trim=start_frame={i0 + pre}:end_frame={i1 + pre},setpts=PTS-STARTPTS,'
                              f'scale={w}:{h},setsar=1,format=yuv420p[p{j}_{m}]')
        return ins, ';'.join(chains + segs + [''.join(f'[s{n}]' for n in range(len(segs)))
                                             + f'concat=n={len(segs)}:v=1:a=0[v]'])
    short = []

    def clip(k):
        p = pieces[k]
        ins, g = graph(k)
        out = d / f"{hsh(g, [f.name for f in ins if isinstance(f, Path)], p['n'], venc, 'take1')}.mp4"
        if not out.exists():
            dur = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p['file']])
            if re.fullmatch(r'[\d.]+', dur.strip()) and float(dur) < p['n'] / FPS - 0.5:
                short.append(p)
            tmp = out.with_name(out.stem + '.tmp.mp4')
            run(['ffmpeg', '-y', '-v', 'error', *ins, '-filter_complex', g, '-map', '[v]', '-frames:v', p['n'],
                 *venc_args(venc, still=False), '-an', tmp])
            tmp.rename(out)
        return out
    with ThreadPoolExecutor(int(E('JOBS', '4'))) as ex:
        clips = list(ex.map(clip, range(len(pieces))))
    keep = {c.name for c in clips}
    for f in d.iterdir():
        if f.name not in keep:
            f.unlink()
    if short:                        # the clips are made in parallel: the first one in the video
        log(f'   WARNING: {len(short)} avatar piece{"s" * (len(short) != 1)} shorter than the speech, the last frame '
            f'is held (first: slide {min(short, key=lambda p: p["frame"])["slide"]}) - does the workflow follow the '
            'length of the audio?')
    lst = work / 'avatar.txt'
    lst.write_text(''.join(f"file '{c}'\n" for c in clips))
    return lst


# ---------------------------------------------------------------- main

def main():
    """Ctrl+C, kill, the end of the SSH session and a cancel in the web UI end the run cleanly: services
    started by digilector are stopped on the way out, TTS requests still in flight are not waited for."""
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if signal.getsignal(signal.SIGHUP) == signal.SIG_DFL:     # not under nohup
        signal.signal(signal.SIGHUP, signal.default_int_handler)
    try:
        run_deck()
    except KeyboardInterrupt:
        log('interrupted')
        os._exit(130)


def run_deck():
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
    avatar = avatar_kind()
    wfl = look = keyer = None
    if avatar == 'photo':            # check the workflow and the photo now, not after the TTS stage
        wfl = load_workflow()
        local_ok(comfy_url(), 'ComfyUI')
        prof = wfl['profile']
        seconds('AVATAR_CHUNK', 0)
        seconds('AVATAR_FADE', 0)
        avatar_seed()
        avatar_retries()
        look = avatar_photo(Path(E('AVATAR')).expanduser().resolve())
        log(f"   avatar: {workflow_path().name}" + (f" ({prof['name']})" if prof['name'] else ''))
        if look['screen']:
            log(f"   transparent background: animated in front of a {look['screen']} screen, keyed out again")
        off = seconds('AVATAR_OFFSET', prof['offset'])
        if off:
            log(f"   the avatar {abs(off):g} s {'later' if off > 0 else 'earlier'} than the speech")
        if prof['name'] == 'MiniMax H3':
            log('   NOTE: MiniMax H3 is under the MiniMax H3 Community License, which excludes the EU, the UK, '
                'South Korea and the US: neither the model nor the videos made with it may be used there; '
                f'commercial use may need a license from MiniMax. Check the license: {H3_LICENSE}')
    ns = 7 if avatar == 'photo' else 6

    log(f'1/{ns} reading PPTX')
    deck = extract_pptx(pptx)
    if a.notes:
        nf = read_notes_file(a.notes)
        for s in deck['slides']:
            s['notes'] = nf.get(s['idx'], '')
    (work / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False, indent=1))
    if stop == 'extract':
        return

    log(f'2/{ns} rendering + geometry')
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

    def px(b):                                # PDF points -> pixels of the video
        return [g['ox'] + b[0] * g['px'], g['oy'] + b[1] * g['py'], g['ox'] + b[2] * g['px'], g['oy'] + b[3] * g['py']]
    for sl, pi in pairs:
        plines = [{'b': px(ln['b']), 'n': norm(ln['raw']), 'raw': ln['raw'],
                   'w': [px(w) + w[4:] for w in ln['w']]} for ln in pages[pi]['lines']]
        els = build_elements(sl, g, plines, pngs[pi])
        if E('STYLE', 'box') in DOT_STYLES:
            add_image_parts(els, pngs[pi], g)
        som = None
        if want_som:
            som = dbg / f"s{sl['idx']:03d}.png"
            som_png(pngs[pi], els, g, som)
        sents = apply_markers(split_sentences(sl['notes']), els)
        items.append({'idx': sl['idx'], 'png': pngs[pi], 'els': els, 'sents': sents, 'som': som, 'plines': plines})
    (work / 'elements.json').write_text(json.dumps(
        [{'slide': it['idx'], 'elements': it['els'], 'sentences': it['sents']} for it in items],
        ensure_ascii=False, indent=1, default=str))

    log(f'3/{ns} matching sentences -> elements')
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
            # audilekt still holds the VRAM from an earlier run: free it before the LLM starts
            free = (lambda: tts_release(before='the LLM')) if E('TTS', 'speech') == 'speech' else None
            with managed('LLM', srv, E('LLM_SERVER_CWD'), llm_up, work, before_start=free):
                if LLM_MODEL or llm_ready():
                    tick = progress(len(miss), 'LLM')
                    for it in miss:
                        r = llm_map(it['idx'], it['els'], [t for t, _ in it['sents']], g,
                                    it['som'] if E('LLM_VISION') == '1' else None)
                        if r is not None:
                            write_atomic(ckey(it), json.dumps(r))
                            llm_res[it['idx']] = r
                        tick()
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

    log(f'4/{ns} TTS')
    if E('TTS', 'speech') == 'speech':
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
        it['nframes'], it['times'], it['dur'], it['start'] = n, times, n / FPS, gt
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
                               [int(v) for v in el['box']], el['kind'],
                               [[int(v) for v in b] for b in el.get('parts', [])]])
    warned = tts_warnings(items, paths, work)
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
        if warned:
            log(warned)
        return

    venc = pick_venc()
    track = None
    if avatar == 'photo':
        log(f'5/{ns} animating the avatar')
        pieces = make_avatar(look, items, narration, work, wfl)
        track = avatar_track(pieces, work, venc, wfl['profile'])
        if look['screen']:
            keyer = avatar_keyer(pieces, look['screen'], work)

    log(f'{ns - 1}/{ns} rendering slide clips')
    dot, at, appear = make_dot(work), None, None
    if E('STYLE', 'box') in DOT_STYLES:        # the laser dot: one path over the whole video
        at, appear = dot_plan(items, g, work)
    cdir = work / 'clips'
    cdir.mkdir(exist_ok=True)
    jobs = []
    for it in items:
        cmds = dot_cmds(at, it) if at else None
        fade = (round(appear - it['start'], 3) if cmds and appear is not None
                and it['start'] <= appear < it['start'] + it['dur'] else None)
        key = hsh(fhash(it['png']), json.dumps(it['segs']), it['nframes'], W, H, FPS, venc, BG, hsh(cmds), fade,
                  *[E(k) for k in ('STYLE', 'HL_PAD', 'HL_COLOR', 'HL_FILL', 'HL_T', 'SPOT_A', 'DOT_SIZE', 'CQ',
                                   'CRF')])
        jobs.append((it['png'], it['segs'], it['nframes'], cdir / f"s{it['idx']:03d}_{key}.mp4", g, venc, dot, cmds,
                     fade))
    tick = progress(len(jobs), 'clips')

    def clip(job):
        c = render_clip(job)
        tick()
        return c
    with ThreadPoolExecutor(int(E('JOBS', '4'))) as ex:
        clips = list(ex.map(clip, jobs))
    keep = {c.stem for c in clips}
    for f in cdir.iterdir():
        if f.stem not in keep:
            f.unlink()
    log(f'   Encoder: {venc}')

    log(f'{ns}/{ns} assembling video')
    lst = work / 'clips.txt'
    lst.write_text(''.join(f"file '{c}'\n" for c in clips))
    cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-i', narr]
    subs, graph, nin = E('SUBS', 'soft'), None, 2
    if avatar:                       # the animated photo (pieces) or a ready video; ffmpeg runs in WORK
        cmd += (['-f', 'concat', '-safe', '0', '-i', track] if track
                else ['-i', Path(E('AVATAR')).expanduser().resolve()])
        nin = 3
        m = 30
        low = 0 if keyer else m          # a head without background stands on the bottom edge of the video
        pos = {'br': (f'W-w-{m}', f'H-h-{low}'), 'bl': (str(m), f'H-h-{low}'), 'tr': (f'W-w-{m}', str(m)),
               'tl': (str(m), str(m))}[E('AVATAR_POS', 'br')]
        if keyer:                        # alpha (from the LUT, only where the person can be: the matte) and the colors
            cmd += ['-loop', '1', '-framerate', FPS, '-i', keyer['matte']]     # without the screen, from avatar_keyer
            nin = 4
            graph = (f"[2:v]setsar=1,format=gbrp,split[kc][km];[km]lut3d=file={keyer['alpha']},extractplanes=g[ka];"
                     f"[3:v]format=gray[mt];[ka][mt]blend=all_mode=multiply:shortest=1[kb];"
                     f"[kc]lut3d=file={keyer['color']}[kf];[kf][kb]alphamerge,scale=-2:{E('AVATAR_H', '320')}")
        else:
            graph = f"[2:v]scale=-2:{E('AVATAR_H', '320')},setsar=1"
        graph += f'[av];[0:v][av]overlay=x={pos[0]}:y={pos[1]}:eof_action=pass'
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
    # machine-readable note that the content is AI-generated (the animated photo as well)
    what = 'narration, avatar and highlighting' if avatar == 'photo' else 'narration and highlighting'
    cmd += ['-metadata', f"comment={E('AI_META', f'AI-generated {what} (digilector)')}"]
    cmd += ['-movflags', '+faststart', out]
    run(cmd, cwd=work)
    shutil.copy(srt, out.with_suffix('.srt'))
    nsent = sum(len(it['sents']) for it in items)
    nmark = sum(1 for it in items for e in it['map'] if e)
    log(f'done: {out}  ({gt / 60:.1f} min, {len(items)} slides, {nsent} sentences, {nmark} highlighted)')
    log(f"   check the mapping: {work / 'mapping.tsv'}" + (f", elements: {dbg}" if want_som else ''))
    if warned:
        log(warned)


if __name__ == '__main__':
    main()
