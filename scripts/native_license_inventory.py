"""Inventory every native payload without importing or executing it.

Exact hashes, PE imports/version resources and wheel RECORD owners are evidence;
an ABI filename or a packaging-recipe date alone is not an exact version proof.
"""
from pathlib import Path
import argparse,base64,hashlib,importlib.metadata as metadata,io,json,re,zipfile
import pefile
ROOT=Path(__file__).resolve().parent.parent

def owners():
    index={};packages=[]
    for dist in metadata.distributions():
        name=dist.metadata['Name'];record=dict(name=name,version=dist.version,license_expression=dist.metadata.get('License-Expression'),declared_license=dist.metadata.get('License',''),origin=dist.metadata.get_all('Project-URL') or [dist.metadata.get('Home-page','')],notice_directory='licenses/python-packages/'+name,scope='Installed build environment; actual payload membership listed separately')
        packages.append(record)
        for file in dist.files or []:
            if file.hash and file.hash.mode=='sha256':
                raw=base64.urlsafe_b64decode(file.hash.value+'='*((-len(file.hash.value))%4)).hex()
                index.setdefault(raw,[]).append(dict(package=name,version=dist.version,record_file=str(file).replace('\\','/'),license_expression=record['license_expression'],declared_license=record['declared_license'][:2000]))
    return index,packages

def inspect(data,name,index):
    sha=hashlib.sha256(data).hexdigest();p=pefile.PE(data=data,fast_load=True)
    p.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']]);info={}
    for group in getattr(p,'FileInfo',[]):
        for entry in group:
            if getattr(entry,'Key',b'')==b'StringFileInfo':
                for table in entry.StringTable:
                    for key,value in table.entries.items():
                        key=key.decode('utf-8','replace')
                        if key in ('FileVersion','ProductVersion','ProductName','CompanyName','LegalCopyright'):info[key]=value.decode('utf-8','replace')
    imports=sorted({entry.dll.decode('ascii','replace') for entry in getattr(p,'DIRECTORY_ENTRY_IMPORT',[])})
    row=dict(binary=name,sha256=sha,bytes=len(data),machine=hex(p.FILE_HEADER.Machine),version_resource=info,imports=imports,wheel_RECORD_matches=index.get(sha,[]),version_status='UNRESOLVED unless exact version evidence listed',distribution_status='BLOCKED pending component review')
    p.close();return row

def inventory(package,output):
    index,packages=owners();rows=[]
    for file in sorted(package.rglob('*')):
        if file.is_file() and file.suffix.lower() in ('.dll','.pyd','.exe'):rows.append(inspect(file.read_bytes(),file.relative_to(package).as_posix(),index))
    ocr=package/'_internal/ocr-runtime.zip'
    if ocr.exists():
        with zipfile.ZipFile(ocr) as archive:
            for name in sorted(archive.namelist()):
                if Path(name).suffix.lower() in ('.dll','.pyd','.exe'):rows.append(inspect(archive.read(name),'_internal/ocr-runtime.zip!/'+name,index))
    # One-file installer has a separate CPython/native payload in its CArchive.
    helper=package/'_internal/DragonLensUpdater.exe'
    if helper.exists():
        from PyInstaller.archive.readers import CArchiveReader
        archive=CArchiveReader(str(helper))
        for name,entry in sorted(archive.toc.items()):
            if Path(name).suffix.lower() in ('.dll','.pyd','.exe'):
                rows.append(inspect(archive.extract(name),'_internal/DragonLensUpdater.exe!/'+name,index))
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(dict(schema=1,scope='Every DLL/PYD/EXE in the inspected portable tree, nested OCR ZIP and installer CArchive. Static libraries require separate component inventory.',binaries=rows,installed_python_environment=packages),indent=2),encoding='utf-8')
    print(json.dumps(dict(native_payloads=len(rows),wheel_matched=sum(bool(r['wheel_RECORD_matches']) for r in rows))))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--package',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();inventory(args.package,args.output)
