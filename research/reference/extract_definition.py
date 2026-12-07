from pathlib import Path
import json
import re
import hashlib

root=Path(__file__).parent
data=(root/'adtek-package/_6A79F55C635FD427B5781148CBDEC9B1').read_bytes()
hit=data.index(b'"name": "ACS-13"')
start=data.rfind(b'{',0,hit)
definition,end=json.JSONDecoder().raw_decode(data[start:start+12000].decode('utf-8','replace'))
(root/'ACS-13-vendor-definition.json').write_text(json.dumps(definition,indent=2),encoding='utf-8')
source={
    'vendor_page':'https://www.adtek.com.tw/web/product/product_in.jsp?lang=en&pdid=PD1569493040161',
    'download':'https://www.adtek.com.tw/uploads/product_tab/en/AD-SeeS-Mate_Ver_2_18_0.msi',
    'package_version':'2.18.0',
    'package_sha256':hashlib.file_digest((root.parent/'installers/AD-SeeS-Mate_Ver_2_18_0.msi').open('rb'),'sha256').hexdigest(),
    'embedded_file':r'C:\snapshot\service\products\ACS-13.json',
    'service_byte_offset':start,
    'method':'MSI database and cabinet read-only extraction; no installer or vendor executable executed',
}
(root/'ACS-13-definition-source.json').write_text(json.dumps(source,indent=2),encoding='utf-8')
print(json.dumps(definition,indent=2))
print('readFloatBE locations:',[m.start() for m in list(re.finditer(b'readFloatBE',data))[:20]])
print('Nearby readFloatBE:',[data[max(0,m.start()-180):m.start()+220].decode('utf-8','replace') for m in list(re.finditer(b'readFloatBE',data))[:4]])
