import contextlib
import io
import socket
import struct
import threading
import unittest

from set_station import build_write, main, write_reply_problem
from server import crc16


def frame(body):
    return body + struct.pack('<H', crc16(body))


class FakeM7065:
    """模擬 M-7065D：站號暫存器 484、模組名稱 482–483、鮑率 485、Host Watchdog 逾時 488；
    線圈可讀寫（功能碼 01／05）。收到改站號的寫入會真的改站號。
    ignore_writes=True 模擬 Host Watchdog 逾時後不接受輸出指令。"""

    def __init__(self, station=1, supports_06=True, ignore_writes=False):
        self.station = station
        self.supports_06 = supports_06
        self.ignore_writes = ignore_writes
        self.coils = {}

    def handle(self, request):
        if request[0] != self.station:
            return None
        function = request[1]
        if function == 1:
            start, count = struct.unpack('>HH', request[2:6])
            data = bytearray((count + 7) // 8)
            for i in range(count):
                data[i // 8] |= self.coils.get(start + i, 0) << (i % 8)
            return frame(bytes([self.station, 1, len(data)]) + bytes(data))
        if function == 5:
            address, value = struct.unpack('>HH', request[2:6])
            if not self.ignore_writes:
                self.coils[address] = 1 if value == 0xFF00 else 0
            return request
        if function == 3:
            start, count = struct.unpack('>HH', request[2:6])
            registers = {482: 0x7065, 483: 0, 484: self.station, 485: 6, 488: 255}
            values = [registers.get(address, 0) for address in range(start, start + count)]
            return frame(bytes([self.station, 3, count * 2]) + struct.pack(f'>{count}H', *values))
        if function == 6 and self.supports_06 and request[2:4] == b'\x01\xe4':
            self.station = struct.unpack('>H', request[4:6])[0]
            return request
        if function == 0x46 and request[2] == 4:
            old, self.station = self.station, request[3]
            return frame(bytes([old, 0x46, 0x04, 0, 0, 0, 0]))
        return frame(bytes([request[0], function | 0x80, 0x02]))


class FakeMeter:
    """模擬電表：任何讀取都回傳 0（模組名稱不是 0x7065），其他功能碼回例外碼 01。"""

    def __init__(self, station=1):
        self.station = station

    def handle(self, request):
        if request[0] != self.station:
            return None
        if request[1] == 3:
            count = struct.unpack('>H', request[4:6])[0]
            return frame(bytes([self.station, 3, count * 2]) + bytes(count * 2))
        return frame(bytes([self.station, request[1] | 0x80, 0x01]))


class FakeBus:
    """本機假 SOYAL：每條 TCP 連線收一個請求，交給匯流排上的設備回應。"""

    def __init__(self, *devices):
        self.devices = devices
        self.requests = []
        self.server = socket.socket()
        self.server.bind(('127.0.0.1', 0))
        self.server.listen(8)
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            with conn:
                request = conn.recv(64)
                self.requests.append(request)
                for device in self.devices:
                    reply = device.handle(request)
                    if reply:
                        conn.sendall(reply)
                        break

    def writes(self):
        return [r for r in self.requests if len(r) > 1 and r[1] in (5, 6, 0x46)]

    def run(self, *args, tool=main):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = tool(['--host', '127.0.0.1', '--port', str(self.port), '--wait', '0.5', *args])
        self.server.close()
        return code, output.getvalue()


class PacketTests(unittest.TestCase):
    def test_write_06_packet(self):
        self.assertEqual(build_write(1, 2, '06')[:6], bytes.fromhex('01 06 01 e4 00 02'))

    def test_write_46_packet(self):
        self.assertEqual(build_write(1, 2, '46')[:7], bytes.fromhex('01 46 04 02 00 00 00'))

    def test_reply_checks(self):
        request = build_write(1, 2, '06')
        self.assertIsNone(write_reply_problem(request, request, '06'))
        self.assertIn('--method 46', write_reply_problem(frame(bytes([1, 0x86, 2])), request, '06'))
        self.assertEqual(write_reply_problem(b'', request, '06'), '沒有回應')


class StationToolTests(unittest.TestCase):
    def test_dry_run_does_not_write(self):
        module = FakeM7065()
        bus = FakeBus(module)
        code, output = bus.run('--from', '1', '--to', '2')
        self.assertEqual(code, 0)
        self.assertEqual(module.station, 1)
        self.assertEqual(bus.writes(), [])
        self.assertIn('沒有寫入', output)

    def test_write_and_verify(self):
        module = FakeM7065()
        bus = FakeBus(module)
        code, output = bus.run('--from', '1', '--to', '2', '--yes')
        self.assertEqual(code, 0, output)
        self.assertEqual(module.station, 2)
        self.assertEqual(len(bus.writes()), 1)
        self.assertIn('✓ 站號 2 回應正常', output)

    def test_meter_on_bus_is_never_written(self):
        bus = FakeBus(FakeMeter())
        code, output = bus.run('--from', '1', '--to', '2', '--yes')
        self.assertEqual(code, 1)
        self.assertEqual(bus.writes(), [])
        self.assertIn('不是 M-7065D', output)

    def test_target_station_in_use(self):
        module = FakeM7065(station=1)
        bus = FakeBus(module, FakeM7065(station=2))
        code, output = bus.run('--from', '1', '--to', '2', '--yes')
        self.assertEqual(code, 1)
        self.assertEqual(module.station, 1)
        self.assertEqual(bus.writes(), [])
        self.assertIn('撞號', output)

    def test_old_firmware_suggests_method_46(self):
        module = FakeM7065(supports_06=False)
        bus = FakeBus(module)
        code, output = bus.run('--from', '1', '--to', '2', '--yes')
        self.assertEqual(code, 1)
        self.assertEqual(module.station, 1)
        self.assertIn('--method 46', output)

    def test_method_46(self):
        module = FakeM7065(supports_06=False)
        bus = FakeBus(module)
        code, output = bus.run('--from', '1', '--to', '2', '--method', '46', '--yes')
        self.assertEqual(code, 0, output)
        self.assertEqual(module.station, 2)

    def test_cannot_take_meter_station(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(['--from', '2', '--to', '1'])


if __name__ == '__main__':
    unittest.main()
