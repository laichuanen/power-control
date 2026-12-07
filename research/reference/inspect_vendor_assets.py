from pathlib import Path
import json,re
root=Path(__file__).parent
b=(root/'adtek-package/_6A79F55C635FD427B5781148CBDEC9B1').read_bytes()
needle=b'{"C:\\\\snapshot\\\\'
pos=b.find(needle,420000000)
if pos < 0: raise ValueError('No package index')
index,end=json.JSONDecoder().raw_decode(b[pos:].decode('utf-8','replace'))
acs_key=next(k for k in index if k.endswith('products\\ACS-13.json'))
hit=b.index(b'"name": "ACS-13"'); start=b.rfind(b'{',0,hit)
base=start-index[acs_key]['1'][0]
print('Index entries',len(index),'Base',base)
for key,entry in index.items():
    if 'node_modules' not in key and any(x in key.lower() for x in ['.js','.html','.json']):
        print(key,str(entry)[:160])
out=root/'vendor-assets';out.mkdir(exist_ok=True)
matches=[]
for key,entry in index.items():
    if '1' not in entry or 'node_modules' in key: continue
    offset,size=entry['1']
    if size>30000000: continue
    data=b[base+offset:base+offset+size]
    if any(x in data for x in [b'dataSize',b'FLOAT32',b'Float32']):
        name=key.split('\\')[-1]
        if not name.endswith(('.js','.json','.html')): continue
        (out/name).write_bytes(data)
        matches.append((key,size))
print('Extracted relevant assets:',matches)
