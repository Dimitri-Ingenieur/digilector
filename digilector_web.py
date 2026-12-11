#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""digilector web - the browser front end: upload a deck, choose the settings, download the video.

  ./digilector.sh --web          settings from digilector.env, like on the command line
  python3 digilector_web.py      settings from the environment

Standard library only. One job runs at a time (GPU), the others wait. A job runs digilector.py as a
child process in WEB_DATA/jobs/<id>/ and can run again: with other settings, with an avatar (a portrait
photo that ComfyUI animates, or a ready talking-head video) or for the sentences audilekt warned about.
The TTS, LLM and avatar caches are shared between jobs, so a corrected deck only costs the sentences
(and avatar pieces) that changed.

Settings (environment, e.g. in digilector.env; default in brackets):
  WEB_HOST (0.0.0.0)  WEB_PORT (8091)  WEB_TITLE (digilector)  WEB_DATA (data next to this file)
  WEB_KEEP_DAYS (30): delete jobs and cache files after so many days
  WEB_MAX_UPLOAD_MB (2048): largest file (deck, PDF export, speaker text, avatar photo or video)
Everything else (TTS_*, LLM_*, STYLE, ...) is the default of the form and of the jobs, see digilector.py.
There is no login: run it in a trusted network only.
"""
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent


def E(k, d=''):
    return os.environ.get(k) or d


HOST, PORT, TITLE = E('WEB_HOST', '0.0.0.0'), int(E('WEB_PORT', '8091')), E('WEB_TITLE', 'digilector')
DATA = (HERE / os.path.expanduser(E('WEB_DATA', 'data'))).resolve()
KEEP_DAYS = float(E('WEB_KEEP_DAYS', '30'))
MAX_UPLOAD_MB = float(E('WEB_MAX_UPLOAD_MB', '2048'))
JOBS_DIR, UPLOADS, CACHE = DATA / 'jobs', DATA / 'uploads', DATA / 'cache'
DIGILECTOR, PAGE = HERE / 'digilector.py', HERE / 'web' / 'index.html'
ACTIVE = ('queued', 'running', 'cancelling')
JOB_ID = re.compile(r'[0-9a-f]{8,16}-[0-9a-f]{6}')
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))     # audilekt and the LLM are local

# ---------------------------------------------------------------- settings of a job

SIZES = {'1920x1080': ('1920', '1080'), '1280x720': ('1280', '720'), '3840x2160': ('3840', '2160')}
CHOICES = {
    'STYLE': ('box', 'spot', 'dot', 'both', 'spotdot'),
    'MAP': ('auto', 'llm', 'lexical', 'none'),
    'LLM_VISION': ('0', '1'),
    'SUBS': ('soft', 'burn', 'off'),
    'SUB_LANG': ('ger', 'eng', 'rus', 'fra', 'spa', 'ita'),
    'SIZE': tuple(SIZES),
    'FPS': ('24', '25', '30', '50', '60'),
    'AI_LABEL_POS': ('', 'bl', 'tl', 'tr', 'br'),
    'AVATAR_POS': ('br', 'bl', 'tr', 'tl'),
}
DEFAULTS = {'STYLE': 'box', 'MAP': 'auto', 'LLM_VISION': '0', 'SUBS': 'soft', 'SUB_LANG': 'ger', 'FPS': '30',
            'AI_LABEL_POS': '', 'AVATAR_POS': 'br'}
NUMBERS = {'PAUSE_START': (0, 5, '0.5'), 'PAUSE_SENT': (0, 5, '0.35'), 'PAUSE_END': (0, 5, '0.8'),
           'AVATAR_H': (100, 2160, '320')}
SAMPLE = '@sample'                    # voice = the sample in TTS_REF_WAV
PHOTOS = ('.png', '.jpg', '.jpeg', '.webp')         # animated in ComfyUI, see AVATAR in digilector.py
KINDS = {'.pptx': 'deck', '.pdf': 'pdf', '.txt': 'notes', '.md': 'notes',
         **dict.fromkeys(('.mp4', '.mov', '.m4v', '.webm', '.mkv', *PHOTOS), 'avatar')}


# Avatar models: the ComfyUI workflows in comfyui/avatar_<name>.json (digilector: AVATAR_WORKFLOW=<name>);
# shown with these labels, notes and license warnings, others by their name
H3_WARNING = ('Lizenzhinweis: MiniMax H3 steht unter der MiniMax H3 Community License. Sie schließt die EU, das '
              'Vereinigte Königreich, Südkorea und die USA aus: Dort dürfen weder das Modell noch die damit '
              'erzeugten Videos genutzt werden. Für kommerzielle Nutzung kann eine eigene Lizenz von MiniMax nötig '
              'sein. Bitte vor der Nutzung die Lizenz lesen.')
MODELS = {
    'longcat': {'label': 'LongCat-Video-Avatar 1.6', 'note': 'Für sprechende Porträts gemacht, MIT-Lizenz.'},
    'h3': {'label': 'MiniMax H3', 'note': 'Allgemeines Videomodell mit Ton, Abschnitte bis 15 Sekunden.',
           'warning': H3_WARNING, 'license': 'https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE'},
}
CUSTOM = 'custom'                     # the workflow file in AVATAR_WORKFLOW


def custom_workflow():
    w = E('AVATAR_WORKFLOW')
    return '' if not w or re.fullmatch(r'[\w-]+', w) else w


def avatar_models():
    """The avatar models to choose from -> {id: {label, note, warning?, license?}}, known ones first."""
    names = [f.stem.removeprefix('avatar_') for f in (HERE / 'comfyui').glob('avatar_*.json')]
    names.sort(key=lambda n: (list(MODELS).index(n) if n in MODELS else len(MODELS), n))
    out = {n: {'label': n, 'note': '', **MODELS.get(n, {})} for n in names}
    if custom_workflow():
        out[CUSTOM] = {'label': f'Eigener Workflow ({Path(custom_workflow()).name})', 'note': ''}
    return out


def default_model():
    """AVATAR_WORKFLOW of the service (a name or a path), else LongCat."""
    models, w = avatar_models(), E('AVATAR_WORKFLOW')
    if custom_workflow():
        return CUSTOM
    return w if w in models else 'longcat' if 'longcat' in models else next(iter(models), '')


def workflow(model):
    """The ComfyUI workflow of an avatar model."""
    if model == CUSTOM:
        return Path(os.path.expanduser(custom_workflow()))
    return HERE / 'comfyui' / f'avatar_{model}.json'


def is_photo(name):
    return Path(name).suffix.lower() in PHOTOS


def check_model(model):
    if model not in avatar_models():
        raise ValueError(f'Unbekanntes Avatar-Modell: {str(model)[:40]}')
    return model


def check_photo(name, model):
    """A photo as avatar needs the ComfyUI workflow of its model -> ValueError for the page."""
    if is_photo(name) and not (model and workflow(model).is_file()):
        raise ValueError(f'Für ein Foto als Avatar fehlt der ComfyUI-Workflow {workflow(model or "longcat")} '
                         '(AVATAR_WORKFLOW).')


def color(v, d='#e53935'):
    m = re.fullmatch(r'(?:0x|#)?([0-9a-fA-F]{6})(?:@[\d.]+)?', (v or '').strip())
    return '#' + m[1].lower() if m else d


def defaults():
    """The form's defaults: digilector.env / the environment, else digilector's own defaults."""
    d = {k: E(k) if E(k) in CHOICES[k] else dv for k, dv in DEFAULTS.items()}
    size = f"{E('W', '1920')}x{E('H', '1080')}"
    d['SIZE'] = size if size in SIZES else '1920x1080'
    for k, (_, _, dv) in NUMBERS.items():
        d[k] = E(k, dv)
    d['HL_COLOR'] = color(E('HL_COLOR'))
    d['AI_LABEL'] = E('AI_LABEL')
    d['voice'] = E('TTS_VOICE') or (SAMPLE if E('TTS_REF_WAV') else '')
    d['AVATAR_MODEL'] = default_model()
    return d


def clean_params(p):
    """Settings from the form -> checked copy; ValueError with a message for the page."""
    if not isinstance(p, dict):
        raise ValueError('Die Einstellungen fehlen.')
    d, out = defaults(), {}
    for k, allowed in CHOICES.items():
        v = str(p.get(k, d[k]))
        if v not in allowed:
            raise ValueError(f'Unbekannter Wert für {k}: {v[:40]}')
        out[k] = v
    for k, (lo, hi, _) in NUMBERS.items():
        try:
            v = float(p.get(k, d[k]))
        except (TypeError, ValueError):
            raise ValueError(f'{k} muss eine Zahl sein.') from None
        if not lo <= v <= hi:
            raise ValueError(f'{k} muss zwischen {lo} und {hi} liegen.')
        out[k] = str(int(v)) if k == 'AVATAR_H' else f'{v:g}'
    out['HL_COLOR'] = color(str(p.get('HL_COLOR', d['HL_COLOR'])), '')
    if not out['HL_COLOR']:
        raise ValueError('Die Farbe ist ungültig.')
    out['AI_LABEL'] = ' '.join(str(p.get('AI_LABEL', d['AI_LABEL'])).split())[:80]
    model = str(p.get('AVATAR_MODEL') or d['AVATAR_MODEL'])
    out['AVATAR_MODEL'] = check_model(model) if avatar_models() else ''
    voice = str(p.get('voice', d['voice']))
    if E('TTS', 'speech') != 'speech':
        voice = ''
    elif voice == SAMPLE:
        if not E('TTS_REF_WAV'):
            raise ValueError('Es ist keine Stimmprobe eingerichtet (TTS_REF_WAV).')
    elif voice:
        known = STATUS['voices']
        if not re.fullmatch(r'[\w.-]{1,64}', voice) or (known and voice not in known):
            raise ValueError(f'Die Stimme {voice[:40]} gibt es bei audilekt nicht.')
    out['voice'] = voice
    return out


# ---------------------------------------------------------------- jobs

class Job:
    FIELDS = ('id', 'name', 'created', 'queued_at', 'started', 'finished', 'status', 'error', 'params',
              'pdf', 'notes', 'avatar', 'retry_warned', 'summary', 'warnings', 'runs')

    def __init__(self, **values):
        self.id = self.name = self.error = self.pdf = self.notes = self.avatar = ''
        self.created = self.queued_at = self.started = self.finished = 0.0
        self.status, self.params, self.retry_warned = 'queued', {}, False
        self.summary, self.warnings, self.runs = None, [], 0
        for k in self.FIELDS:
            if k in values:
                setattr(self, k, values[k])
        self.proc, self.cancel, self.deleted, self._poster = None, False, False, None
        self.reset_progress()

    def reset_progress(self):
        self.stage, self.stages, self.step, self.done, self.total, self.detail = 0, 6, '', 0, 0, ''
        self.ticks = []                  # (time, done) of the progress lines of the current stage

    @property
    def dir(self):
        return JOBS_DIR / self.id

    @property
    def title(self):
        return re.sub(r'(?i)\.pptx$', '', self.name) or 'Vortrag'

    def file_name(self, suffix):
        stem = ' '.join(re.sub(r'[\x00-\x1f/\\:*?"<>|]+', ' ', self.title).split()).rstrip('. ')
        return (stem or 'digilector') + suffix

    def save(self):
        if self.dir.is_dir():
            tmp = self.dir / 'job.json.tmp'
            tmp.write_text(json.dumps({k: getattr(self, k) for k in self.FIELDS}, ensure_ascii=False),
                           encoding='utf-8')
            tmp.replace(self.dir / 'job.json')

    def set(self, status):
        self.status = status
        self.save()

    def enqueue(self):
        """Put the job (back) into the queue; call with LOCK held."""
        self.status, self.queued_at, self.cancel, self.error = 'queued', time.time(), False, ''
        self.save()
        WAKE.notify_all()

    def eta(self):
        """Seconds left in the current stage, from the speed between its first and last progress line."""
        if len(self.ticks) < 2 or not self.total:
            return None
        (t0, n0), (t1, n1) = self.ticks[0], self.ticks[-1]
        if n1 <= n0:
            return None
        return max(0, (self.total - n1) * (t1 - t0) / (n1 - n0) - (time.time() - t1))

    def poster(self):
        """First slide as rendered by digilector (work/png_<pdf>_<size>/p-1.png) of the latest run."""
        if self._poster is None or (self._poster and not self._poster.is_file()):
            self._poster = False
            dirs = sorted((self.dir / 'work').glob('png_*'), key=lambda p: p.stat().st_mtime, reverse=True)
            for d in dirs:
                pngs = sorted(d.glob('p-*.png'), key=lambda p: int(p.stem.rpartition('-')[2] or 0))
                if pngs:
                    self._poster = pngs[0]
                    break
        return self._poster or None

    def files(self):
        """Downloads that exist; while the job runs only its log."""
        have = [k for k, (rel, _, _) in FILES.items() if (self.dir / rel).is_file()]
        if self.status in ACTIVE:
            return [k for k in have if k == 'log']
        return [k for k in have if k != 'mp4' or self.status == 'done']

    def public(self):
        d = {k: getattr(self, k) for k in ('id', 'name', 'status', 'error', 'params', 'pdf', 'notes', 'avatar',
                                          'summary', 'warnings', 'created', 'finished', 'runs')}
        d.update(title=self.title, files=self.files(), poster=self.status not in ACTIVE and bool(self.poster()))
        if self.status in ('running', 'cancelling'):
            d.update(stage=self.stage, stages=self.stages, step=self.step, done=self.done, total=self.total,
                     detail=self.detail, eta=self.eta())
        if self.status == 'queued':
            d['position'] = sum(1 for j in list(JOBS.values()) if j.status == 'queued' and j.queued_at <= self.queued_at)
        return d


# kind -> path in the job folder, content type, suffix of the download name
FILES = {'mp4': ('video.mp4', 'video/mp4', '.mp4'),
         'srt': ('video.srt', 'application/x-subrip; charset=utf-8', '.srt'),
         'wav': ('work/narration.wav', 'audio/wav', ' (Tonspur).wav'),
         'tsv': ('work/mapping.tsv', 'text/tab-separated-values; charset=utf-8', ' (Zuordnung).tsv'),
         'log': ('log.txt', 'text/plain; charset=utf-8', ' (Protokoll).txt')}
JOBS: dict = {}
LOCK = threading.RLock()
WAKE = threading.Condition(LOCK)
STAGED: dict = {}                      # upload id -> {'name', 'kind', 'size', 'time'}
STOPPING = False

STAGE = re.compile(r'\[digilector\] (\d)/(\d) (.+)$')
STEPS = {'reading PPTX': 'read', 'rendering + geometry': 'render', 'matching sentences -> elements': 'map',
         'TTS': 'tts', 'animating the avatar': 'avatar', 'rendering slide clips': 'clips',
         'assembling video': 'video'}
COUNT = re.compile(r'\[digilector\] +(LLM|TTS|avatar|clips) (\d+)/(\d+)$')
TODO = re.compile(r'\[digilector\] +(\d+) (?:sentences to synthesize|avatar pieces to animate)')
DONE = re.compile(r'\[digilector\] done: .*\(([\d.]+) min, (\d+) slides, (\d+) sentences, (\d+) highlighted\)')
DETAILS = (('starting LLM server', 'llm_start'), ('LLM server ready', ''),
           ('starting TTS server', 'tts_start'), ('TTS server ready', ''),
           ('starting COMFY server', 'comfy_start'), ('COMFY server ready', ''))


def follow(job, line):
    """Progress from digilector's log lines."""
    m = STAGE.match(line)
    if m:
        job.reset_progress()
        job.stage, job.stages, job.step = int(m[1]), int(m[2]), STEPS.get(m[3].strip(), '')
        return
    m = COUNT.match(line)
    if m:
        job.done, job.total = int(m[2]), int(m[3])
        job.ticks.append((time.time(), job.done))
        return
    m = TODO.match(line)
    if m:
        job.total = int(m[1])
        job.ticks = [(time.time(), 0)]
        return
    m = DONE.match(line)
    if m:
        job.summary = {'minutes': float(m[1]), 'slides': int(m[2]), 'sentences': int(m[3]),
                       'highlighted': int(m[4])}
        return
    for text, detail in DETAILS:
        if text in line:
            job.detail = detail


def read_warnings(work):
    """WORK/tts_warnings.tsv -> [{slide, sentence, time, warning, text}]."""
    try:
        rows = (work / 'tts_warnings.tsv').read_text(encoding='utf-8').splitlines()[1:]
    except OSError:
        return []
    out = []
    for r in rows:
        f = r.split('\t')
        if len(f) >= 5 and f[0].isdigit() and f[1].isdigit():
            try:
                out.append({'slide': int(f[0]), 'sentence': int(f[1]), 'time': float(f[2]),
                            'warning': f[3], 'text': '\t'.join(f[4:])})
            except ValueError:
                pass
    return out


def job_env(job, more_waiting):
    """Environment of the digilector run: the service's environment plus the job's settings."""
    p = job.params
    env = dict(os.environ)
    for k in ('STOP_AFTER', 'AVATAR', 'TTS_RETRY_WARNED'):
        env.pop(k, None)
    w, h = SIZES[p['SIZE']]
    env.update({k: p[k] for k in ('STYLE', 'MAP', 'LLM_VISION', 'SUBS', 'SUB_LANG', 'FPS', 'AI_LABEL',
                                  'AI_LABEL_POS', 'AVATAR_POS', 'AVATAR_H', *NUMBERS)})
    env.update(W=w, H=h, HL_COLOR='0x' + p['HL_COLOR'][1:].upper(), WORK=str(job.dir / 'work'),
               PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
    if p['voice'] == SAMPLE:
        env['TTS_VOICE'] = ''                  # the sample in TTS_REF_WAV
    else:
        env['TTS_VOICE'], env['TTS_REF_WAV'] = p['voice'], ''
    if job.avatar:
        env['AVATAR'] = str(job.dir / avatar_file(job.avatar))
    model = p.get('AVATAR_MODEL') or default_model()     # jobs from before the choice: the service's model
    if model and model != CUSTOM:
        env['AVATAR_WORKFLOW'] = model
    if job.retry_warned:
        env['TTS_RETRY_WARNED'] = '1'
    if more_waiting:
        env['TTS_RELEASE'] = '0'              # the next job needs the TTS model again
    return env


def avatar_file(name):
    return 'avatar' + Path(name).suffix.lower()


def link_caches(work):
    """WORK/tts, WORK/map_cache and WORK/avatar point to caches shared by all jobs: their keys contain
    everything that determines a sentence's audio, a slide's mapping and an avatar piece (voice, sampling,
    text, elements, model; photo, workflow, speech)."""
    work.mkdir(parents=True, exist_ok=True)
    for name, shared in (('tts', CACHE / 'tts'), ('map_cache', CACHE / 'map'), ('avatar', CACHE / 'avatar')):
        shared.mkdir(parents=True, exist_ok=True)
        link = work / name
        if not link.exists() and not link.is_symlink():
            link.symlink_to(shared)


def run_job(job, more_waiting):
    work = job.dir / 'work'
    link_caches(work)
    cmd = [sys.executable, str(DIGILECTOR), str(job.dir / 'deck.pptx'), '-o', str(job.dir / 'video.mp4')]
    if job.pdf:
        cmd += ['--pdf', str(job.dir / 'export.pdf')]
    if job.notes:
        cmd += ['--notes', str(job.dir / 'notes.txt')]
    env = job_env(job, more_waiting)
    tail, err, rc = deque(maxlen=12), [], None
    with open(job.dir / 'log.txt', 'a', encoding='utf-8') as logf:
        logf.write(f"=== run {job.runs}, {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        logf.flush()
        try:
            proc = subprocess.Popen(cmd, cwd=job.dir, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, start_new_session=True)
        except OSError as ex:
            err = [f'digilector ließ sich nicht starten: {ex}']
        else:
            with LOCK:
                job.proc = proc
                if job.cancel:
                    interrupt(job)
            for raw in proc.stdout:
                line = raw.decode('utf-8', 'replace').rstrip('\r\n')
                logf.write(line + '\n')
                logf.flush()
                if line.strip():
                    tail.append(line)
                if err or line.startswith('[digilector] ERROR: '):
                    err.append(line.removeprefix('[digilector] ERROR: '))
                else:
                    follow(job, line)
            rc = proc.wait()
    with LOCK:
        job.proc = None
        if STOPPING:                           # the service stops: the job runs again after the restart
            return
        job.finished, job.retry_warned, job._poster = time.time(), False, None
        job.warnings = read_warnings(work)
        if rc == 0 and (job.dir / 'video.mp4').is_file():
            job.set('done')
        elif job.cancel:
            job.set('cancelled')
        else:
            job.error = '\n'.join(err).strip() or (
                f'digilector brach ab (Code {rc}):\n' + '\n'.join(tail) if rc is not None else 'unbekannter Fehler')
            job.set('failed')
        if job.deleted:
            shutil.rmtree(job.dir, ignore_errors=True)


def interrupt(job):
    """Cancel like Ctrl+C: digilector stops the services it started and exits; killed if it hangs."""
    p = job.proc
    if p is None or p.poll() is not None:
        return
    try:
        os.killpg(p.pid, signal.SIGINT)        # digilector and its ffmpeg/LibreOffice processes
    except ProcessLookupError:
        return

    def kill():
        try:
            p.wait(90)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    threading.Thread(target=kill, daemon=True).start()


def worker():
    """One job at a time, in the order they were queued."""
    while True:
        with WAKE:
            while True:
                waiting = [j for j in JOBS.values() if j.status == 'queued' and not j.deleted]
                if waiting:
                    break
                WAKE.wait()
            job = min(waiting, key=lambda j: j.queued_at)
            job.reset_progress()
            job.started, job.runs, job.summary, job.error = time.time(), job.runs + 1, None, ''
            job.set('running')
            more = len(waiting) > 1
        try:
            run_job(job, more)
        except Exception as ex:                # keep the worker alive, show the error on the page
            with LOCK:
                job.proc, job.error, job.finished = None, f'Interner Fehler: {ex}', time.time()
                job.set('failed')


def cancel(job):
    with LOCK:
        if job.status == 'queued':
            job.set('cancelled')
        elif job.status == 'running':
            job.cancel = True
            job.set('cancelling')
            interrupt(job)


def load_jobs():
    for path in JOBS_DIR.glob('*/job.json'):
        try:
            job = Job(**json.loads(path.read_text(encoding='utf-8')))
        except (ValueError, TypeError, OSError):
            continue
        if JOB_ID.fullmatch(job.id) and job.dir == path.parent:
            JOBS[job.id] = job
    for job in JOBS.values():
        if job.status == 'cancelling':
            job.set('cancelled')
        elif job.status == 'running':          # interrupted by a restart: run again, the caches keep the work
            job.status = 'queued'
            job.save()


def housekeeping():
    """Every 10 minutes: jobs and cache files older than WEB_KEEP_DAYS, uploads older than a day."""
    while True:
        limit = time.time() - KEEP_DAYS * 86400
        with LOCK:
            old = [j for j in JOBS.values() if j.status not in ACTIVE and (j.finished or j.created) < limit]
            for j in old:
                JOBS.pop(j.id, None)
            busy = any(j.status in ACTIVE for j in JOBS.values())
        for j in old:
            shutil.rmtree(j.dir, ignore_errors=True)
        for uid, u in list(STAGED.items()):
            if u['time'] < time.time() - 86400:
                STAGED.pop(uid, None)
                (UPLOADS / uid).unlink(missing_ok=True)
        if not busy:                           # a running job may be reading a cached file right now
            for f in CACHE.glob('*/*'):
                try:
                    if f.is_file() and f.stat().st_mtime < limit:
                        f.unlink()
                except OSError:
                    pass
        time.sleep(600)


# ---------------------------------------------------------------- audilekt, LLM, GPU

STATUS = {'tts': {}, 'llm': '', 'comfy': '', 'gpu': None, 'voices': None}


def tts_base():
    u = urllib.parse.urlparse(E('TTS_URL', 'http://127.0.0.1:8090/v1/audio/speech'))
    return f"{u.scheme}://{u.netloc.rpartition('@')[2]}"


def http_get(url, key='', timeout=3):
    """-> (status, body); OSError if nothing answers."""
    req = urllib.request.Request(url)
    if key:
        req.add_header('authorization', f'Bearer {key}')
    try:
        with LOCAL.open(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as ex:
        return ex.code, ex.read()


def json_of(data):
    try:
        return json.loads(data)
    except ValueError:
        return None


def voices_from_dir():
    d = Path(os.path.expanduser(E('AUDILEKT_DIR', '~/audilekt'))) / 'voices'
    if not d.is_dir():
        return None
    return sorted(p.stem for p in d.glob('*.wav') if p.with_suffix('.txt').is_file())


def gpu_info():
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=utilization.gpu,memory.used,memory.total',
                              '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5,
                             check=False).stdout
        util, used, total = (float(x) for x in out.splitlines()[0].split(','))
        return {'util': round(util), 'used_gib': round(used / 1024, 1), 'total_gib': round(total / 1024, 1)}
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def refresh_status():
    mode = E('TTS', 'speech')
    tts = {'mode': mode, 'start': bool(E('TTS_SERVER'))}
    voices = []
    if mode == 'speech':
        key = E('TTS_API_KEY')
        try:
            code, data = http_get(tts_base() + '/health', key)
            j = json_of(data)
            tts['state'] = (str(j.get('backend') or 'ready') if isinstance(j, dict) else 'ready') \
                if code == 200 else f'HTTP {code}'
        except OSError:
            tts['state'] = 'down'
        try:
            code, data = http_get(tts_base() + '/v1/audio/voices', key)
            j = json_of(data) if code == 200 else None
            voices = [str(v) for v in j['voices']] if isinstance(j, dict) and isinstance(j.get('voices'), list) \
                else None
        except OSError:
            voices = None
        if voices is None:
            voices = voices_from_dir()
    try:
        code, _ = http_get(E('LLM_URL', 'http://127.0.0.1:8000/v1').rstrip('/') + '/models', E('LLM_API_KEY'))
    except OSError:
        code = 0
    llm = 'up' if code == 200 else 'start' if E('LLM_SERVER') else 'down'
    try:
        code, _ = http_get(E('COMFY_URL', 'http://127.0.0.1:8188').rstrip('/') + '/system_stats')
    except OSError:
        code = 0
    comfy = 'up' if code == 200 else 'start' if E('COMFY_SERVER') else 'down'
    STATUS.update(tts=tts, voices=voices, llm=llm, comfy=comfy, gpu=gpu_info())


def status_loop():
    while True:
        try:
            refresh_status()
        except Exception as ex:                # never stop updating
            print(f'status: {ex}', flush=True)
        time.sleep(5)


# ---------------------------------------------------------------- HTTP

def clean_name(name):
    name = re.sub(r'[\x00-\x1f\x7f]', '', Path(str(name).replace('\\', '/')).name).strip()
    return name[-200:] or 'datei'


def content_disposition(name):
    ascii_name = re.sub(r'[^\x20-\x7e]|["\\]', '_', name)
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{urllib.parse.quote(name)}"


class Handler(BaseHTTPRequestHandler):
    server_version = 'digilector-web'
    protocol_version = 'HTTP/1.1'
    timeout = 300

    def log_message(self, *_):
        pass

    def send(self, code, body=b'', ctype='application/json; charset=utf-8', headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        if code != 204:                        # no content: no Content-Type and no Content-Length
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def problem(self, code, msg):
        self.send(code, {'error': msg})

    def json_body(self):
        """Body of a POST: JSON only (a request from another web site then needs a CORS preflight,
        which this server never grants)."""
        if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
            raise ValueError('Erwartet wird JSON.')
        n = int(self.headers.get('Content-Length') or 0)
        if n > 1 << 20:
            raise ValueError('Die Anfrage ist zu groß.')
        b = json.loads(self.rfile.read(n) or b'{}')
        if not isinstance(b, dict):
            raise ValueError('Erwartet wird ein JSON-Objekt.')
        return b

    def route(self):
        u = urllib.parse.urlsplit(self.path)
        return [urllib.parse.unquote(p) for p in u.path.strip('/').split('/')], urllib.parse.parse_qs(u.query)

    def job(self, job_id):
        job = JOBS.get(job_id) if JOB_ID.fullmatch(job_id) else None
        if job is None:
            self.problem(404, 'Diesen Auftrag gibt es nicht (mehr).')
        return job

    # -------- GET
    def do_GET(self):
        parts, q = self.route()
        try:
            if parts == ['']:
                return self.send(200, PAGE.read_bytes(), 'text/html; charset=utf-8')
            if parts == ['health']:
                return self.send(200, {'status': 'healthy'})
            if parts == ['api', 'config']:
                return self.send(200, {'title': TITLE, 'keep_days': KEEP_DAYS, 'max_upload_mb': MAX_UPLOAD_MB,
                                       'tts': E('TTS', 'speech'), 'defaults': defaults(),
                                       'sample': Path(E('TTS_REF_WAV')).name if E('TTS_REF_WAV') else '',
                                       'models': [{'id': k, **v} for k, v in avatar_models().items()]})
            if parts == ['api', 'state']:
                with LOCK:
                    jobs = sorted(JOBS.values(), key=lambda j: j.created, reverse=True)
                    data = [j.public() for j in jobs]
                return self.send(200, {'jobs': data, 'tts': STATUS['tts'], 'voices': STATUS['voices'],
                                       'llm': STATUS['llm'], 'comfy': STATUS['comfy'], 'gpu': STATUS['gpu']})
            if len(parts) == 3 and parts[0] == 'files':
                job = self.job(parts[1])
                if job:
                    self.download(job, parts[2], 'dl' in q)
                return None
            self.problem(404, 'Nicht gefunden.')
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_HEAD = do_GET

    def download(self, job, kind, attach):
        if kind == 'poster':
            path = job.poster() if job.status not in ACTIVE else None
            ctype, name = 'image/png', None
        elif kind in FILES and kind in job.files():
            rel, ctype, suffix = FILES[kind]
            path, name = job.dir / rel, job.file_name(suffix)
        else:
            path = None
        if path is None or not path.is_file():
            return self.problem(404, 'Diese Datei gibt es (noch) nicht.')
        size = path.stat().st_size
        start, end, code = 0, size - 1, 200
        m = re.fullmatch(r'bytes=(\d*)-(\d*)', (self.headers.get('Range') or '').strip())
        if m and (m[1] or m[2]):
            if m[1]:
                start, end = int(m[1]), min(int(m[2]), size - 1) if m[2] else size - 1
            else:
                start = max(0, size - int(m[2]))
            if start > end:
                return self.send(416, b'', 'text/plain', {'Content-Range': f'bytes */{size}'})
            code = 206
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Cache-Control', 'no-cache')
        if code == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        if attach and name:
            self.send_header('Content-Disposition', content_disposition(name))
        self.end_headers()
        if self.command == 'HEAD':
            return None
        with open(path, 'rb') as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(left, 1 << 20))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)
        return None

    # -------- PUT /api/uploads?name=...: one file as the raw body
    def do_PUT(self):
        parts, q = self.route()
        if parts != ['api', 'uploads']:
            self.close_connection = True
            return self.problem(404, 'Nicht gefunden.')
        name = clean_name((q.get('name') or [''])[0])
        kind = KINDS.get(Path(name).suffix.lower())
        try:
            n = int(self.headers.get('Content-Length', ''))
        except ValueError:
            self.close_connection = True
            return self.problem(411, 'Die Dateigröße fehlt.')
        if kind is None or n > MAX_UPLOAD_MB * 1048576:
            self.close_connection = True        # the body is not read
            if kind is None:
                return self.problem(415, f'{name}: Erwartet werden .pptx, dazu optional .pdf, .txt und als '
                                         'Avatar ein Foto oder Video.')
            return self.problem(413, f'{name} ist größer als {MAX_UPLOAD_MB:g} MB.')
        uid = secrets.token_hex(12)
        part = UPLOADS / f'{uid}.part'
        left = n
        try:
            with open(part, 'wb') as f:
                while left > 0:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
        except OSError:
            left = -1
        if left:
            part.unlink(missing_ok=True)
            self.close_connection = True
            return self.problem(400, f'Der Upload von {name} ist unvollständig.')
        with open(part, 'rb') as f:
            head = f.read(12)
        photo = head.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')) or (head[:4], head[8:]) == (b'RIFF', b'WEBP')
        bad = {'deck': not zipfile.is_zipfile(part) and 'keine PowerPoint-Datei (.pptx)',
               'pdf': not head.startswith(b'%PDF-') and 'kein PDF',
               'avatar': is_photo(name) and not photo and 'kein Bild (PNG, JPG oder WEBP)'}.get(kind)
        if bad or n == 0:
            part.unlink(missing_ok=True)
            return self.problem(415, f'{name} ist {bad or "leer"}.')
        part.rename(UPLOADS / uid)
        STAGED[uid] = {'name': name, 'kind': kind, 'size': n, 'time': time.time()}
        self.send(201, {'id': uid, 'name': name, 'kind': kind, 'size': n})

    # -------- POST
    def do_POST(self):
        parts, _ = self.route()
        try:
            body = self.json_body()
            if parts == ['api', 'jobs']:
                return self.create(body)
            if len(parts) == 4 and parts[:2] == ['api', 'jobs'] and parts[3] in ('cancel', 'rerun'):
                job = self.job(parts[2])
                if job is None:
                    return None
                if parts[3] == 'cancel':
                    cancel(job)
                    return self.send(200, job.public())
                return self.rerun(job, body)
            self.problem(404, 'Nicht gefunden.')
        except ValueError as ex:
            self.problem(400, str(ex))

    def take(self, uid, kind, dest):
        """Move a staged upload into the job folder -> its original name."""
        u = STAGED.pop(uid, None) if isinstance(uid, str) else None
        if u is None or u['kind'] != kind:
            raise ValueError('Eine hochgeladene Datei fehlt, bitte noch einmal wählen.')
        (UPLOADS / uid).replace(dest)
        return u['name']

    def create(self, body):
        files = body.get('files') if isinstance(body.get('files'), dict) else {}
        if not files.get('deck'):
            raise ValueError('Es fehlt die Präsentation (.pptx).')
        params = clean_params(body.get('params'))
        for kind in ('deck', 'pdf', 'notes', 'avatar'):
            if files.get(kind) and (STAGED.get(files[kind]) or {}).get('kind') != kind:
                raise ValueError('Eine hochgeladene Datei fehlt, bitte noch einmal wählen.')
        if files.get('avatar'):                               # before the job folder is made
            check_photo(STAGED[files['avatar']]['name'], params['AVATAR_MODEL'])
        now = time.time()
        job = Job(id=f'{int(now * 1000):x}-{secrets.token_hex(3)}', created=now, params=params)
        job.dir.mkdir(parents=True)
        job.name = self.take(files['deck'], 'deck', job.dir / 'deck.pptx')
        if files.get('pdf'):
            job.pdf = self.take(files['pdf'], 'pdf', job.dir / 'export.pdf')
        if files.get('notes'):
            job.notes = self.take(files['notes'], 'notes', job.dir / 'notes.txt')
        if files.get('avatar'):
            name = STAGED[files['avatar']]['name']
            job.avatar = self.take(files['avatar'], 'avatar', job.dir / avatar_file(name))
        with LOCK:
            JOBS[job.id] = job
            job.enqueue()
            data = job.public()
        self.send(201, data)

    def rerun(self, job, body):
        """Run a finished job again: settings (params), avatar (upload id or null), the avatar model
        (model) and/or retry_warned."""
        with LOCK:
            if job.status in ACTIVE:
                return self.problem(409, 'Der Auftrag läuft noch.')
            params = clean_params(body['params']) if 'params' in body else dict(job.params)
            if 'model' in body:
                params['AVATAR_MODEL'] = check_model(body['model'])
            if 'avatar' in body:
                uid = body['avatar']
                if uid and (STAGED.get(uid) or {}).get('kind') != 'avatar':
                    raise ValueError('Der Avatar fehlt, bitte noch einmal wählen.')
                if uid:
                    check_photo(STAGED[uid]['name'], params.get('AVATAR_MODEL') or default_model())
            elif job.avatar and 'model' in body:
                check_photo(job.avatar, params['AVATAR_MODEL'])
            job.params = params
            if 'avatar' in body:
                dest = job.dir / avatar_file(STAGED[uid]['name']) if uid else None
                for old in job.dir.glob('avatar.*'):
                    if old != dest:
                        old.unlink()
                job.avatar = self.take(uid, 'avatar', dest) if uid else ''
            job.retry_warned = bool(body.get('retry_warned'))
            job.enqueue()
            data = job.public()
        self.send(200, data)

    # -------- DELETE /api/jobs/<id>
    def do_DELETE(self):
        parts, _ = self.route()
        if len(parts) != 3 or parts[:2] != ['api', 'jobs']:
            return self.problem(404, 'Nicht gefunden.')
        job = self.job(parts[2])
        if job is None:
            return None
        with LOCK:
            JOBS.pop(job.id, None)
            if job.status == 'running' or job.status == 'cancelling':
                job.deleted = True                 # the worker removes the folder when digilector has ended
                cancel(job)
            else:
                job.status = 'deleted'
                shutil.rmtree(job.dir, ignore_errors=True)
        self.send(204)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64
    address_family = socket.AF_INET6 if ':' in HOST else socket.AF_INET

    def handle_error(self, request, client_address):
        """A browser that drops a connection - a tab closed or reloaded, a download or upload broken off, an idle
        keep-alive connection closed with a reset - is no error of the service: no traceback for it, the
        traceback of anything else as before."""
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError, socket.timeout)):
            return
        super().handle_error(request, client_address)


def shutdown(*_):
    """Ctrl+C, SIGTERM and the end of the SSH session: stop the running digilector cleanly (it stops the
    services it started, which can take a minute); its job runs again after the restart."""
    global STOPPING
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, signal.SIG_IGN)
    try:
        print(f'\n{TITLE} wird beendet.', flush=True)
    except OSError:                            # terminal gone
        pass
    STOPPING = True
    for job in list(JOBS.values()):
        p = job.proc
        if p is not None and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGINT)
                p.wait(90)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    os._exit(0)


def main():
    if not DIGILECTOR.is_file() or not PAGE.is_file():
        sys.exit(f'{DIGILECTOR} or {PAGE} is missing: start digilector web from the digilector folder')
    for d in (JOBS_DIR, UPLOADS, CACHE):
        d.mkdir(parents=True, exist_ok=True)
    for f in UPLOADS.iterdir():                # uploads of a previous run were never used
        f.unlink(missing_ok=True)
    load_jobs()
    try:
        server = Server((HOST, PORT), Handler)
    except OSError as ex:
        sys.exit(f'{TITLE}: port {PORT} on {HOST}: {ex}')
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)
    if signal.getsignal(signal.SIGHUP) == signal.SIG_DFL:     # not under nohup
        signal.signal(signal.SIGHUP, shutdown)
    refresh_status()
    for target in (worker, housekeeping, status_loop):
        threading.Thread(target=target, daemon=True).start()
    with LOCK:
        WAKE.notify_all()
    shown = 'localhost' if HOST in ('0.0.0.0', '::') else HOST
    print(f'{TITLE}: http://{shown}:{PORT}  (data: {DATA})', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
