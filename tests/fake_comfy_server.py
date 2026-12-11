#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fake ComfyUI for tests/avatar_test.sh and tests/web_test.sh: standard library and ffmpeg, no model, no GPU.

  GET  /system_stats       200
  POST /upload/image       multipart (image, type, subfolder, overwrite) -> --dir/input/<subfolder>/<name>
  POST /prompt             {"prompt": <workflow in API format>, "prompt_id"?} -> {"prompt_id", "number"}.
                           Refused with 400 like by ComfyUI: no class_type, a node of FAKE_COMFY_MISSING
                           (comma-separated class names, "does not exist"; with FAKE_COMFY_NEW_ERRORS=1
                           like newer versions: missing_node_type, "may not be installed"), a link to a
                           node that is not there, LoadImage/LoadAudio with a file that is not in the
                           input folder, no SaveVideo/VHS_VideoCombine node.
  GET  /queue              {"queue_running": [...], "queue_pending": [...]}
  POST /queue              {"delete": [ids]} takes waiting prompts out
  POST /interrupt          {"prompt_id"?} interrupts the running prompt (only this one if given)
  GET  /history/<id>       {} until the prompt has run, then its entry (outputs, status)
  GET  /view               ?filename=&subfolder=&type= -> the file
  POST /free               200
One prompt at a time: the photo of the LoadImage node, its lower half filled with a color (red, green,
blue, yellow, magenta, cyan for prompt 1, 2, 3, ...), for as long as the audio of the LoadAudio node plus
FAKE_COMFY_TAIL seconds (1.0; negative: shorter), FAKE_COMFY_SIZE (240x320) at the fps of a CreateVideo
node (25 without one), saved as output/<filename_prefix>_00001_.mp4 like Save Video.
FAKE_COMFY_DELAY: seconds per prompt (0), FAKE_COMFY_FAIL=oom: every prompt fails with CUDA out of
memory, FAKE_COMFY_FADE=1: every video fades in from black during its first second, FAKE_COMFY_SPOTS=1:
from 0.3 s on two spots in the background as a model may draw them, in the top corners of the video (36 x 44):
a dark gray one on the left, a dark green one on the right; FAKE_COMFY_BACKDROP=1: for a prompt with an odd
seed or noise_seed, from 0.3 s on a background of its own instead of the green of the photo (light blue-gray,
like a slide).
Every request is appended to --log as a JSON line (server, method, path, payload; for /prompt the classes
of the workflow, its image and audio, its texts and its seeds: the inputs text and prompt, seed and
noise_seed by node); every prompt run as method EXEC with image, audio, seconds, color, fps, output,
out_seconds.

  python3 tests/fake_comfy_server.py --port 18188 --log calls.jsonl [--dir fake_comfy]
"""
import argparse
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
import uuid
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

COLORS = ('FF0000', '00FF00', '0000FF', 'FFFF00', 'FF00FF', '00FFFF')
OUTPUT_NODES = ('SaveVideo', 'VHS_VideoCombine')
DELAY = float(os.environ.get('FAKE_COMFY_DELAY') or 0)
TAIL = float(os.environ.get('FAKE_COMFY_TAIL') or 1.0)
FAIL = os.environ.get('FAKE_COMFY_FAIL', '')
MISSING = {c for c in os.environ.get('FAKE_COMFY_MISSING', '').split(',') if c}
SIZE = os.environ.get('FAKE_COMFY_SIZE') or '240x320'
FADE = os.environ.get('FAKE_COMFY_FADE') == '1'
SPOTS = os.environ.get('FAKE_COMFY_SPOTS') == '1'
BACKDROP = os.environ.get('FAKE_COMFY_BACKDROP') == '1'
lock = threading.Condition()
logf = root = None
pending, history, running = [], {}, {}       # running: id -> {'prompt', 'stop': Event}
counter = [0, 0]                              # prompts accepted, prompts run


def record(method, path, payload=None):
    with lock:
        logf.write(json.dumps({'server': 'comfy', 'method': method, 'path': path, 'payload': payload},
                              ensure_ascii=False) + '\n')
        logf.flush()


def wav_seconds(p):
    try:
        with wave.open(str(p)) as w:
            return round(w.getnframes() / w.getframerate(), 4)
    except (OSError, wave.Error, EOFError):
        return None


def refuse(kind, message, details='', node_errors=None):
    return 400, {'error': {'type': kind, 'message': message, 'details': details, 'extra_info': {}},
                 'node_errors': node_errors or {}}


def validate(prompt):
    """The checks of ComfyUI's validate_prompt the tests rely on -> (status, answer) or None."""
    if not isinstance(prompt, dict) or not prompt:
        return refuse('invalid_prompt', 'Cannot execute because the prompt is empty.')
    for nid, n in prompt.items():
        if not isinstance(n, dict) or 'class_type' not in n or not isinstance(n.get('inputs'), dict):
            return refuse('invalid_prompt', 'Cannot execute because a node is missing the class_type property.',
                          f"Node ID '#{nid}'")
        if n['class_type'] in MISSING and os.environ.get('FAKE_COMFY_NEW_ERRORS') == '1':
            return refuse('missing_node_type',
                          f"Node '{n['class_type']} #{nid}' not found. The custom node may not be installed.",
                          f"Node ID '#{nid}'")
        if n['class_type'] in MISSING:
            return refuse('invalid_prompt', f"Cannot execute because node {n['class_type']} does not exist.",
                          f"Node ID '#{nid}'")
        for k, v in n['inputs'].items():
            if isinstance(v, list) and (len(v) != 2 or str(v[0]) not in prompt or not isinstance(v[1], int)):
                return refuse('invalid_prompt', f'Bad linked input {k} of node {nid}: {v}')
    outs = [nid for nid, n in prompt.items() if n['class_type'] in OUTPUT_NODES]
    if not outs:
        return refuse('prompt_no_outputs', 'Prompt has no outputs')
    errors = {}
    for nid, n in prompt.items():
        key = {'LoadImage': 'image', 'LoadAudio': 'audio'}.get(n['class_type'])
        if key and not (root / 'input' / str(n['inputs'].get(key, ''))).is_file():
            errors[nid] = {'errors': [{'type': 'custom_validation_failed',
                                       'message': 'Custom validation failed for node',
                                       'details': f"{key} - Invalid {key} file: {n['inputs'].get(key)}",
                                       'extra_info': {}}],
                           'dependent_outputs': outs, 'class_type': n['class_type']}
    if errors:
        return refuse('prompt_outputs_failed_validation', 'Prompt outputs failed validation', '', errors)
    return None


def execute(pid, prompt, stop):
    """Run one prompt -> (outputs, status)."""
    def first(cls):
        return next((n for n in prompt.values() if n['class_type'] == cls), None)
    out_id = next(nid for nid, n in prompt.items() if n['class_type'] in OUTPUT_NODES)
    with lock:
        counter[1] += 1
        k = counter[1]
    started = [['execution_start', {'prompt_id': pid, 'timestamp': int(time.time() * 1000)}]]
    if stop.wait(DELAY):
        return {}, {'status_str': 'error', 'completed': False, 'messages': started + [
            ['execution_interrupted', {'prompt_id': pid, 'node_id': out_id,
                                       'node_type': prompt[out_id]['class_type'], 'executed': []}]]}
    if FAIL == 'oom':
        nid = next((i for i, n in prompt.items() if n['class_type'] == 'LongCatAvatarVideo'), out_id)
        return {}, {'status_str': 'error', 'completed': False, 'messages': started + [
            ['execution_error', {'prompt_id': pid, 'node_id': nid, 'node_type': prompt[nid]['class_type'],
                                 'exception_message': 'CUDA out of memory. Tried to allocate 2.00 GiB. GPU 0 has '
                                                      'a total capacity of 95.00 GiB of which 1.02 GiB is free.',
                                 'exception_type': 'torch.OutOfMemoryError', 'traceback': ['...']}]]}
    img = root / 'input' / first('LoadImage')['inputs']['image']
    aud = root / 'input' / first('LoadAudio')['inputs']['audio']
    secs = wav_seconds(aud) or 1.0
    color = COLORS[(k - 1) % len(COLORS)]
    prefix = str(prompt[out_id]['inputs'].get('filename_prefix') or 'ComfyUI')
    sub, _, base = prefix.rpartition('/')
    d = root / 'output' / sub
    d.mkdir(parents=True, exist_ok=True)
    name = f'{base}_{k:05d}_.mp4'
    w, h = SIZE.split('x')
    fps = float((first('CreateVideo') or {'inputs': {}})['inputs'].get('fps') or 25)
    odd = any(isinstance(v, int) and v % 2 for n in prompt.values() for x, v in n['inputs'].items()
              if x in ('seed', 'noise_seed'))
    graph = (f'[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,'
             f'drawbox=x=0:y=ih/2:w=iw:h=ih/2:color=0x{color}:t=fill,format=yuv420p'
             + (",drawbox=x=0:y=0:w=36:h=44:color=0x404040:t=fill:enable='gte(t,0.3)',"
                "drawbox=x=iw-36:y=0:w=36:h=44:color=0x307A30:t=fill:enable='gte(t,0.3)'" if SPOTS else '')
             + (f'[c];[c]split[a][b];[b]format=rgba,colorkey=0x00FF00:0.4:0[k];color=c=0xD8E2EA:s={w}x{h}:r={fps:g}[bg];'
                "[bg][k]overlay=shortest=1[own];[a][own]overlay=enable='gte(t,0.3)',format=yuv420p"
                if BACKDROP and odd else '')
             + (',fade=t=in:st=0:d=1' if FADE else '') + '[v]')
    p = subprocess.run(['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-framerate', f'{fps:g}', '-i', str(img),
                        '-i', str(aud), '-filter_complex', graph, '-map', '[v]', '-map', '1:a',
                        '-t', f'{max(0.2, secs + TAIL):.3f}', '-c:v', 'libx264', '-preset', 'ultrafast',
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(d / name)], capture_output=True, text=True)
    if p.returncode:
        return {}, {'status_str': 'error', 'completed': False, 'messages': started + [
            ['execution_error', {'prompt_id': pid, 'node_id': out_id, 'node_type': prompt[out_id]['class_type'],
                                 'exception_message': p.stderr[-500:], 'exception_type': 'RuntimeError'}]]}
    record('EXEC', 'execute', {'prompt_id': pid, 'image': img.name, 'audio': aud.name, 'seconds': secs,
                               'color': color, 'fps': fps, 'output': f'{sub}/{name}',
                               'out_seconds': round(max(0.2, secs + TAIL), 3)})
    return ({out_id: {'images': [{'filename': name, 'subfolder': sub, 'type': 'output'}], 'animated': [True]}},
            {'status_str': 'success', 'completed': True,
             'messages': started + [['execution_success', {'prompt_id': pid}]]})


def worker():
    while True:
        with lock:
            while not pending:
                lock.wait()
            number, pid, prompt = pending.pop(0)
            stop = threading.Event()
            running[pid] = {'number': number, 'prompt': prompt, 'stop': stop}
        try:
            outputs, status = execute(pid, prompt, stop)
        except Exception as ex:                # never stop the queue
            outputs, status = {}, {'status_str': 'error', 'completed': False, 'messages': [
                ['execution_error', {'prompt_id': pid, 'exception_message': str(ex), 'exception_type': 'Exception'}]]}
        with lock:
            running.pop(pid, None)
            history[pid] = {'prompt': [number, pid, prompt, {}, []], 'outputs': outputs, 'status': status, 'meta': {}}


def multipart(body, ctype):
    """multipart/form-data -> {name: (filename or None, bytes)}."""
    m = re.search(r'boundary="?([^";]+)"?', ctype)
    if not m:
        return {}
    out = {}
    for part in body.split(b'--' + m[1].encode())[1:-1]:
        head, _, data = part.partition(b'\r\n\r\n')
        head = head.decode('utf-8', 'replace')
        name = re.search(r'name="([^"]*)"', head)
        fname = re.search(r'filename="([^"]*)"', head)
        if name:
            out[name[1]] = (fname[1] if fname else None, data[:-2] if data.endswith(b'\r\n') else data)
    return out


class Server(ThreadingHTTPServer):
    request_queue_size = 64
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, code, body, ctype='application/json'):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(u.query)
        record('GET', self.path)
        if u.path == '/system_stats':
            return self.reply(200, {'system': {'comfyui_version': 'fake'}, 'devices': []})
        if u.path == '/queue':
            with lock:
                return self.reply(200, {
                    'queue_running': [[r['number'], pid, r['prompt'], {}, []] for pid, r in running.items()],
                    'queue_pending': [[n, pid, p, {}, []] for n, pid, p in pending]})
        if u.path.startswith('/history/'):
            pid = u.path.split('/', 2)[2]
            with lock:
                return self.reply(200, {pid: history[pid]} if pid in history else {})
        if u.path == '/view':
            kind = (q.get('type') or ['output'])[0]
            p = root / kind / (q.get('subfolder') or [''])[0] / (q.get('filename') or [''])[0]
            if kind in ('output', 'input', 'temp') and p.is_file() and root in p.resolve().parents:
                return self.reply(200, p.read_bytes(), 'video/mp4')
            return self.reply(404, {'error': 'not found'})
        self.reply(404, {'error': 'not found'})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        path = urllib.parse.urlsplit(self.path).path
        if path == '/upload/image':
            f = multipart(raw, self.headers.get('Content-Type', ''))
            name, data = f.get('image', (None, b''))
            sub = (f.get('subfolder') or (None, b''))[1].decode()
            info = {k: (f.get(k) or (None, b''))[1].decode() for k in ('type', 'subfolder', 'overwrite')}
            if not name or '..' in name or '..' in sub:
                record('POST', path, info)
                return self.reply(400, b'', 'text/plain')
            d = root / 'input' / sub
            d.mkdir(parents=True, exist_ok=True)
            (d / name).write_bytes(data)
            record('POST', path, {**info, 'name': name, 'bytes': len(data), 'seconds': wav_seconds(d / name)
                                  if name.endswith('.wav') else None})
            return self.reply(200, {'name': name, 'subfolder': sub, 'type': 'input'})
        try:
            body = json.loads(raw) if raw else {}
        except ValueError:
            body = None
        if path == '/prompt' and isinstance(body, dict):   # the workflow in short: classes, files, texts
            wf = body.get('prompt') if isinstance(body.get('prompt'), dict) else {}
            nodes = {k: n for k, n in wf.items() if isinstance(n, dict) and isinstance(n.get('inputs'), dict)}
            files = {n.get('class_type'): n['inputs'].get(k) for n in nodes.values()
                     for cls, k in (('LoadImage', 'image'), ('LoadAudio', 'audio')) if n.get('class_type') == cls}
            record('POST', path, {'prompt_id': body.get('prompt_id'), 'client_id': body.get('client_id'),
                                  'classes': sorted(str(n.get('class_type')) for n in nodes.values()),
                                  'image': files.get('LoadImage'), 'audio': files.get('LoadAudio'),
                                  'texts': {k: n['inputs'][x] for k, n in nodes.items() for x in ('text', 'prompt')
                                            if isinstance(n['inputs'].get(x), str)},
                                  'seeds': {k: n['inputs'][x] for k, n in nodes.items() for x in ('seed', 'noise_seed')
                                            if isinstance(n['inputs'].get(x), int)}})
        else:
            record('POST', path, body)
        if path == '/prompt':
            if not isinstance(body, dict):
                return self.reply(400, {'error': {'type': 'invalid_prompt', 'message': 'no JSON'}, 'node_errors': {}})
            bad = validate(body.get('prompt'))
            if bad:
                return self.reply(*bad)
            pid = str(body.get('prompt_id') or uuid.uuid4())
            with lock:
                counter[0] += 1
                pending.append((counter[0], pid, body['prompt']))
                lock.notify_all()
                return self.reply(200, {'prompt_id': pid, 'number': counter[0], 'node_errors': {}})
        if path == '/queue':
            with lock:
                gone = set((body or {}).get('delete') or [])
                pending[:] = [x for x in pending if x[1] not in gone]
            return self.reply(200, b'', 'text/plain')
        if path == '/interrupt':
            want = (body or {}).get('prompt_id')
            with lock:
                for pid, r in running.items():
                    if want in (None, pid):
                        r['stop'].set()
            return self.reply(200, b'', 'text/plain')
        if path == '/free':
            return self.reply(200, b'', 'text/plain')
        self.reply(404, {'error': 'not found'})


def main():
    global logf, root
    ap = argparse.ArgumentParser(description='Fake ComfyUI for tests/avatar_test.sh')
    ap.add_argument('--port', type=int, default=18188)
    ap.add_argument('--log', required=True, help='file for the requests, one JSON line each')
    ap.add_argument('--dir', default='fake_comfy', help='input and output folders')
    a = ap.parse_args()
    logf = open(a.log, 'a', encoding='utf-8')
    root = Path(a.dir).resolve()
    for d in ('input', 'output'):
        (root / d).mkdir(parents=True, exist_ok=True)
    threading.Thread(target=worker, daemon=True).start()
    server = Server(('127.0.0.1', a.port), Handler)
    print(f'fake ComfyUI: http://127.0.0.1:{a.port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
