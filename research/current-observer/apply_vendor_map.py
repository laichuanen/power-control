"""Apply the verified manufacturer profile to the local read-only display."""
import json
from pathlib import Path

root=Path(__file__).parent
vendor=json.loads((root.parent/'reference/ACS-13-vendor-definition.json').read_text())
names={'uAvg':'電壓','i1':'電流 I1','i2':'電流 I2','iAvg':'平均電流','pSum':'總有效功率'}
mapping={}
for a in vendor['channels'][0]['attributes']:
    if a['name'] not in names: continue
    assert (a['dataSize'],a['byteOrder'],a['wordOrder'],a['ratio']) == (8,0,0,1)
    addr=int(a['registers'][0],16)
    assert int(a['registers'][1],16)==addr+1
    mapping[addr]={'name':names[a['name']], 'unit':a['unit'], 'key':a['name']}
assert mapping[2]['key']=='i1' and mapping[4]['key']=='i2'
p=root/'index.html';s=p.read_text(encoding='utf-8')
s=s.replace('尚未確認電流位址。下方數值供比對使用，不能視為安培數。','已採用 ACS-13 原廠資料定義。顯示電表回報值；電表內的 CT 比例尚未核對，斷電功能未啟用。')
s=s.replace('<div id="error" class="error" role="alert"></div>', '''<div id="error" class="error" role="alert"></div>
<section class="cards lower" style="margin-bottom:16px">
<div class="card"><div class="muted">電流 I1 · 電表回報</div><div class="value" id="meterI1">—</div><small>位址 2–3</small></div>
<div class="card"><div class="muted">電流 I2 · 電表回報</div><div class="value" id="meterI2">—</div><small>位址 4–5</small></div>
<div class="card"><div class="muted">電壓 · 電表回報</div><div class="value" id="meterV">—</div><small id="meterFreshness">等待資料</small></div>
</section>''')
s=s.replace('<span class="hint">待確認 · 非電流值</span>','<span class="hint" id="selectedUnit">A · 電表回報，CT 比例待核對</span>')
s=s.replace('<option value="0">Float32 · ABCD</option><option value="1">Float32 · CDAB（交換字組）</option>','<option value="0">Float32 · ABCD（原廠定義）</option>')
s=s.replace('每兩個暫存器合成一個浮點數，單位與用途尚未確認。','主畫面依原廠定義使用 ABCD；CDAB 僅供原始資料比對。未命名的位址用途尚未核對。')
start=s.index('<details class="panel lower"><summary>如何確認哪個數值是電流？')
end=s.index('</details>',start)+len('</details>')
s=s[:start]+'''<details class="panel lower"><summary>資料來源與尚待確認事項</summary>
<p>資料定義：ADTEK AD-SeeS-Mate 2.18.0 套件內的 ACS-13.json。電壓、I1、I2、平均電流與總有效功率皆為 Float32，高位元組／高字組在前，軟體比例為 1。</p>
<p>CT：US-CTV-16-100-2，依官方規格為 100 A／333 mV。這是感測器額定值，不是畫面數字的乘數。</p>
<p>尚待核對電表完整型號、電表內設定的 CT 一次側數值，以及 I1／I2 對應的現場迴路。目前沒有執行校準或啟用斷電。</p>
</details>'''+s[end:]
start=s.index('function pairOptions()')
end=s.index('\nfunction setRunning',start)
s=s[:start]+ 'const meterMap='+json.dumps(mapping,ensure_ascii=False)+';\n'+'''function pairOptions(){let old=$('pair').value||'2';$('pair').innerHTML='';for(const [address,item] of Object.entries(meterMap)){if(Number(address)+1>=Number($('range').value))continue;let o=document.createElement('option');o.value=address;o.textContent=`${item.name}（${item.unit}）`;$('pair').append(o)}if([...$('pair').options].some(o=>o.value===old))$('pair').value=old;draw()}
function updateMeterCards(data){for(const [id,addr,unit] of [['meterI1',2,'A'],['meterI2',4,'A'],['meterV',0,'V']]){const value=data?.pairs.find(p=>p.address===addr)?.floats[0];$(id).textContent=Number.isFinite(value)?value.toFixed(2)+' '+unit:'—'}$('meterFreshness').textContent=data?'最近有效讀取':'無有效新資料';}
'''+s[end:]
s=s.replace("$('error').textContent='';$('packet')", "$('error').textContent='';updateMeterCards(data);$('packet')")
s=s.replace("}catch(e){failures++;", "}catch(e){updateMeterCards(null);failures++;")
s=s.replace("$('range').onchange=()=>{history=[];pairOptions()}","$('range').onchange=()=>{history=[];updateMeterCards(null);pairOptions()}")
s=s.replace("order=Number($('order').value)","order=0")
s=s.replace("$('chartinfo').textContent=valid.length?`位址 ${addr}–${addr+1} · ${valid.length} 筆資料 · 未確認單位`:'按「開始讀取」顯示資料。';", "$('selectedUnit').textContent=(meterMap[addr]?.unit||'')+' · 電表回報，CT 比例待核對';$('chartinfo').textContent=valid.length?`${meterMap[addr]?.name||''} · 位址 ${addr}–${addr+1} · ${valid.length} 筆資料`:'按「開始讀取」顯示資料。';")
s=s.replace("if(age>6&&$('status').dataset.state==='ok')", "if(age>6){updateMeterCards(null);$('selectedValue').textContent='—'}if(age>6&&$('status').dataset.state==='ok')")
assert 'const meterMap=' in s and 'updateMeterCards(data)' in s
p.write_text(s,encoding='utf-8')
(root/'check-ui.js').write_text(s.split('<script>')[1].split('</script>')[0],encoding='utf-8')
(root/'meter-map.json').write_text(json.dumps(mapping,ensure_ascii=False,indent=2),encoding='utf-8')
