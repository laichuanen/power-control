import contextlib
import csv
import io
import tempfile
import unittest
from pathlib import Path

import relay
from relay import build_write_coil, write_reply_problem
from test_set_station import FakeBus, FakeM7065, FakeMeter


class PacketTests(unittest.TestCase):
    def test_on_off_packets(self):
        self.assertEqual(build_write_coil(2, 0, True)[:6], bytes.fromhex('02 05 00 00 ff 00'))
        self.assertEqual(build_write_coil(2, 4, False)[:6], bytes.fromhex('02 05 00 04 00 00'))

    def test_reply_checks(self):
        request = build_write_coil(2, 0, True)
        self.assertIsNone(write_reply_problem(request, request))
        self.assertEqual(write_reply_problem(b'', request), '沒有回應')
        self.assertIn('例外碼 04', write_reply_problem(bytes.fromhex('02 85 04 00 00'), request))


class RelayToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original_log = relay.LOG
        relay.LOG = Path(self.temp.name) / 'relay-log.csv'

    def tearDown(self):
        relay.LOG = self.original_log
        self.temp.cleanup()

    def log_rows(self):
        if not relay.LOG.exists():
            return []
        with relay.LOG.open(encoding='utf-8') as file:
            return list(csv.DictReader(file))

    def test_status_is_read_only(self):
        module = FakeM7065(station=2)
        bus = FakeBus(module)
        code, output = bus.run(tool=relay.main)
        self.assertEqual(code, 0, output)
        self.assertEqual(bus.writes(), [])
        self.assertIn('RL1=OFF', output)
        self.assertIn('上電值', output)
        self.assertIn('255（25.5 秒）', output)

    def test_dry_run_does_not_write(self):
        module = FakeM7065(station=2)
        bus = FakeBus(module)
        code, output = bus.run('--relay', '1', '--on', tool=relay.main)
        self.assertEqual(code, 0)
        self.assertEqual(bus.writes(), [])
        self.assertEqual(module.coils.get(0, 0), 0)
        self.assertIn('沒有寫入', output)
        self.assertEqual(self.log_rows(), [])

    def test_switch_on_then_off(self):
        module = FakeM7065(station=2)
        code, output = FakeBus(module).run('--relay', '1', '--on', '--yes', tool=relay.main)
        self.assertEqual(code, 0, output)
        self.assertEqual(module.coils[0], 1)
        self.assertIn('✓ RL1 現在是 ON', output)

        code, output = FakeBus(module).run('--relay', '1', '--off', '--yes', tool=relay.main)
        self.assertEqual(code, 0, output)
        self.assertEqual(module.coils[0], 0)
        self.assertEqual([row['command'] for row in self.log_rows()], ['ON', 'OFF'])
        self.assertEqual({row['result'] for row in self.log_rows()}, {'ok'})

    def test_other_relays_untouched(self):
        module = FakeM7065(station=2)
        code, _ = FakeBus(module).run('--relay', '3', '--on', '--yes', tool=relay.main)
        self.assertEqual(code, 0)
        self.assertEqual(module.coils, {2: 1})

    def test_readback_mismatch_is_failure(self):
        module = FakeM7065(station=2, ignore_writes=True)
        code, output = FakeBus(module).run('--relay', '1', '--on', '--yes', tool=relay.main)
        self.assertEqual(code, 1)
        self.assertIn('和指令不符', output)
        self.assertEqual(self.log_rows()[0]['result'], 'failed')

    def test_not_m7065_is_never_written(self):
        bus = FakeBus(FakeMeter(station=2))
        code, output = bus.run('--relay', '1', '--on', '--yes', tool=relay.main)
        self.assertEqual(code, 1)
        self.assertEqual(bus.writes(), [])
        self.assertIn('不是 M-7065D', output)

    def test_argument_errors(self):
        for argv in (['--unit', '1'], ['--on'], ['--relay', '6', '--on'], ['--relay', '1']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                relay.main(argv)


if __name__ == '__main__':
    unittest.main()
