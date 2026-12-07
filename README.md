# power-control 智慧電控

透過 Modbus 讀取電表資料並遠端控制房間電源。
第一個目標是宿舍單房 PoC，最終規劃擴充到 66 間房。原始規劃的核心硬體如下：

| 設備 | 角色 | 狀態 |
|---|---|---|
| SOYAL AR-727-CM-485 | Ethernet 轉 RS-485 閘道器，電表與 Relay 模組共用 | 已通訊（型號未由程式辨識） |
| ADTEK ACS-13M | 智慧電表，量測用電 | 已通訊、已讀值 |
| US-CTV-16-100-2 | CT 比流器，提供電表電流訊號 | 已接上（測試時三次穿線） |
| ICP DAS M-7065D-G | Modbus RTU Relay I/O 模組，遠端控電（**不是 PLC**） | 尚未串接，沒有任何程式 |
| 士林 S-P30T（220VAC 線圈） | 電磁接觸器，實際切換房間電源 | 尚未串接 |
| Mean Well HDR-30-24 | 提供 M-7065D-G 的 24V DC 工作電源 | 尚未串接 |

另外規劃一台**網路交換器（Switch）**，放在後端和 AR-727 之間。它是網路基礎設施，不負責量電或控電，所以不列入核心設備，架構圖也沒有畫。詳見下方「網路與擴充」。

## 目前進度（2026-12-02 交接時點）

- **已完成**：本機「唯讀」觀察工具。可讀取電壓、I1、I2、平均電流、總有效功率，畫成曲線並存成 CSV，也能人工標記燈亮／燈滅。
- **未完成**：M-7065D-G 通訊與繼電器控制、S-P30T 接觸器切電、告警、電能（kWh）讀取、CT 倍率與量測精度校驗、現場資訊（位置、配線、I1／I2 對應的負載）。
- 程式只對站號 1（ACS-13M）送功能碼 03 讀取，**沒有任何寫入功能，也沒有和 M-7065D-G 通訊的程式**。
- 實機量測資料只有 2026-11-04 與 2026-11-11 兩天，共 2743 筆，全部來自站號 1。
- **測試接線為三次穿線**：電線在 CT 上繞 3 圈，畫面與 CSV 的電流、功率是實際值的 3 倍，程式沒有除以 3（見 `observer/index.html` 說明區塊）。

完整說明請看 [`docs/handover/宿舍電表專案交接報告.txt`](docs/handover/宿舍電表專案交接報告.txt)。

## 架構

![單房 PoC 架構圖](docs/architecture.svg)

下面是目前觀察工具的軟體資料流：

```
瀏覽器 observer/index.html
   │  每 2 秒 POST /api/sample {count: 16}
   ▼
observer/server.py（只監聽 127.0.0.1:8765，只用 Python 標準函式庫）
   │  Modbus RTU 封包：站號 1、功能碼 03、從位址 0 讀 16 個暫存器
   ▼
SOYAL 閘道器 192.168.1.127:1621（TCP ↔ RS-485）
   ▼
ACS-13 電表
```

暫存器對應（位址從 0 起算；格式為 Float32 ABCD，ratio=1，不需再乘 100）：

| 位址 | 欄位 | 單位 |
|---|---|---|
| 0–1 | 電壓 uAvg | V |
| 2–3 | 電流 I1 | A |
| 4–5 | 電流 I2 | A |
| 6–7 | 平均電流 iAvg | A |
| 12–13 | 總有效功率 pSum | W |

暫存器定義的來源與限制，見 [`reference/確認結果.txt`](reference/確認結果.txt)。
各設備之間的串接參數（TCP、RS-485、CT、M-7065D-G、接觸器）與可信度，見 [`docs/interfaces.md`](docs/interfaces.md)。

## 資料夾結構

| 資料夾 | 內容 | 原交接包位置 |
|---|---|---|
| `observer/` | 現行程式：`server.py`（後端）、`index.html`（前端，JS 寫在檔案內）、測試、`start.ps1` | `02_程式與操作/current-observer` |
| `reference/` | ACS-13 原廠定義、電表與 CT 規格書 | `02_程式與操作/reference` |
| `data/` | 交接時點的量測快照 `observations.csv`，以及驗證結果 | `04_量測紀錄與驗證` |
| `plc/` | `PLC_test.pdw`：永宏 Fatek FBs-20MC 的 WinProladder 工程檔，**不在原始架構內**，用途不明，見下方說明 | `03_PLC原始工程` |
| `tools/` | 安裝工具說明；安裝檔本身不在 repo 裡，見下一節 | `05_安裝工具` |
| `research/` | 拆解原廠軟體、產生網頁時用過的腳本，僅供追溯 | `06_研究與歷程` |
| `docs/handover/` | 交接報告、操作與維護、請先閱讀 | `00`、`01`、`02` |
| `docs/inventory/` | 原交接包的檔案清冊與 SHA256 | `07_檔案清冊` |

`observer/使用說明.txt` 裡的 `../reference/` 相對路徑仍然有效。
`docs/handover/` 內各文件提到的 `01_`～`07_` 資料夾編號是原交接包的位置，請對照上表。

## 不在 repo 裡、需從雲端下載的檔案

以下檔案已列在 `.gitignore`。請從原始交接包
`宿舍電表專案-20261207T030656Z-1-001.zip`（雲端硬碟上的「宿舍電表專案」資料夾）取得，
放到指定位置後用 SHA256 核對。

| 檔案 | 大小 | 放到 | 原交接包位置 | 用途 |
|---|---|---|---|---|
| `AD-SeeS-Mate_Ver_2_18_0.msi` | 294 MB | `tools/` | `05_安裝工具/` | ADTEK 原廠設定工具；ACS-13 定義的來源 |
| `SoyalDeviceTools.zip` | 29 MB | `tools/` | `05_安裝工具/` | SOYAL 閘道器工具 |
| `ModbusPollSetup64Bit.exe` | 4.3 MB | `tools/` | `05_安裝工具/` | Modbus 測試工具（授權需另外確認） |
| `main.b2fa5589.js` | 21 MB | `research/reference/vendor-assets/` | `06_研究與歷程/reference/vendor-assets/` | 從原廠軟體拆出的前端程式 |
| `ems.min.js` | 3.1 MB | `research/reference/vendor-assets/` | 同上 | 原廠解碼邏輯（float32／byteOrder 的依據） |
| `mqttws31.min.js` | 30 KB | `research/reference/vendor-assets/` | 同上 | 原廠使用的 MQTT 函式庫 |

SHA256：

```
bf0e360efd9f1d3755e6477dcb7a985e204f35ade4e7ca113898a4576ba7ddf9  AD-SeeS-Mate_Ver_2_18_0.msi
3b8b153c5cb5e9f9dc69f8a464d4f7843d4edab5df4d2ed6a9e22e9b176d8b65  SoyalDeviceTools.zip
446af3ba1b49a926671cfe1c018cb0058d49faf1cbb0a41a28cac58498b6ab77  ModbusPollSetup64Bit.exe
654beb056315fd41702745326f4dff908d9e6c4f08c761a439f62c5d18761577  main.b2fa5589.js
21187b1c81e7b7991f1854c8c81916a7dd11a9ea9b900f5d20e5179a6d486a12  ems.min.js
52996c041363e73475e8dca8d5b54b2d57749ddb4b62cd00e5ce16adb2bf7ad5  mqttws31.min.js
```

Windows 可用 `certutil -hashfile <檔名> SHA256` 核對。
AD-SeeS-Mate 也可以從原廠官網重新下載，網址記在 `reference/ACS-13-definition-source.json`。

## 啟動觀察工具

需要 Windows、Python 3（後端不需要 pip 安裝任何套件），以及能連到 `192.168.1.127:1621` 的網路。

```powershell
cd observer
python server.py
```

接著開啟 http://127.0.0.1:8765/ 。開頁後就會自動開始讀取；連續失敗 3 次會自動暫停。
也可以執行 `.\start.ps1`，在背景啟動服務並開啟瀏覽器。

- 讀取成功的資料會追加寫入 `observer/observations.csv`（這個檔案已列在 `.gitignore`）。如果要接續交接時的資料，先把 `data/observations.csv` 複製過去。
- 連線參數寫死在 `server.py` 開頭的 `HOST, PORT, UNIT`；`start.ps1` 的健康檢查也寫了端點，要改的話兩處都要改。
- 燈亮／燈滅標記存在瀏覽器的 localStorage，換電腦或換瀏覽器不會跟著走，請用「下載標記 CSV」匯出。

完整操作與排錯，見 [`docs/handover/操作與維護.txt`](docs/handover/操作與維護.txt)。

## 離線測試（不連設備）

```powershell
cd observer
python -B -m unittest -v test_protocol.py test_probe.py test_set_station.py test_relay.py
node test-detail-ui.cjs
```

現場工具（用法見各檔案開頭說明；都不要和 `server.py` 同時執行）：

- `probe.py`：唯讀診斷，只送 Modbus 讀取指令與唯讀 DCON 查詢。
- `set_station.py`：改 M-7065D 的站號，**會寫入設備**。不加 `--yes` 只做檢查；寫入前會確認對象是 M-7065D，避免誤寫電表。
- `relay.py`：讀 M-7065D 繼電器狀態；加 `--relay N --on/--off --yes` 開關繼電器，**會寫入設備**，寫完讀回確認並記錄到 `relay-log.csv`。

`audit_data.py` 會讀取 `observer/observations.csv` 並重新產生 `data-audit.json`。執行前，先把 `data/observations.csv` 複製到 `observer/`。

## 網路與擴充

```
後端伺服器／開發電腦 ──Ethernet──▶ Switch ──Ethernet──▶ SOYAL AR-727 ──RS-485──┬──▶ ACS-13M
                                                                                 └──▶ M-7065D-G
```

**Switch 的用途**：讓後端和 AR-727 在同一個區域網路、讓多台開發電腦都能連線，以及正式部署時串接多台 AR-727。

**單房 PoC 不一定要買**：

| 測試情境 | 需要 Switch 嗎 |
|---|---|
| 電腦直接接 AR-727，設定相同網段 | 不需要 |
| 電腦和 AR-727 都接進既有的區域網路 | 不需另外購買 |
| 想要和公司或宿舍網路隔開的獨立測試網路 | 建議用一台小型非網管 Switch |
| 多台 AR-727 集中管理（正式部署） | 通常需要 |

**同一台 AR-727 只能讓一個後端程式存取**：RS-485 是半雙工，同一時間只能有一個請求在線上。Switch 讓多台電腦都連得到 AR-727，但如果兩個人各自跑一份 `server.py` 同時去讀，請求會互相撞到而讀取失敗；加入控電之後，還可能在讀電表時插進一筆斷電指令。`server.py` 的排隊鎖只在單一程式裡有效，管不到別台電腦。所以要指定一個後端負責存取匯流排，其他人透過這個後端操作。AR-727 能不能同時接受多個 TCP 連線，也還需要查規格書或實測。

**擴充到 66 間房要重新設計後端**：一條 RS-485 可以掛多台設備（站號 1–247），一台 AR-727 不一定只管一間房；要掛幾間，取決於佈線距離、每條匯流排的設備數量和輪詢速度（設備越多，每台輪到的間隔越長）。目前 `server.py` 每次讀取都重新建立 TCP 連線、間隔 2 秒，而且只認站號 1，只適合單房 PoC。

## 關於 PLC

原始架構**沒有 PLC**，遠端控電由 M-7065D-G 負責。`plc/PLC_test.pdw` 是永宏 FBs-20MC 的工程檔，檔案日期 2026-09-09，比觀察工具（2026-11）早。現有程式和文件都沒有引用它，也沒有說明為什麼做；檔案內容是壓縮格式，看不到邏輯。交接報告裡提到的「PLC 控制整合」「比對現場 PLC」都是沿用這個檔名，不代表架構需要 PLC。單房 PoC 不需要 PLC；這個檔案保留作為歷程紀錄，用途請向前任確認。

## 接手待辦（單房 PoC，依建議順序）

量測端：
1. 確認 CT 方向：總功率原始值出現負值，暫存器 8–9 長期為負，疑似有一顆 CT 裝反。
2. 決定是否保留三次穿線；保留的話，程式要除以 3，或改電表的 CT 一次側設定。
3. 用鉤錶比對讀數，確認倍率與誤差。
4. 擴充讀取範圍：電能、功率因數、頻率位於暫存器 18–51，目前程式只讀 0–15。

控電端（目前完全沒有開始）：
5. 取得 M-7065D-G 手冊，確認 Modbus 線圈／暫存器位址、站號與通訊參數的設定方式。
6. HDR-30-24 供電給 M-7065D-G；把 M-7065D-G 接上和 ACS-13M 同一條 RS-485，設定**不同的站號**、相同的鮑率與格式。
7. 確認 M-7065D-G 繼電器接點的額定，能否直接驅動 S-P30T 的 220VAC 線圈；電表量到約 119 V，要確認線圈的 220 V 電源從哪裡來；決定通訊中斷、斷電重啟時房間要「有電」還是「沒電」。
8. 後端加入控制功能：對 M-7065D-G 下指令、讀回繼電器狀態；同一條 RS-485 一次只能有一個請求，要把兩台設備的查詢排隊，並且只讓一個後端程式存取 AR-727。
9. 驗收：下指令斷電後，ACS-13M 讀到的電流歸零；送電後恢復。每次控制都要留紀錄。
