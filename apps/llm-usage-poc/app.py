#!/usr/bin/env python3
"""Build a private snapshot. Optionally serve it on this Mac."""

import argparse
import json
import os
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from usage import snapshot

ROOT = Path(__file__).resolve().parent
PAGE = ROOT / 'dashboard.html'
TEMPLATE = ROOT / 'dashboard.template.html'


def encode(data):
    return json.dumps(data, ensure_ascii=True, allow_nan=False).replace('<', '\\u003c')


def build(data):
    page = TEMPLATE.read_text(encoding='utf-8').replace('/* USAGE_DATA */ null', encode(data), 1)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=ROOT, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(page)
            out.flush()
            os.replace(temp, PAGE)
        finally:
            temp.unlink(missing_ok=True)


def serve(port, with_openrouter):
    class Handler(BaseHTTPRequestHandler):
        def send(self, status, content_type, content):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            if self.headers.get('Host') not in {f'127.0.0.1:{port}', f'localhost:{port}'}:
                self.send_error(403)
                return
            if self.path != '/':
                self.send_error(404)
                return
            self.send(200, 'text/html; charset=utf-8', PAGE.read_bytes())

        def do_POST(self):
            host = self.headers.get('Host')
            if (host not in {f'127.0.0.1:{port}', f'localhost:{port}'}
                    or self.headers.get('Origin') != f'http://{host}'):
                self.send_error(403)
                return
            if self.path != '/refresh':
                self.send_error(404)
                return
            try:
                data = snapshot(with_openrouter)
                build(data)
                content = encode(data).encode()
            except (OSError, ValueError) as exc:
                print(f'Refresh failed: {type(exc).__name__}', flush=True)
                self.send(500, 'application/json', b'{"error":"Could not refresh the snapshot."}')
                return
            self.send(200, 'application/json', content)

    with HTTPServer(('127.0.0.1', port), Handler) as server:
        print(f'Dashboard: http://127.0.0.1:{port}/  (Ctrl-C to stop)', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', action='store_true', help='serve dashboard and enable Refresh')
    parser.add_argument('--port', type=int, default=8766, help='loopback port for --serve')
    parser.add_argument('--openrouter', action='store_true', help='include key-wide OpenRouter spend')
    args = parser.parse_args()
    data = snapshot(args.openrouter)
    build(data)
    matched = sum(row['matched'] for row in data['mixtures'])
    print(f'{PAGE}: {len(data["rows"])} usage records, {len(data["profiles"])} Hermes profiles, '
          f'{matched}/{len(data["mixtures"])} MoA traces matched to call logs.', flush=True)
    for note in data['notes']:
        print(f'Note: {note}', flush=True)
    if args.serve:
        serve(args.port, args.openrouter)


if __name__ == '__main__':
    main()
