"""M-7065D 繼電器工具：讀狀態、開關單一繼電器。⚠️ 開關會寫入設備。

  python relay.py                          讀 RL1–RL5 狀態與相關設定（只讀）
  python relay.py --relay 1 --on           只檢查，印出將送出的封包，不寫入
  python relay.py --relay 1 --on --yes     打開 RL1（RL1COM 與 RL1NO 接通）
  python relay.py --relay 1 --off --yes    關閉 RL1

預設站號 2（改過站號的 M-7065D），不允許站號 1（電表）。
寫入前會確認對象是 M-7065D（模組名稱 0x7065），寫完立刻讀回確認，並記錄到 relay-log.csv。
電工接好之後：RL1 ON = 接觸器吸合 = 房間有電；RL1 OFF = 房間斷電。
請勿和 server.py 同時執行（RS-485 同一時間只能有一個請求）。
"""
import argparse
import csv
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

from probe import HOST, PORT, collect, parse, query
from set_station import MODULE_NAME, NAME_REGISTER, METER_STATION, read_registers, with_crc

RELAYS = 5
LOG = Path(__file__).resolve().parent / 'relay-log.csv'
LOG_FIELDS = ['time', 'unit', 'relay', 'command', 'packet', 'reply', 'reply_ok', 'readback', 'result']

# 只讀的狀態項目：(標題, 功能碼, 起始位址, 數量)，位址出自 M-7000 Address Mapping Table V1.18
STATUS_ITEMS = [
    ('繼電器目前狀態', 1, 0, RELAYS),
    ('上電值（模組上電時的狀態）', 1, 160, RELAYS),
    ('安全值（Host Watchdog 觸發時的狀態）', 1, 128, RELAYS),
    ('Host Watchdog 啟用', 1, 260, 1),
    ('Host Watchdog 逾時狀態', 1, 269, 1),
    ('Host Watchdog 逾時（單位 0.1 秒）', 3, 488, 1),
]


def build_write_coil(unit, address, on):
    return with_crc(struct.pack('>BBHH', unit, 5, address, 0xFF00 if on else 0x0000))


def write_reply_problem(got, request):
    """寫入回應正常時回傳 None，不正常時回傳說明。"""
    if not got:
        return '沒有回應'
    if len(got) >= 5 and got[1] & 0x80:
        return f'設備回應例外碼 {got[2]:02X}'
    if got != request:
        return f'回應和送出的封包不一致：{got.hex(" ")}'
    return None


def read_bits(args, start, count):
    _, got, _ = query(args.host, args.port, args.unit, 1, start, count, args.wait)
    return parse(got, args.unit, 1, count)


def on_off(bits):
    return '  '.join(f'RL{i + 1}={"ON" if bit else "OFF"}' for i, bit in enumerate(bits))


def check_module(args):
    try:
        name = read_registers(args, args.unit, NAME_REGISTER, 2)
    except ValueError as error:
        print(f'  ✗ 站號 {args.unit} 讀不到模組名稱：{error}')
        print('    請確認 M-7065D 有電、RS-485 有接好、站號正確、server.py 已停掉。')
        return False
    if name[0] != MODULE_NAME:
        print(f'  ✗ 站號 {args.unit} 的模組名稱是 0x{name[0]:04X}，不是 M-7065D（0x7065），不操作。')
        return False
    print(f'  ✓ 站號 {args.unit} 是 M-7065D')
    return True


def show_status(args):
    print(f'M-7065D 狀態，站號 {args.unit}，經 {args.host}:{args.port}（全部是讀取）')
    if not check_module(args):
        return 1
    for title, function, start, count in STATUS_ITEMS:
        try:
            if function == 1:
                values = read_bits(args, start, count)
                text = on_off(values) if count == RELAYS else ('是' if values[0] else '否')
            else:
                values = read_registers(args, args.unit, start, count)
                text = f'{values[0]}（{values[0] / 10:.1f} 秒）'
        except ValueError as error:
            text = f'讀不到：{error}'
        print(f'  {title}：{text}')
    return 0


def log_action(row):
    exists = LOG.exists() and LOG.stat().st_size > 0
    with LOG.open('a', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=LOG_FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def switch(args):
    target = args.on
    command = 'ON' if target else 'OFF'
    address = args.relay - 1
    print(f'M-7065D RL{args.relay} → {command}，站號 {args.unit}，經 {args.host}:{args.port}')

    print('[1/2] 確認對象是 M-7065D')
    if not check_module(args):
        return 1
    print('[2/2] 讀目前繼電器狀態')
    try:
        before = read_bits(args, 0, RELAYS)
    except ValueError as error:
        print(f'  ✗ 讀不到：{error}')
        return 1
    print(f'  {on_off(before)}')
    if before[address] == target:
        print(f'  RL{args.relay} 已經是 {command}，仍會送出指令（重複送不會有副作用）')

    request = build_write_coil(args.unit, address, target)
    print(f'將送出的寫入封包：{request.hex(" ")}（功能碼 05，線圈 {address} = {command}）')
    print(f'電工接好之後，這個動作代表房間{"送電" if target else "斷電"}。')
    if not args.yes:
        print('只做了檢查，沒有寫入。確認無誤後加上 --yes 再執行一次。')
        return 0

    got, ms = collect(args.host, args.port, request, args.wait,
                      lambda data: len(data) >= 8 or (len(data) >= 5 and data[1] & 0x80))
    print(f'[寫入] 已送出，收到 {len(got)} bytes（{ms:.0f} ms）：{got.hex(" ") or "—"}')
    problem = write_reply_problem(got, request)
    print(f'  ✗ {problem}' if problem else '  ✓ 設備確認收到')

    print('[驗證] 讀回繼電器狀態')
    try:
        after = read_bits(args, 0, RELAYS)
    except ValueError as error:
        after = None
        print(f'  ✗ 讀不到：{error}')
    else:
        print(f'  {on_off(after)}')
    success = after is not None and after[address] == target
    if success:
        print(f'  ✓ RL{args.relay} 現在是 {command}。面板上的 RL{args.relay} 燈應該{"亮" if target else "熄滅"}，'
              f'並聽到「喀」一聲。')
    elif after is not None:
        print(f'  ✗ RL{args.relay} 讀回來還是 {"ON" if after[address] else "OFF"}，和指令不符。'
              f'請用 python relay.py 查看 Host Watchdog 逾時狀態。')

    try:
        log_action({
            'time': datetime.now(timezone.utc).isoformat(),
            'unit': args.unit,
            'relay': args.relay,
            'command': command,
            'packet': request.hex(' '),
            'reply': got.hex(' '),
            'reply_ok': problem is None,
            'readback': '' if after is None else on_off(after),
            'result': 'ok' if success else 'failed',
        })
        print(f'已記錄到 {LOG.name}')
    except OSError as error:
        print(f'⚠️ 無法寫入紀錄檔 {LOG.name}：{error}')
    return 0 if success else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description='M-7065D 繼電器：讀狀態（只讀），或開關單一繼電器（要加 --yes 才寫入）')
    parser.add_argument('--unit', type=int, default=2, help='M-7065D 站號（預設 2）')
    parser.add_argument('--relay', type=int, help='要開關的繼電器 1–5')
    state = parser.add_mutually_exclusive_group()
    state.add_argument('--on', dest='on', action='store_const', const=True, help='打開（COM 與 NO 接通）')
    state.add_argument('--off', dest='on', action='store_const', const=False, help='關閉')
    parser.add_argument('--yes', action='store_true', help='檢查通過後真的寫入')
    parser.add_argument('--host', default=HOST)
    parser.add_argument('--port', type=int, default=PORT)
    parser.add_argument('--wait', type=float, default=2.0, help='每次最多等幾秒（預設 2）')
    args = parser.parse_args(argv)
    if not 1 <= args.unit <= 247:
        parser.error('站號須為 1–247')
    if args.unit == METER_STATION:
        parser.error(f'站號 {METER_STATION} 是電表，不能當成繼電器模組操作')
    if args.relay is None and args.on is not None:
        parser.error('--on／--off 要搭配 --relay 指定第幾個繼電器')
    if args.relay is not None:
        if not 1 <= args.relay <= RELAYS:
            parser.error(f'--relay 須為 1–{RELAYS}')
        if args.on is None:
            parser.error('要指定 --on 或 --off')

    try:
        return show_status(args) if args.relay is None else switch(args)
    except OSError as error:
        print(f'TCP 連線失敗：{error}')
        return 1
    except KeyboardInterrupt:
        print('已中止')
        return 1


if __name__ == '__main__':
    sys.exit(main())
