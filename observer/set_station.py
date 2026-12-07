"""M-7065D 站號設定工具：把站號從 --from 改成 --to。⚠️ 這是會寫入設備的工具。

沒有加 --yes 時只做檢查（全部都是讀取），並印出將要送出的寫入封包，不會寫入。
執行前：停掉 server.py，並在 SOYAL 端拆下電表的 RS-485 線，讓匯流排上只有 M-7065D。

  python set_station.py --from 1 --to 2           只檢查，不寫入
  python set_station.py --from 1 --to 2 --yes     檢查通過後寫入，並讀回確認

寫入前的安全檢查（任何一項不通過就不寫入）：
  1. 站號 --from 的模組名稱必須是 0x7065（M-7065D）。電表若還接在匯流排上，這一步會擋下。
  2. 站號 --from 的站號暫存器內容必須等於 --from。
  3. 站號 --to 目前必須沒有任何設備回應，避免兩台撞號。

寫入方式：
  預設         功能碼 06 寫暫存器 PDU 484（M-7000 Address Mapping Table V1.18，韌體 200 版以後）
  --method 46  功能碼 0x46 子功能 04（M-7065 手冊 Ver2.0 第 3.8.2 節，舊韌體）
"""
import argparse
import struct
import sys

from probe import BAUD, FORMAT, HOST, PORT, collect, crc16, parse, query

MODULE_NAME = 0x7065
NAME_REGISTER = 482
STATION_REGISTER = 484
METER_STATION = 1


def with_crc(body):
    return body + struct.pack('<H', crc16(body))


def build_write(old, new, method):
    if method == '06':
        return with_crc(struct.pack('>BBHH', old, 6, STATION_REGISTER, new))
    return with_crc(bytes([old, 0x46, 0x04, new, 0, 0, 0]))


def write_reply_problem(got, request, method):
    """寫入回應正常時回傳 None，不正常時回傳說明。"""
    if not got:
        return '沒有回應'
    if len(got) < 5 or crc16(got[:-2]) != int.from_bytes(got[-2:], 'little'):
        return f'回應 CRC 不對：{got.hex(" ")}'
    if got[1] & 0x80:
        hint = '；這個韌體可能不支援這種寫法，可改用 --method 46 再試' if method == '06' else ''
        return f'設備回應例外碼 {got[2]:02X}{hint}'
    if method == '06':
        return None if got == request else f'回應和送出的封包不一致：{got.hex(" ")}'
    if len(got) == 9 and got[1] == 0x46 and got[3] == 0:
        return None
    return f'回應內容不符：{got.hex(" ")}'


def read_registers(args, unit, start, count):
    _, got, _ = query(args.host, args.port, unit, 3, start, count, args.wait)
    return parse(got, unit, 3, count)


def run_checks(args):
    print(f'[1/3] 確認站號 {args.old} 是 M-7065D（讀模組名稱，暫存器 {NAME_REGISTER}–{NAME_REGISTER + 1}）')
    try:
        name = read_registers(args, args.old, NAME_REGISTER, 2)
    except ValueError as error:
        print(f'  ✗ 讀不到：{error}')
        print('    請確認 M-7065D 有電、RS-485 有接好、server.py 已停掉。')
        return False
    if name[0] != MODULE_NAME:
        print(f'  ✗ 模組名稱是 0x{name[0]:04X} 0x{name[1]:04X}，不是 M-7065D（0x7065）。')
        print('    可能是電表還接在匯流排上。為了安全，不寫入。')
        return False
    print('  ✓ 模組名稱 0x7065')

    print(f'[2/3] 確認站號 {args.old} 的站號暫存器（{STATION_REGISTER}）')
    try:
        station, setting = read_registers(args, args.old, STATION_REGISTER, 2)
    except ValueError as error:
        print(f'  ✗ 讀不到：{error}')
        return False
    if station != args.old:
        print(f'  ✗ 暫存器內容是 {station}，和 --from {args.old} 不一致，不寫入。')
        return False
    print(f'  ✓ 站號 {station}，通訊設定 {BAUD.get(setting & 0x3F, "未知")} bps、{FORMAT[(setting >> 6) & 3]}')

    print(f'[3/3] 確認站號 {args.new} 目前沒有設備回應')
    _, got, _ = query(args.host, args.port, args.new, 3, NAME_REGISTER, 2, args.wait)
    if got:
        print(f'  ✗ 站號 {args.new} 有回應（{got.hex(" ")}），改過去會撞號，不寫入。')
        return False
    print(f'  ✓ 站號 {args.new} 沒有設備')
    return True


def verify(args):
    print(f'[驗證] 用站號 {args.new} 讀回站號暫存器')
    try:
        station = read_registers(args, args.new, STATION_REGISTER, 1)[0]
    except ValueError as error:
        print(f'  ✗ 站號 {args.new} 讀不到：{error}')
    else:
        if station == args.new:
            print(f'  ✓ 站號 {args.new} 回應正常，站號暫存器 = {station}')
            print(f'完成。請把 M-7065D 斷電再上電，然後執行：')
            print(f'  python probe.py --unit {args.new} --start 480 --count 6')
            print(f'確認重新上電後站號仍是 {args.new}。')
            return True
        print(f'  ✗ 站號 {args.new} 有回應，但站號暫存器是 {station}')
        return False

    try:
        read_registers(args, args.old, STATION_REGISTER, 1)
    except ValueError:
        print(f'  新舊站號都沒有回應。請把 M-7065D 斷電再上電，再用 probe.py 分別查站號 {args.new} 和 {args.old}。')
    else:
        print(f'  模組還在用舊站號 {args.old}，寫入沒有生效。可能需要重新上電才會套用：')
        print(f'  斷電再上電後執行 python probe.py --unit {args.new} --start 484 --count 1。')
        if args.method == '06':
            print('  若仍是舊站號，改用 --method 46 再試一次。')
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description='M-7065D 站號設定（會寫入設備；不加 --yes 只做檢查）')
    parser.add_argument('--from', dest='old', type=int, required=True, help='目前站號（出廠是 1）')
    parser.add_argument('--to', dest='new', type=int, required=True, help='新站號，例如 2')
    parser.add_argument('--method', choices=('06', '46'), default='06', help='寫入方式（預設 06）')
    parser.add_argument('--yes', action='store_true', help='檢查通過後真的寫入')
    parser.add_argument('--host', default=HOST)
    parser.add_argument('--port', type=int, default=PORT)
    parser.add_argument('--wait', type=float, default=2.0, help='每次最多等幾秒（預設 2）')
    args = parser.parse_args(argv)
    if not (1 <= args.old <= 247 and 1 <= args.new <= 247):
        parser.error('站號須為 1–247')
    if args.old == args.new:
        parser.error('新舊站號相同')
    if args.new == METER_STATION:
        parser.error(f'站號 {METER_STATION} 是電表在用的，不能改成 {METER_STATION}')

    print(f'M-7065D 站號設定：{args.old} → {args.new}，經 {args.host}:{args.port}')
    try:
        if not run_checks(args):
            return 1
        request = build_write(args.old, args.new, args.method)
        description = (f'功能碼 06，暫存器 {STATION_REGISTER} = {args.new}' if args.method == '06'
                       else f'功能碼 0x46 子功能 04，新站號 {args.new}')
        print(f'將送出的寫入封包：{request.hex(" ")}（{description}）')
        if not args.yes:
            print('只做了檢查，沒有寫入。確認無誤後加上 --yes 再執行一次。')
            return 0

        expected = 8 if args.method == '06' else 9
        got, ms = collect(args.host, args.port, request, args.wait,
                          lambda data: len(data) >= expected or (len(data) >= 5 and data[1] & 0x80))
        print(f'[寫入] 已送出，收到 {len(got)} bytes（{ms:.0f} ms）：{got.hex(" ") or "—"}')
        problem = write_reply_problem(got, request, args.method)
        if problem:
            print(f'  ✗ {problem}')
            print('  接下來讀回確認實際狀態：')
        else:
            print('  ✓ 設備確認收到')
        return 0 if verify(args) else 1
    except OSError as error:
        print(f'TCP 連線失敗：{error}')
        return 1
    except KeyboardInterrupt:
        print('已中止')
        return 1


if __name__ == '__main__':
    sys.exit(main())
