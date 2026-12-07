"""Audit saved frames without using the observer's decoder; never contacts hardware."""
import csv
import json
import math
import struct
from pathlib import Path

root = Path(__file__).resolve().parent

# Table-driven Modbus CRC, separate from the live reader implementation.
table = []
for byte in range(256):
    c = byte
    for _ in range(8):
        c = (c >> 1) ^ (0xA001 if c & 1 else 0)
    table.append(c)

def crc(data):
    c = 0xFFFF
    for byte in data:
        c = (c >> 8) ^ table[(c ^ byte) & 255]
    return c

assert crc(bytes.fromhex('01 03 00 00 00 02')) == 0x0BC4
with (root / 'observations.csv').open(encoding='utf-8-sig', newline='') as f:
    rows = list(csv.DictReader(f))
valid, issues, means, sums = [], [], [], []
for line, row in enumerate(rows, 2):
    try:
        frame = bytes.fromhex(row['response_hex'])
        count = int(row['count'])
        assert int(row['start']) == 0
        assert frame[:3] == bytes([1, 3, count * 2])
        assert len(frame) == 5 + count * 2
        assert crc(frame[:-2]) == int.from_bytes(frame[-2:], 'little')
        regs = struct.unpack('>' + 'H' * count, frame[3:-2])
        assert all(int(row[f'r{i}']) == value for i, value in enumerate(regs))
        floats = struct.unpack('>' + 'f' * (count // 2), frame[3:-2])
        assert all(math.isfinite(v) for v in floats)
        if count == 16:
            means.append(abs(floats[3] - (floats[1] + floats[2]) / 2))
            sums.append(abs(floats[6] - (floats[4] + floats[5])))
        valid.append({'time': row['time'], 'float32_abcd': floats})
    except (AssertionError, ValueError, KeyError, struct.error):
        issues.append(line)
report = {'saved_rows_checked': len(rows), 'valid_frames_and_matching_csv': len(valid),
          'invalid_csv_lines': issues,
          'max_absolute_error_r6_mean_of_r2_r4': max(means, default=None),
          'max_absolute_error_r12_sum_of_r8_r10': max(sums, default=None),
          'latest': valid[-1] if valid else None,
          'conclusion': 'Packet and CSV integrity can be verified. Register meaning, unit, CT scale, and device model are NOT established by these checks.'}
(root / 'data-audit.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))
