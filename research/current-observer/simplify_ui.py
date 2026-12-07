from pathlib import Path
p=Path(__file__).with_name('index.html')
s=p.read_text(encoding='utf-8')
s=s.replace('<title>電力觀察室 · ACS-13</title>', '<title>ACS-13 監控</title>')
start=s.index('<main>')
end=s.index('</main>',start)+len('</main>')
s=s[:start]+'''<main>
<header><h1>ACS-13 監控</h1><span class="badge">只讀取 · 斷電未啟用</span></header>
<div class="notice">尚未確認電流位址。下方數值供比對使用，不能視為安培數。</div>
<section class="cards">
<div class="card"><div class="muted">連線狀態</div><div id="status" class="value" role="status">尚未讀取</div><small>SOYAL · 192.168.1.127</small></div>
<div class="card"><div class="muted">最後更新</div><div class="value" id="last">—</div><small id="age">尚無資料</small></div>
<div class="card"><div class="muted">本次讀取</div><div class="value"><span id="samples">0</span> <small class="muted">筆</small></div><small id="logging">讀取成功後自動儲存</small></div>
</section>
<div class="controls"><button id="start" class="primary">開始讀取</button><button id="once">讀取一次</button><span class="hint">每 2 秒更新</span><a class="download" href="/export.csv" download="observations.csv">下載紀錄 CSV</a></div>
<div id="error" class="error" role="alert"></div>
<section class="panel">
<div class="charthead"><h2>數值變化</h2><label>查看資料 <select id="pair" aria-label="選擇資料位址"></select></label></div>
<div class="reading"><span id="selectedValue">—</span><span class="hint">待確認 · 非電流值</span></div>
<canvas id="chart" aria-label="所選資料的變化曲線"></canvas>
<div id="chartinfo" class="hint">按「開始讀取」顯示資料。</div>
</section>
<details class="panel lower"><summary>進階：讀取設定與原始資料</summary>
<div class="controls"><label>讀取範圍 <select id="range"><option value="16">位址 0–15</option><option value="2">位址 0–1</option></select></label><label>數值格式 <select id="order"><option value="0">Float32 · ABCD</option><option value="1">Float32 · CDAB（交換字組）</option></select></label></div>
<div class="grid"><div><h2>原始資料</h2><div class="tablewrap"><table><thead><tr><th>位址（0 起算）</th><th>整數 UInt16</th><th>十六進位</th></tr></thead><tbody id="regs"><tr><td colspan="3">尚無資料</td></tr></tbody></table></div></div>
<div><h2>格式比對</h2><div class="hint">每兩個暫存器合成一個浮點數，單位與用途尚未確認。</div><div class="tablewrap"><table><thead><tr><th>位址組</th><th>ABCD</th><th>CDAB</th></tr></thead><tbody id="floats"><tr><td colspan="3">尚無資料</td></tr></tbody></table></div></div></div>
<h2 class="lower">最近成功回應（CRC 正確）</h2><code id="packet">—</code>
<div class="hint lower">RTU over TCP · 1621 · 站號 1 · 功能碼 03 · 9600 / 8N1</div>
</details>
<details class="panel lower"><summary>如何確認哪個數值是電流？</summary><ol class="steps"><li>請熟悉電氣操作的人用鉤錶量測，記下時間與安培數。</li><li>正常開關已知負載，觀察哪組數值跟著變化。</li><li>使用多個量測點確認位址、單位與 CT 比例。</li></ol></details>
<footer>連續 3 次讀取失敗會自動暫停。暫停後，進行中的查詢仍會完成。</footer>
</main>'''+s[end:]
s=s.replace("'暫停觀察':'開始觀察'", "'暫停讀取':'開始讀取'")
s=s.replace("'通訊正常 · 觀察中':'通訊正常 · 單次'", "'已連線 · 讀取中':'已連線 · 單次完成'")
s=s.replace("'已記錄至 observations.csv'", "'已自動儲存，可下載 CSV'")
s=s.replace("$('chartinfo').textContent=valid.length?`待辨識 · 無單位 ｜ 最近候選值 ${fmt(valid.at(-1).v)} ｜ 本曲線 ${valid.length} 筆有效資料`:'尚無可繪製的候選值。';", "const latest=points.at(-1);$('selectedValue').textContent=latest&&Number.isFinite(latest.v)?fmt(latest.v):'—';$('chartinfo').textContent=valid.length?`位址 ${addr}–${addr+1} · ${valid.length} 筆資料 · 未確認單位`:'按「開始讀取」顯示資料。';")
assert 'LAB / POWER OBSERVER' not in s
assert "$('selectedValue').textContent" in s
p.write_text(s,encoding='utf-8')
p.with_name('check-ui.js').write_text(s.split('<script>')[1].split('</script>')[0],encoding='utf-8')
