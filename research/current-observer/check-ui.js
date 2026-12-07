
const $=id=>document.getElementById(id);let running=false,busy=false,timer=null,lastGood=0,total=0,failures=0,history=[];
const fmt=n=>n===null?'非有限值':Number(n).toLocaleString('en-US',{maximumSignificantDigits:8});
const meterMap={"0": {"name": "電壓", "unit": "V", "key": "uAvg"}, "2": {"name": "電流 I1", "unit": "A", "key": "i1"}, "4": {"name": "電流 I2", "unit": "A", "key": "i2"}, "6": {"name": "平均電流", "unit": "A", "key": "iAvg"}, "12": {"name": "總有效功率", "unit": "W", "key": "pSum"}};
function pairOptions(){let old=$('pair').value||'2';$('pair').innerHTML='';for(const [address,item] of Object.entries(meterMap)){if(Number(address)+1>=Number($('range').value))continue;let o=document.createElement('option');o.value=address;o.textContent=`${item.name}（${item.unit}）`;$('pair').append(o)}if([...$('pair').options].some(o=>o.value===old))$('pair').value=old;draw()}
function updateMeterCards(data){for(const [id,addr,unit] of [['meterI1',2,'A'],['meterI2',4,'A'],['meterV',0,'V']]){const value=data?.pairs.find(p=>p.address===addr)?.floats[0];$(id).textContent=Number.isFinite(value)?value.toFixed(3)+' '+unit:'—'}$('meterFreshness').textContent=data?'最近有效讀取':'無有效新資料';}

function setRunning(value){running=value;$('start').textContent=value?'暫停讀取':'開始讀取';$('range').disabled=value||busy;clearTimeout(timer);if(!value&&lastGood&&failures===0){$('status').textContent='已暫停';$('status').dataset.state=''}}
async function sample(){if(busy)return;busy=true;$('once').disabled=true;$('range').disabled=true;let ok=false;try{const res=await fetch('/api/sample',{method:'POST',headers:{'Content-Type':'application/json','X-Observer':'read-only'},body:JSON.stringify({count:Number($('range').value)})});const data=await res.json();if(!res.ok)throw Error(data.error);ok=true;lastGood=Date.parse(data.time);total++;failures=0;$('status').textContent=running?'已連線 · 讀取中':'已連線 · 單次完成';$('status').dataset.state='ok';$('last').textContent=new Date(lastGood).toLocaleTimeString('zh-TW');$('samples').textContent=total;$('logging').textContent=data.log_saved?'已自動儲存，可下載 CSV':'CSV 寫入失敗；此筆僅顯示在畫面';$('error').textContent='';updateMeterCards(data);$('packet').textContent=data.response_hex;$('regs').innerHTML=data.registers.map((v,i)=>`<tr><td>${i}</td><td>${v}</td><td>0x${v.toString(16).toUpperCase().padStart(4,'0')}</td></tr>`).join('');$('floats').innerHTML=data.pairs.map(p=>`<tr><td>${p.address}–${p.address+1}</td><td>${fmt(p.floats[0])}</td><td>${fmt(p.floats[1])}</td></tr>`).join('');history.push({time:lastGood,pairs:data.pairs});}catch(e){updateMeterCards(null);failures++;$('status').textContent='讀取失敗';$('status').dataset.state='bad';$('error').textContent=e.message+'。舊資料保留，並非即時數值。';history.push({time:Date.now(),pairs:[]});if(failures>=3){setRunning(false);$('error').textContent+=' 已連續失敗 3 次，自動暫停。'}}finally{history=history.slice(-600);draw();busy=false;$('range').disabled=running;setTimeout(()=>{$('once').disabled=running},2000);if(running)timer=setTimeout(sample,2000)}}
$('start').onclick=()=>{setRunning(!running);$('once').disabled=running;if(running)sample();updateMarkerState()};$('once').onclick=sample;$('range').onchange=()=>{history=[];updateMeterCards(null);pairOptions()};$('pair').onchange=draw;$('order').onchange=draw;
// Embedded in index.html. Local display and manual event records only.
const timeLabel=t=>new Date(t).toLocaleTimeString('zh-TW',{hour12:false,hour:'2-digit',minute:'2-digit',second:'2-digit'});
const detailNumber=v=>Number.isFinite(v)?v.toFixed(3):'—';
let eventMarks=[];
try{const saved=JSON.parse(localStorage.getItem('acs13-events-v1')||'[]');if(Array.isArray(saved))eventMarks=saved.filter(e=>Number.isFinite(e.time)&&['燈亮','燈滅'].includes(e.label)).slice(-200);}catch{}
let chartView=null;
function markerReadiness(){
 const age=lastGood?(Date.now()-lastGood)/1000:Infinity;
 const latest=history.at(-1),i1=latest?.pairs.find(p=>p.address===2)?.floats[0];
 if(!running)return '讀取已暫停，請先恢復讀取。';
 if(failures>0)return '最近一次讀取失敗，等待新資料後才能標記。';
 if(!lastGood||age<0||age>6)return '尚無即時資料，等待新資料後才能標記。';
 if(!latest||latest.time!==lastGood||!Number.isFinite(i1))return '目前沒有有效 I1，請使用位址 0–15 讀取範圍。';
 return '';
}
function updateMarkerState(){
 const reason=markerReadiness();
 $('markOn').disabled=!!reason;$('markOff').disabled=!!reason;
 $('resumeReading').hidden=running;
 $('markerReady').textContent=reason||`可標記 · 最近樣本 ${timeLabel(lastGood)} · ${Math.max(0,(Date.now()-lastGood)/1000).toFixed(1)} 秒前`;
 $('markerReady').style.color=reason?'#edc47c':'#7ce2c0';
}
function beginReading(){
 if(!running){setRunning(true);$('once').disabled=true;sample();}
 updateMarkerState();
}
$('resumeReading').onclick=beginReading;
function visibleReadings(){
 const end=history.at(-1)?.time||Date.now(),start=end-Number($('window').value)*1000,addr=Number($('pair').value);
 return {start,end,addr,points:history.filter(d=>d.time>=start&&d.time<=end).map(d=>({t:d.time,v:d.pairs.find(p=>p.address===addr)?.floats[0]}))};
}
function renderEvents(){
 $('events').replaceChildren();
 for(const e of eventMarks.slice(-10).reverse()){
  const tr=document.createElement('tr');
  for(const text of [new Date(e.time).toLocaleDateString('zh-TW')+' '+timeLabel(e.time),e.label,Number.isFinite(e.sampleTime)?timeLabel(e.sampleTime):'舊標記未保存',Number.isFinite(e.sampleAge)?e.sampleAge.toFixed(1)+' 秒前'+(e.sampleAge>6?'（過期）':''):'無樣本']){const td=document.createElement('td');td.textContent=text;tr.append(td);}
  $('events').append(tr);
 }
 if(!eventMarks.length)$('events').innerHTML='<tr><td colspan="4">尚無標記</td></tr>';
}
function markLamp(label){
 const reason=markerReadiness();
 if(reason){$('eventStatus').textContent='未新增標記：'+reason;updateMarkerState();return;}
 const time=Date.now(),latest=history.at(-1),value=addr=>latest.pairs.find(p=>p.address===addr)?.floats[0]??null;
 eventMarks.push({time,label,sampleAge:(time-lastGood)/1000,sampleTime:lastGood,i1:value(2),i2:value(4),power:value(12)});eventMarks=eventMarks.slice(-200);
 try{localStorage.setItem('acs13-events-v1',JSON.stringify(eventMarks));$('eventStatus').textContent=`已記錄 ${timeLabel(time)} ${label}；這是手動標記，沒有控制電源。`;}
 catch{$('eventStatus').textContent='已加入本頁，但瀏覽器儲存失敗；請下載標記 CSV 保存。';}
 renderEvents();draw();
}
$('markOn').onclick=()=>markLamp('燈亮');$('markOff').onclick=()=>markLamp('燈滅');
$('exportEvents').onclick=()=>{
 const rows=['time_utc,local_time,label,last_sample_time_utc,last_sample_age_seconds,i1_raw_A,i2_raw_A,total_power_raw_W',...eventMarks.map(e=>[new Date(e.time).toISOString(),timeLabel(e.time),e.label,Number.isFinite(e.sampleTime)?new Date(e.sampleTime).toISOString():'',e.sampleAge??'',e.i1??'',e.i2??'',e.power??''].join(','))];
 const url=URL.createObjectURL(new Blob(['\ufeff'+rows.join('\r\n')],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='lamp-events.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
$('window').onchange=()=>{$('hoverValue').textContent='移到曲線上或點選曲線，查看單筆時間與數值。';draw();};$('axis').onchange=draw;
function draw(){
 updateMarkerState();
 const c=$('chart'),r=c.getBoundingClientRect(),dpr=window.devicePixelRatio||1,w=Math.max(r.width,200),h=270,pad=65,right=15,top=30,bottom=32;
 c.width=w*dpr;c.height=h*dpr;const x=c.getContext('2d');x.scale(dpr,dpr);
 const {start,end,addr,points}=visibleReadings(),valid=points.filter(p=>Number.isFinite(p.v)),unit=meterMap[addr]?.unit||'';
 let min=valid.length?Math.min(...valid.map(p=>p.v)):0,max=valid.length?Math.max(...valid.map(p=>p.v)):1;
 if($('axis').value==='zero'){min=Math.min(0,min);max=Math.max(0,max);}
 if(max===min){const margin=Math.max(Math.abs(max)*.01,.001);min-=margin;max+=margin;}
 const span=Math.max(end-start,2000),px=t=>pad+(t-start)/span*(w-pad-right),py=v=>top+(max-v)/(max-min)*(h-top-bottom);
 chartView={start,end,points,pad,right,w,unit};x.font='11px system-ui';
 for(let i=0;i<5;i++){const y=top+i*(h-top-bottom)/4;x.strokeStyle='#314044';x.beginPath();x.moveTo(pad,y);x.lineTo(w-right,y);x.stroke();x.fillStyle='#a0b5b4';x.fillText((max-i*(max-min)/4).toPrecision(4),2,y+4);}
 x.strokeStyle='#7ce2c0';x.lineWidth=2;x.beginPath();let pen=false,previousTime=0;
 for(const p of points){if(!Number.isFinite(p.v)){pen=false;continue;}if(p.t-previousTime>6000)pen=false;if(pen)x.lineTo(px(p.t),py(p.v));else x.moveTo(px(p.t),py(p.v));pen=true;previousTime=p.t;}x.stroke();
 for(const p of valid){x.fillStyle='#7ce2c0';x.beginPath();x.arc(px(p.t),py(p.v),2.5,0,7);x.fill();}
 const marks=eventMarks.filter(e=>e.time>=start&&e.time<=end);
 marks.forEach((e,i)=>{const at=px(e.time);x.strokeStyle=e.label==='燈亮'?'#edc47c':'#b6baf8';x.fillStyle=x.strokeStyle;x.setLineDash([4,4]);x.beginPath();x.moveTo(at,top);x.lineTo(at,h-bottom);x.stroke();x.setLineDash([]);x.textAlign=at>w-90?'right':'left';x.fillText(e.label,at,12+(i%2)*12);});
 x.fillStyle='#a0b5b4';x.textAlign='left';x.fillText(timeLabel(start),pad,h-8);x.textAlign='center';x.fillText(timeLabel(start+span/2),(pad+w-right)/2,h-8);x.textAlign='right';x.fillText(timeLabel(end),w-right,h-8);
 const fresh=lastGood&&Date.now()-lastGood<=6000,latest=history.at(-1)?.pairs.find(p=>p.address===addr)?.floats[0];
 $('selectedValue').textContent=fresh&&Number.isFinite(latest)?detailNumber(latest):'—';$('selectedUnit').textContent=unit+' · 原始回報，未除以穿線次數';
 $('chartinfo').textContent=valid.length?`${meterMap[addr]?.name} · ${valid.length} 筆 · ${$('axis').value==='auto'?'縱軸自動放大':'縱軸包含零點'} · ${fresh?'最近有效資料':'歷史資料，非即時'}`:'按「開始讀取」顯示資料。';
 const values=valid.map(p=>p.v);
 for(const [id,value] of [['statMin',values.length?Math.min(...values):null],['statMean',values.length?values.reduce((a,b)=>a+b,0)/values.length:null],['statMax',values.length?Math.max(...values):null]])$(id).textContent=Number.isFinite(value)?detailNumber(value)+' '+unit:'—';
 $('statsNote').textContent=`${meterMap[addr]?.name} · 最近 ${$('window').value} 秒（截至最後讀取時間）· ${valid.length} 筆有效值。統計不代表校準結果；未除以穿線次數。`;
 $('recentRows').innerHTML=history.slice(-15).reverse().map(d=>{const value=addr=>detailNumber(d.pairs.find(p=>p.address===addr)?.floats[0]);return `<tr><td>${timeLabel(d.time)}</td><td>${value(2)}</td><td>${value(4)}</td><td>${value(12)}</td></tr>`;}).join('')||'<tr><td colspan="4">尚無資料</td></tr>';
}
$('chart').addEventListener('pointermove',e=>{
 if(!chartView)return;const r=$('chart').getBoundingClientRect(),{start,end,points,pad,right,w,unit}=chartView,at=e.clientX-r.left;
 if(at<pad||at>w-right)return;const time=start+(at-pad)/(w-pad-right)*(end-start);let nearest=null;
 for(const p of points)if(!nearest||Math.abs(p.t-time)<Math.abs(nearest.t-time))nearest=p;
 $('hoverValue').textContent=nearest&&Math.abs(nearest.t-time)<=4000?`${timeLabel(nearest.t)} · ${detailNumber(nearest.v)} ${unit}${Number.isFinite(nearest.v)?' · 原始回報值':' · 讀取失敗或此通道未讀取'}`:'這個時間附近沒有樣本。';
});
renderEvents();


setInterval(()=>{updateMarkerState();if(lastGood){const age=Math.floor((Date.now()-lastGood)/1000);$('age').textContent=`${age} 秒前 · ${age>6?'資料已過期':'最近有效樣本'}`;if(age>6){updateMeterCards(null);draw();}if(age>6&&$('status').dataset.state==='ok'){$('status').textContent=running?'等待新資料 · 已過期':'已暫停 · 資料已過期';$('status').dataset.state=''}}},1000);window.addEventListener('resize',draw);pairOptions();beginReading();
