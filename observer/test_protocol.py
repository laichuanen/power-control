import struct
import unittest
from server import crc16, decode, recv_exact

class ProtocolTests(unittest.TestCase):
    def test_captured_real_response(self):
        self.assertEqual(decode(bytes.fromhex('01 03 04 42 ed e9 f3 71 ab'), 2), [17133, 59891])

    def test_bad_crc_is_not_measurement(self):
        with self.assertRaisesRegex(ValueError, 'CRC'):
            decode(bytes.fromhex('01 03 04 42 ed e9 f2 71 ab'), 2)

    def test_exception_not_measurement(self):
        body = bytes.fromhex('01 83 02')
        with self.assertRaisesRegex(ValueError, '例外碼 02'):
            decode(body + struct.pack('<H', crc16(body)), 2)

    def test_wrong_station_rejected(self):
        body = bytes.fromhex('02 03 04 42 ed e9 f3')
        with self.assertRaisesRegex(ValueError, '站號'):
            decode(body + struct.pack('<H', crc16(body)), 2)

    def test_partial_tcp_frames(self):
        class Socket:
            def __init__(self): self.parts = iter([b'\x01', b'\x03\x04'])
            def recv(self, n): return next(self.parts)
        self.assertEqual(recv_exact(Socket(), 3), b'\x01\x03\x04')

    def test_closed_connection(self):
        class Socket:
            def recv(self, n): return b''
        with self.assertRaises(ValueError): recv_exact(Socket(), 3)

if __name__ == '__main__': unittest.main()
