import socket
import struct
import threading
import unittest

from probe import (build_request, collect, describe, describe_dcon, expected_length,
                   is_read_only_dcon)
from server import crc16


def frame(hex_body):
    body = bytes.fromhex(hex_body)
    return body + struct.pack('<H', crc16(body))


class FakeDevice:
    """本機假設備：收到一個請求後，依序送出 replies 裡的每一段，然後關閉連線。"""

    def __init__(self, *replies):
        self.replies = replies
        self.received = b''
        self.server = socket.socket()
        self.server.bind(('127.0.0.1', 0))
        self.server.listen(1)
        self.port = self.server.getsockname()[1]
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        conn, _ = self.server.accept()
        with conn:
            self.received = conn.recv(64)
            for part in self.replies:
                conn.sendall(part)
        self.server.close()


class RequestTests(unittest.TestCase):
    def test_known_request_bytes(self):
        self.assertEqual(build_request(1, 3, 0, 2).hex(' '), '01 03 00 00 00 02 c4 0b')

    def test_read_coils_request(self):
        self.assertEqual(build_request(1, 1, 0, 5)[:6], bytes.fromhex('01 01 00 00 00 05'))

    def test_write_functions_rejected(self):
        for function in (5, 6, 15, 16):
            with self.assertRaises(ValueError):
                build_request(1, function, 0, 1)

    def test_expected_length(self):
        self.assertEqual(expected_length(1, 5), 6)
        self.assertEqual(expected_length(2, 9), 7)
        self.assertEqual(expected_length(3, 16), 37)


class DescribeTests(unittest.TestCase):
    def test_relay_bits(self):
        ok, lines = describe(frame('01 01 01 05'), 1, 1, 0, 5)
        self.assertTrue(ok)
        self.assertIn('ON   ← M-7065D RL1', lines[1])
        self.assertIn('OFF  ← M-7065D RL2', lines[2])
        self.assertIn('ON   ← M-7065D RL3', lines[3])

    def test_m7065_station_and_baud(self):
        ok, lines = describe(frame('01 03 04 00 01 00 06'), 1, 3, 484, 2)
        self.assertTrue(ok)
        self.assertIn('M-7065D 站號', lines[1])
        self.assertIn('9600 bps、N,8,1', lines[2])

    def test_meter_float(self):
        ok, lines = describe(bytes.fromhex('01 03 04 42 ed e9 f3 71 ab'), 1, 3, 0, 2, show_float=True)
        self.assertTrue(ok)
        self.assertIn('118.9569', lines[-1])

    def test_exception(self):
        ok, lines = describe(frame('01 81 02'), 1, 1, 0, 5)
        self.assertFalse(ok)
        self.assertIn('例外碼 02', lines[0])

    def test_bad_crc(self):
        ok, lines = describe(bytes.fromhex('01 01 01 05 00 00'), 1, 1, 0, 5)
        self.assertFalse(ok)
        self.assertIn('CRC', lines[0])

    def test_wrong_station(self):
        ok, lines = describe(frame('02 01 01 05'), 1, 1, 0, 5)
        self.assertFalse(ok)
        self.assertIn('站號是 2', lines[0])

    def test_no_reply(self):
        self.assertEqual(describe(b'', 1, 3, 0, 2), (False, ['沒有任何回應']))


class DconTests(unittest.TestCase):
    def test_read_only_commands_allowed(self):
        for command in ('$012', '$01F', '$01M', '$01P', '$016', '@01', '$002'):
            self.assertTrue(is_read_only_dcon(command), command)

    def test_write_commands_rejected(self):
        for command in ('$01P1', '@0105', '#011001', '%0102400600', '~01O7065', '$01C', '$015', ''):
            self.assertFalse(is_read_only_dcon(command), command)

    def test_dcon_replies(self):
        self.assertTrue(describe_dcon(b'!01400600\r')[0])
        self.assertFalse(describe_dcon(b'?01\r')[0])
        self.assertFalse(describe_dcon(b'')[0])


class CollectTests(unittest.TestCase):
    def test_split_reply_collected_until_complete(self):
        reply = frame('01 01 01 05')
        device = FakeDevice(reply[:2], reply[2:])
        request = build_request(1, 1, 0, 5)
        got, _ = collect('127.0.0.1', device.port, request, 2.0,
                         lambda data: len(data) >= expected_length(1, 5))
        device.thread.join(2)
        self.assertEqual(device.received, request)
        self.assertEqual(got, reply)

    def test_silent_device_returns_nothing(self):
        device = FakeDevice()
        got, _ = collect('127.0.0.1', device.port, build_request(2, 3, 0, 2), 0.5, lambda data: False)
        device.thread.join(2)
        self.assertEqual(got, b'')


if __name__ == '__main__':
    unittest.main()
