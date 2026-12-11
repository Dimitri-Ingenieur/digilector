#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fake audilekt for tests/speech_test.sh and tests/web_test.sh: standard library only, no model, no GPU.

  GET  /health             200 {"status": "healthy", "backend": "off"}
  GET  /v1/audio/voices    {"voices": ["test"]} (FAKE_VOICES=a,b for others)
  POST /v1/audio/speech    WAV 44.1 kHz mono 16 bit, a tone of len(input) / 14.5 s. "WARNME" in the
                           text -> X-Audilekt-Warning: zu lang, "SLOWME" -> answers after 60 s.
                           Rejected with 400 like by audilekt:
                           unknown voice, voice together with references, references without data or
                           text, seed (Drama 3 under SGLang-Omni 0.2.0), response_format other than wav.
                           FAKE_STATUS=503 -> 503 with audilekt's message for a busy GPU,
                           FAKE_STATUS=503vram -> 503 with its message for too little free VRAM.
  POST /api/backend/stop   200 {"stopped": true, "free_gib": 90.0}
Every request is appended to --log as a JSON line: server, method, path, payload, authorization.

  python3 tests/fake_speech_server.py --port 18090 --log calls.jsonl
"""
import argparse
import array
import io
import json
import math
import os
import sys
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RATE, CPS = 44100, 14.5
VOICES = os.environ.get('FAKE_VOICES', 'test').split(',')
TONE = array.array('h', (round(6000 * math.sin(2 * math.pi * k / 100)) for k in range(100)))  # 441 Hz
BUSY = 'Das Sprachmodell konnte in 120 s nicht starten: eine Transkription läuft.'
FULL = 'Das Sprachmodell konnte in 120 s nicht starten: 51 GB frei, 85 GB nötig.'
lock = threading.Lock()
logf = None


def wav(seconds):
    n = max(1, round(seconds * RATE))
    samples = (TONE * (n // 100 + 1))[:n]
    if sys.byteorder == 'big':
        samples.byteswap()
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())
    return out.getvalue()


def check(p):
    """The checks of audilekt's speech_spec() and voice_reference() the tests rely on -> error or None."""
    if not isinstance(p, dict) or not isinstance(p.get('input'), str) or not p['input'].strip():
        return 'input fehlt.'
    if p.get('response_format') not in (None, 'wav'):
        return 'response_format: Es gibt nur wav.'
    if p.get('sample_rate') not in (None, RATE):
        return f'sample_rate muss {RATE} sein.'
    if p.get('seed') is not None:
        return 'Das Sprachmodell lehnt die Anfrage ab (HTTP 400): seed is not supported'
    voice = p.get('voice') or 'default'
    refs = p.get('references') or []
    if refs:
        if voice != 'default':
            return 'Entweder voice oder references, nicht beides.'
        if not all(isinstance(r, dict) and r.get('data') and r.get('text') for r in refs):
            return 'references: data und text fehlen.'
    elif voice != 'default' and voice not in VOICES:
        return f'Die Stimme {voice} gibt es nicht.'
    return None


class Server(ThreadingHTTPServer):
    request_queue_size = 128         # parallel requests from digilector (TTS_JOBS)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def record(self, payload=None):
        line = json.dumps({'server': 'speech', 'method': self.command, 'path': self.path, 'payload': payload,
                           'authorization': self.headers.get('Authorization')}, ensure_ascii=False)
        with lock:
            logf.write(line + '\n')
            logf.flush()

    def reply(self, code, body, headers=None):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
            headers = {'Content-Type': 'application/json', **(headers or {})}
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.record()
        if self.path == '/health':
            self.reply(200, {'status': 'healthy', 'backend': 'off'})
        elif self.path == '/v1/audio/voices':
            self.reply(200, {'voices': VOICES})
        else:
            self.reply(404, {'error': 'not found'})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        try:
            payload = json.loads(raw) if raw else None
        except ValueError:
            payload = None
        self.record(payload)
        if self.path == '/api/backend/stop':
            return self.reply(200, {'stopped': True, 'free_gib': 90.0})
        if self.path != '/v1/audio/speech':
            return self.reply(404, {'error': 'not found'})
        if os.environ.get('FAKE_STATUS') in ('503', '503vram'):
            return self.reply(503, {'error': BUSY if os.environ['FAKE_STATUS'] == '503' else FULL})
        err = check(payload)
        if err:
            return self.reply(400, {'error': err})
        text = payload['input']
        headers = {'Content-Type': 'audio/wav', 'X-Audilekt-Chunks': '1', 'X-Audilekt-Draws': '1'}
        if 'WARNME' in text:
            headers.update({'X-Audilekt-Draws': '3', 'X-Audilekt-Warning': 'zu lang'})
        if 'SLOWME' in text:
            time.sleep(60)
        self.reply(200, wav(len(text) / CPS), headers)


def main():
    global logf
    ap = argparse.ArgumentParser(description='Fake audilekt for tests/speech_test.sh')
    ap.add_argument('--port', type=int, default=18090)
    ap.add_argument('--log', required=True, help='file for the requests, one JSON line each')
    a = ap.parse_args()
    logf = open(a.log, 'a', encoding='utf-8')
    server = Server(('127.0.0.1', a.port), Handler)
    print(f'fake audilekt: http://127.0.0.1:{a.port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
