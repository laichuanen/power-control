"""Local, read-only RTU-over-TCP observer. No device write operations."""
import csv
import io
import json
import math
import socket
import struct
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST, PORT, UNIT = '192.168.1.127', 1621, 1
HTTP_PORT = 8765
LOCK = threading.Lock()
LAST_ATTEMPT = 0.0
FIELDS = ['time', 'start', 'count', 'response_hex'] + [f'r{i}' for i in range(16)]
LOG = ROOT / 'observations.csv'

def crc16(data):
    crc = 0xffff
    for value in data:
        crc ^= value
        for _ in range(8):
            crc = (crc >> 1) ^ 0xa001 if crc & 1 else crc >> 1
    return crc

def recv_exact(sock, count):
    result = b''
    while len(result) < count:
        block = sock.recv(count - len(result))
        if not block:
            raise ValueError('設備在回應完整資料前關閉連線')
        result += block
    return result

def decode(frame, count):
    if len(frame) < 5 or crc16(frame[:-2]) != int.from_bytes(frame[-2:], 'little'):
        raise ValueError('CRC 校驗失敗；本次資料不採用')
    if frame[0] != UNIT:
        raise ValueError('回應站號不符')
    if frame[1] == 0x83:
        raise ValueError(f'Modbus 例外碼 {frame[2]:02X}；可切換到已驗證的位址 0–1')
    if frame[1] != 3 or frame[2] != count * 2 or len(frame) != count * 2 + 5:
        raise ValueError('回應功能碼或資料長度不符')
    return list(struct.unpack('>' + 'H' * count, frame[3:-2]))

def read_registers(count):
    # Fixed function 03, start 0, unit 1. No user-supplied packet or write code.
    body = struct.pack('>BBHH', UNIT, 3, 0, count)
    request = body + struct.pack('<H', crc16(body))
    with socket.create_connection((HOST, PORT), timeout=3) as sock:
        sock.settimeout(3)
        sock.sendall(request)
        head = recv_exact(sock, 3)
        if head[1] == 0x83:
            frame = head + recv_exact(sock, 2)
        elif head[1] == 3 and head[2] == count * 2:
            frame = head + recv_exact(sock, head[2] + 2)
        else:
            raise ValueError('非預期 Modbus 回應標頭')
    values = decode(frame, count)
    pairs = []
    for index in range(0, count, 2):
        raw = struct.pack('>HH', *values[index:index+2])
        floats = [struct.unpack('>f', raw)[0], struct.unpack('>f', raw[2:] + raw[:2])[0]]
        pairs.append({'address': index, 'floats': [v if math.isfinite(v) else None for v in floats]})
    return {'time': datetime.now(timezone.utc).isoformat(), 'start': 0, 'count': count,
            'registers': values, 'pairs': pairs, 'response_hex': frame.hex(' '), 'crc_ok': True}

def record(data):
    exists = LOG.exists() and LOG.stat().st_size > 0
    with LOG.open('a', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        if not exists:
            writer.writeheader()
        row = {k: data[k] for k in FIELDS[:4]}
        row.update({f'r{i}': value for i, value in enumerate(data['registers'])})
        writer.writerow(row)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, content_type='application/json; charset=utf-8'):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)

    def local_request(self):
        return self.headers.get('Host') in (f'127.0.0.1:{HTTP_PORT}', f'localhost:{HTTP_PORT}')

    def do_GET(self):
        if not self.local_request():
            return self.send(403, {'error': 'Local host only'})
        if self.path == '/':
            return self.send(200, (ROOT / 'index.html').read_bytes(), 'text/html; charset=utf-8')
        if self.path == '/health':
            return self.send(200, {'ok': True, 'device': f'{HOST}:{PORT}', 'read_only': True})
        if self.path == '/export.csv':
            with LOCK:
                content = LOG.read_bytes() if LOG.exists() else (','.join(FIELDS)+'\r\n').encode()
            return self.send(200, b'\xef\xbb\xbf' + content, 'text/csv; charset=utf-8')
        self.send(404, {'error': 'Not found'})

    def do_POST(self):
        global LAST_ATTEMPT
        if (not self.local_request() or self.headers.get('Origin') not in
                (f'http://127.0.0.1:{HTTP_PORT}', f'http://localhost:{HTTP_PORT}')
                or self.headers.get('X-Observer') != 'read-only'):
            return self.send(403, {'error': 'Local observer only'})
        if self.path != '/api/sample':
            return self.send(404, {'error': 'Not found'})
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length < 100:
                raise ValueError('Invalid request length')
            count = json.loads(self.rfile.read(length)).get('count')
            if type(count) is not int or count not in (2, 16):
                raise ValueError('Only 2 or 16 read registers allowed')
        except (ValueError, AttributeError) as error:
            return self.send(400, {'error': str(error)})
        with LOCK:
            if time.monotonic() - LAST_ATTEMPT < 1.8:
                return self.send(429, {'error': '請稍候；最多每 2 秒讀取一次'})
            LAST_ATTEMPT = time.monotonic()
            try:
                data = read_registers(count)
                try:
                    record(data)
                    data['log_saved'] = True
                except OSError:
                    data['log_saved'] = False
                self.send(200, data)
            except (OSError, ValueError) as error:
                self.send(502, {'error': str(error) or '設備逾時，未收到回應'})

if __name__ == '__main__':
    print(f'唯讀觀察介面 http://127.0.0.1:{HTTP_PORT} — {HOST}:{PORT}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', HTTP_PORT), Handler).serve_forever()
