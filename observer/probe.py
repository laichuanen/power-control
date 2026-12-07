"""唯讀診斷工具：經 SOYAL 送「讀取」指令，印出原始送出／收到的位元組。

只會送讀取類指令：Modbus 功能碼 01／02／03／04，以及幾個唯讀的 DCON 查詢。不寫入任何設備。
請勿和 server.py 同時執行（RS-485 同一時間只能有一個請求）。

電表 ACS-13M（站號 1）：
  python probe.py --float                  讀暫存器 0–15，解成 Float32（電壓、電流、功率）
  python probe.py --float --times 30       每 2 秒一次，共 30 次
  python probe.py --unit 2                 反向對照：沒有站號 2 的設備時應該逾時

M-7065D（RS-485 上只接它時，出廠站號 1）：
  python probe.py --start 480 --count 6    讀韌體版本、模組名稱、站號、鮑率（功能碼 03）
  python probe.py --function 1 --count 5   讀繼電器 RL1–RL5（功能碼 01）
  python probe.py --function 2 --count 4   讀數位輸入 IN1–IN4（功能碼 02）
  python probe.py --dcon '$012'            Modbus 沒回應時，改用 DCON 協定讀模組設定
                                           （PowerShell 要用單引號，否則 $ 會被當成變數）
"""
import argparse
import re
import socket
import struct
import time
from datetime import datetime

from server import HOST, PORT, crc16

READ_FUNCTIONS = {1: '讀線圈', 2: '讀離散輸入', 3: '讀保持暫存器', 4: '讀輸入暫存器'}
MAX_COUNT = {1: 2000, 2: 2000, 3: 125, 4: 125}
EXCEPTIONS = {1: '不支援這個功能碼', 2: '位址不存在', 3: '數值不合法', 4: '設備內部錯誤'}

# M-7065D 位址，出自 ICP DAS M-7000 Address Mapping Table V1.18，已換成 0 起算的 PDU 位址
M7065_COILS = {
    **{i: f'RL{i + 1}' for i in range(5)},
    **{128 + i: f'RL{i + 1} 安全值' for i in range(5)},
    **{160 + i: f'RL{i + 1} 上電值' for i in range(5)},
    256: '協定（0 = DCON，1 = Modbus）',
    257: 'Modbus 模式（0 = RTU，1 = ASCII）',
    259: 'Host Watchdog 模式',
    260: 'Host Watchdog 啟用',
    264: 'DI 反相',
    265: 'DO 反相',
    269: 'Host Watchdog 逾時狀態',
    272: '重新上電旗標',
}
M7065_INPUTS = {i: f'IN{i + 1}' for i in range(4)}
M7065_REGISTERS = {
    480: '韌體版本（低位字）',
    481: '韌體版本（高位字）',
    482: '模組名稱（低位字）',
    483: '模組名稱（高位字）',
    484: '站號',
    485: '鮑率／格式',
    487: 'Modbus 回應延遲（ms）',
    488: 'Host Watchdog 逾時（單位 0.1 秒）',
}
BAUD = {3: 1200, 4: 2400, 5: 4800, 6: 9600, 7: 19200, 8: 38400, 9: 57600, 10: 115200}
FORMAT = {0: 'N,8,1', 1: 'N,8,2', 2: 'E,8,1', 3: 'O,8,1'}

# 只允許唯讀的 DCON 查詢：$AA2 設定、$AAF 韌體、$AAM 名稱、$AAP 協定、$AA6 與 @AA 讀 I/O 狀態。
# 必須完全符合格式：$AAPN（設定協定）、@AA(Data)（設定輸出）等寫入指令都會被擋下。
DCON_READ_ONLY = re.compile(r'^(\$[0-9A-Fa-f]{2}[2FMP6]|@[0-9A-Fa-f]{2})$')


def build_request(unit, function, start, count):
    if function not in READ_FUNCTIONS:
        raise ValueError('只允許讀取功能碼 01–04')
    body = struct.pack('>BBHH', unit, function, start, count)
    return body + struct.pack('<H', crc16(body))


def expected_length(function, count):
    data = (count + 7) // 8 if function in (1, 2) else count * 2
    return 3 + data + 2


def is_read_only_dcon(command):
    return bool(DCON_READ_ONLY.match(command))


def collect(host, port, payload, wait, done):
    got = b''
    start = time.monotonic()
    with socket.create_connection((host, port), timeout=3) as sock:
        sock.sendall(payload)
        sock.settimeout(0.2)
        while time.monotonic() - start < wait and not done(got):
            try:
                block = sock.recv(256)
            except socket.timeout:
                continue
            if not block:
                break
            got += block
    return got, (time.monotonic() - start) * 1000


def query(host, port, unit, function, start, count, wait):
    """送一次讀取請求，回傳 (送出的封包, 收到的位元組, 毫秒)。"""
    request = build_request(unit, function, start, count)
    expected = expected_length(function, count)
    got, ms = collect(host, port, request, wait,
                      lambda data: len(data) >= expected or (len(data) >= 5 and data[1] & 0x80))
    return request, got, ms


def parse(got, unit, function, count):
    """驗證讀取回應並取出數值：功能碼 01／02 回傳 0／1 清單，03／04 回傳暫存器清單。
    回應不正常時丟出 ValueError，訊息是給人看的中文說明。"""
    if not got:
        raise ValueError('沒有任何回應')
    if len(got) < 5 or crc16(got[:-2]) != int.from_bytes(got[-2:], 'little'):
        raise ValueError('收到資料但 CRC 不對（可能是鮑率／格式不符、線路雜訊，或設備用的是 DCON 協定）')
    if got[0] != unit:
        raise ValueError(f'CRC 正確，但站號是 {got[0]}，不是 {unit}')
    if got[1] == function | 0x80:
        raise ValueError(f'設備回應例外碼 {got[2]:02X}（{EXCEPTIONS.get(got[2], "未知")}）')
    data_length = expected_length(function, count) - 5
    if got[1] != function or got[2] != data_length or len(got) != data_length + 5:
        raise ValueError('收到資料但功能碼或長度不符')
    data = got[3:-2]
    if function in (1, 2):
        return [(data[i // 8] >> (i % 8)) & 1 for i in range(count)]
    return list(struct.unpack(f'>{count}H', data))


def register_note(address, value):
    name = M7065_REGISTERS.get(address)
    if not name:
        return ''
    if address == 485:
        return f'  ← M-7065D {name}：{BAUD.get(value & 0x3F, "未知")} bps、{FORMAT[(value >> 6) & 3]}'
    return f'  ← M-7065D {name}'


def describe(got, unit, function, start, count, show_float=False):
    """回傳 (是否正常, 說明文字的每一行)。"""
    try:
        values = parse(got, unit, function, count)
    except ValueError as error:
        return False, [str(error)]

    lines = ['正常回應']
    if function in (1, 2):
        names = M7065_COILS if function == 1 else M7065_INPUTS
        for i, bit in enumerate(values):
            name = names.get(start + i)
            note = f'  ← M-7065D {name}' if name else ''
            lines.append(f'    位址 {start + i:4d} = {"ON " if bit else "OFF"}{note}')
    else:
        registers = values
        for i, value in enumerate(registers):
            lines.append(f'    位址 {start + i:4d} = {value:5d}（0x{value:04X}）{register_note(start + i, value)}')
        if show_float:
            for i in range(0, count - 1, 2):
                value = struct.unpack('>f', struct.pack('>HH', registers[i], registers[i + 1]))[0]
                lines.append(f'    Float32 位址 {start + i}–{start + i + 1} = {value:.4f}')
    return True, lines


def describe_dcon(got):
    if not got:
        return False, ['沒有任何回應']
    text = got.decode('ascii', errors='replace').rstrip('\r')
    if text.startswith('?'):
        return False, [f'模組認得這個站號，但指令無效：{text}']
    if text.startswith(('!', '>')):
        return True, [f'有效回應：{text}']
    return False, [f'收到非預期的內容：{text!r}']


def main():
    parser = argparse.ArgumentParser(description='唯讀診斷：送 Modbus 讀取指令或唯讀 DCON 查詢，印出原始封包')
    parser.add_argument('--host', default=HOST)
    parser.add_argument('--port', type=int, default=PORT)
    parser.add_argument('--unit', type=int, default=1, help='站號 1–247（預設 1）')
    parser.add_argument('--function', type=int, default=3, choices=sorted(READ_FUNCTIONS),
                        help='功能碼：1 讀線圈、2 讀離散輸入、3 讀保持暫存器（預設）、4 讀輸入暫存器')
    parser.add_argument('--start', type=int, default=0, help='起始位址，0 起算的 PDU 位址（預設 0）')
    parser.add_argument('--count', type=int, default=16, help='數量（預設 16）')
    parser.add_argument('--float', action='store_true', help='把暫存器兩兩解成 Float32 ABCD（電表用）')
    parser.add_argument('--dcon', metavar='CMD', help="改送唯讀 DCON 查詢，例如 '$012'、'$01M'、'$01P'、'@01'")
    parser.add_argument('--times', type=int, default=1, help='送幾次（預設 1）')
    parser.add_argument('--interval', type=float, default=2.0, help='每次間隔秒數（預設 2）')
    parser.add_argument('--wait', type=float, default=3.0, help='每次最多等幾秒（預設 3）')
    args = parser.parse_args()

    if args.dcon is not None:
        if not is_read_only_dcon(args.dcon):
            parser.error('只允許唯讀的 DCON 查詢：$AA2、$AAF、$AAM、$AAP、$AA6、@AA（AA 為兩位十六進位站號）')
        payload = args.dcon.encode('ascii') + b'\r'
        target = f'DCON 查詢 {args.dcon}'

        def done(got):
            return got.endswith(b'\r')

        def explain(got):
            return describe_dcon(got)
    else:
        if not 1 <= args.unit <= 247:
            parser.error('站號須為 1–247')
        if not 1 <= args.count <= MAX_COUNT[args.function]:
            parser.error(f'功能碼 {args.function:02d} 的數量須為 1–{MAX_COUNT[args.function]}')
        if not 0 <= args.start or args.start + args.count > 65536:
            parser.error('位址超出 0–65535')
        payload = build_request(args.unit, args.function, args.start, args.count)
        expected = expected_length(args.function, args.count)
        last = args.start + args.count - 1
        target = (f'站號 {args.unit}，功能碼 {args.function:02d}（{READ_FUNCTIONS[args.function]}），'
                  f'位址 {args.start}–{last}')

        def done(got):
            return len(got) >= expected or (len(got) >= 5 and got[1] & 0x80)

        def explain(got):
            return describe(got, args.unit, args.function, args.start, args.count, args.float)

    print(f'目標 {args.host}:{args.port}，{target}，共 {args.times} 次（Ctrl+C 中止）')
    ok_count = 0
    try:
        for n in range(1, args.times + 1):
            stamp = datetime.now().strftime('%H:%M:%S')
            try:
                got, ms = collect(args.host, args.port, payload, args.wait, done)
            except OSError as error:
                print(f'[{n}] {stamp}  TCP 連線失敗：{error}')
            else:
                ok, lines = explain(got)
                ok_count += ok
                print(f'[{n}] {stamp}  送出 {payload.hex(" ")}')
                print(f'    收到 {len(got)} bytes（{ms:.0f} ms）：{got.hex(" ") or "—"}')
                print(f'    → {lines[0]}')
                for line in lines[1:]:
                    print(line)
            if n < args.times:
                time.sleep(args.interval)
    except KeyboardInterrupt:
        print('已中止')
    print(f'成功 {ok_count} 次')


if __name__ == '__main__':
    main()
