"""Read Windows Installer database without running installation actions."""
import ctypes as c
import json
from pathlib import Path

msi=c.WinDLL('msi')
u=c.c_uint
msi.MsiOpenDatabaseW.argtypes=[c.c_wchar_p,c.c_wchar_p,c.POINTER(u)]
msi.MsiDatabaseOpenViewW.argtypes=[u,c.c_wchar_p,c.POINTER(u)]
msi.MsiViewExecute.argtypes=[u,u]
msi.MsiViewFetch.argtypes=[u,c.POINTER(u)]
msi.MsiRecordGetStringW.argtypes=[u,u,c.c_wchar_p,c.POINTER(u)]
msi.MsiRecordReadStream.argtypes=[u,u,c.c_void_p,c.POINTER(u)]
msi.MsiCloseHandle.argtypes=[u]

def check(code):
    if code: raise OSError(code)

db=u()
check(msi.MsiOpenDatabaseW(str(Path(__file__).parents[1]/'installers/AD-SeeS-Mate_Ver_2_18_0.msi'),None,c.byref(db)))

def query(sql,fields):
    view=u()
    check(msi.MsiDatabaseOpenViewW(db,sql,c.byref(view)))
    check(msi.MsiViewExecute(view,0))
    rows=[]
    while True:
        rec=u(); code=msi.MsiViewFetch(view,c.byref(rec))
        if code==259: break
        check(code)
        row=[]
        for i in range(1,fields+1):
            buf=c.create_unicode_buffer(4096); size=u(4096)
            check(msi.MsiRecordGetStringW(rec,i,buf,c.byref(size)))
            row.append(buf.value)
        rows.append(row)
        msi.MsiCloseHandle(rec)
    msi.MsiCloseHandle(view)
    return rows

files=query('SELECT `File`, `FileName`, `FileSize`, `Sequence` FROM `File`',4)
streams=query('SELECT `Name` FROM `_Streams`',1)
media=query('SELECT `Cabinet` FROM `Media`',1)
out=Path(__file__).parent/'adtek-package'
out.mkdir(exist_ok=True)
(out/'file-table.json').write_text(json.dumps(files,indent=2),encoding='utf-8')
print('Files:',len(files),'Media:',media,'Streams:',streams)
print('Potential definitions:',[f for f in files if any(x in f[1].lower() for x in ['acs','modbus','json','model','device','sqlite','config'])][:70])
for (cab,) in media:
    if not cab.startswith('#'): continue
    name=cab[1:]
    if Path(name).name != name: raise ValueError('Unsafe cabinet name')
    view=u(); check(msi.MsiDatabaseOpenViewW(db,'SELECT `Data` FROM `_Streams` WHERE `Name`=\''+name+'\'',c.byref(view)))
    check(msi.MsiViewExecute(view,0)); rec=u(); check(msi.MsiViewFetch(view,c.byref(rec)))
    with (out/name).open('wb') as f:
        while True:
            buf=c.create_string_buffer(1024*1024); size=u(len(buf))
            check(msi.MsiRecordReadStream(rec,1,buf,c.byref(size)))
            if not size.value: break
            f.write(buf.raw[:size.value])
    msi.MsiCloseHandle(rec);msi.MsiCloseHandle(view)
    print('Extracted cabinet:',name)
msi.MsiCloseHandle(db)
