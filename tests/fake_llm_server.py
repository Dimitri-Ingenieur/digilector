#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 The digilector authors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fake OpenAI-compatible LLM for tests/speech_test.sh: standard library only.

  GET  /v1/models            one model
  POST /v1/chat/completions  {"map": []}: no sentence gets an element (after FAKE_LLM_DELAY seconds)
Every request is appended to --log as a JSON line (server, method, path), like fake_speech_server.py,
so both can write into the same file and the order of their requests shows.

  python3 tests/fake_llm_server.py --port 18000 --log calls.jsonl
"""
import argparse
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

lock = threading.Lock()
logf = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def record(self):
        line = json.dumps({'server': 'llm', 'method': self.command, 'path': self.path,
                           'authorization': self.headers.get('Authorization')})
        with lock:
            logf.write(line + '\n')
            logf.flush()

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.record()
        if self.path == '/v1/models':
            self.reply(200, {'object': 'list', 'data': [{'id': 'fake-llm', 'object': 'model'}]})
        else:
            self.reply(404, {'error': {'message': 'not found'}})

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        self.record()
        if self.path != '/v1/chat/completions':
            return self.reply(404, {'error': {'message': 'not found'}})
        time.sleep(float(os.environ.get('FAKE_LLM_DELAY') or 0))
        self.reply(200, {'object': 'chat.completion', 'model': 'fake-llm', 'choices': [
            {'index': 0, 'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': '{"map": []}'}}]})


def main():
    global logf
    ap = argparse.ArgumentParser(description='Fake LLM for tests/speech_test.sh')
    ap.add_argument('--port', type=int, default=18000)
    ap.add_argument('--log', required=True, help='file for the requests, one JSON line each')
    a = ap.parse_args()
    logf = open(a.log, 'a', encoding='utf-8')
    server = ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    print(f'fake LLM: http://127.0.0.1:{a.port}/v1', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
