"""Local S2 interactive runtime. One Verilator process, one controlling tab."""
import argparse
import http.server
from pathlib import Path
import secrets
import subprocess
import threading
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2] / 'build/soc/s2'
SIZE = 240 * 320 * 2
COMMANDS = {'/api/key/1': b'1', '/api/key/2': b'2', '/api/key/3': b'3',
            '/api/pause': b'p', '/api/resume': b'r'}


class Simulator:
    def __init__(self):
        self.lock = threading.Lock()
        self.child = None
        self.token = None

    def stop(self):
        if self.child:
            self.child.terminate()
            self.child.wait()
            self.child.stdin.close()
            self.child = self.token = None

    def stream(self, child):
        with child.stdout as pipe:
            while len(raw := pipe.read(SIZE)) == SIZE:
                with self.lock:
                    if child is not self.child:
                        break
                    self.frames.append(raw)
                    self.frames = self.frames[-2:]
                    self.number += 1

    def control(self, path, token):
        with self.lock:
            self.access = time.monotonic()
            if path == '/api/start':
                self.stop()
                self.frames, self.number = [], 0
                self.child = subprocess.Popen([ROOT / 'scan'], cwd=ROOT,
                                              stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                self.token = secrets.token_hex(16)
                threading.Thread(target=self.stream, args=(self.child,), daemon=True).start()
                return 200, self.token.encode()
            if not self.child or token != self.token or self.child.poll() is not None:
                return 409, b''
            if path == '/api/stop':
                self.stop()
            elif path in COMMANDS:
                self.child.stdin.write(COMMANDS[path])
                self.child.stdin.flush()
            elif path.startswith('/api/frame?after='):
                seq = path.split('=')[-1]
                if not seq.isdecimal() or len(seq) > 12:
                    return 400, b''
                if int(seq) < self.number:
                    if self.number - int(seq) > len(self.frames):
                        return 409, b''
                    return 200, self.frames[int(seq) - self.number]
            else:
                return 404, b''
            return 204, b''


sim = Simulator()


class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self, status, content=b'', mime='application/octet-stream'):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        if self.path == '/':
            self.reply(200, (ROOT / 'rv32-handset.html').read_bytes(), 'text/html; charset=utf-8')
        elif self.path == '/api/info' and (ROOT / 'scan').is_file():
            self.reply(200, b'rv32-s2', 'text/plain')
        else:
            self.reply(404)

    def do_POST(self):
        token = self.headers.get('X-RV32-Session')
        host = self.headers.get('Host')
        origin = urlsplit(self.headers.get('Origin', ''))
        if not token or (origin.netloc and origin.netloc != host):
            self.reply(403)
            return
        self.reply(*sim.control(self.path, token))


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('--port', type=int, default=3185)
    server = http.server.HTTPServer(('127.0.0.1', args.parse_args().port), Handler)
    server.timeout = 1
    try:
        while True:
            server.handle_request()
            with sim.lock:
                if sim.child and time.monotonic()-sim.access > 20:
                    sim.stop()
    except KeyboardInterrupt:
        pass
    finally:
        sim.stop()
        server.server_close()
