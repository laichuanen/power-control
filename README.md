# power-control 智慧電控

透過 Modbus 讀取電表資料，作為後續用電監控與電力控制的基礎。
第一個場域是宿舍電表（ADTEK ACS-13，經 SOYAL 閘道器以 RTU over TCP 連線）。

## 目前進度（2026-12-02 交接時點）

- **已完成**：本機「唯讀」觀察工具。可讀取電壓、I1、I2、平均電流、總有效功率，畫成曲線並存成 CSV，也能人工標記燈亮／燈滅。
- **未完成**：PLC 控制、自動斷電、告警、電能（kWh）讀取、CT 倍率與量測精度校驗、現場資訊（位置、配線、I1／I2 對應的負載）。
- 程式**沒有任何寫入電表或 PLC 的功能**。
- 實機量測資料只有 2026-11-04 與 2026-11-11 兩天，共 2743 筆。

完整說明請看 [`docs/handover/宿舍電表專案交接報告.txt`](docs/handover/宿舍電表專案交接報告.txt)。

## 架構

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
各設備之間的串接參數（TCP、RS-485、CT、PLC）與可信度，見 [`docs/interfaces.md`](docs/interfaces.md)。

## 資料夾結構

| 資料夾 | 內容 | 原交接包位置 |
|---|---|---|
| `observer/` | 現行程式：`server.py`（後端）、`index.html`（前端，JS 寫在檔案內）、測試、`start.ps1` | `02_程式與操作/current-observer` |
| `reference/` | ACS-13 原廠定義、電表與 CT 規格書 | `02_程式與操作/reference` |
| `data/` | 交接時點的量測快照 `observations.csv`，以及驗證結果 | `04_量測紀錄與驗證` |
| `plc/` | `PLC_test.pdw` 原始工程檔（尚未與現場比對） | `03_PLC原始工程` |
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
python -B -m unittest -v test_protocol.py
node test-detail-ui.cjs
```

`audit_data.py` 會讀取 `observer/observations.csv` 並重新產生 `data-audit.json`。執行前，先把 `data/observations.csv` 複製到 `observer/`。

## 接手待辦（依建議順序）

1. 補齊現場資訊：宿舍位置、電表型號與韌體、SOYAL 型號、PLC 型號與工程軟體版本、負責窗口。
2. 核對現場網路、站號、配線圖、CT 方向，以及 I1／I2 各接哪個負載。
3. 用原廠工具核對 CT 設定（CT 為 US-CTV-16-100-2，100A／333mV），再用參考儀器比對讀數。
4. 先備份現場 PLC 程式，再和 `plc/PLC_test.pdw` 比對。
5. 擴充讀取範圍：電能、功率因數、頻率位於暫存器 18–51，目前程式只讀 0–15。
6. 量測校驗完成後，才設計告警與控制（斷電）邏輯。
