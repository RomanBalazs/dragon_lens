"""Collect exact installed-version PyPI source artifacts without installing.

Downloads are explicit, sequential, anonymous and checked against PyPI SHA256.
Sources containing wheel-specific bundled codecs require separate review.
"""
from pathlib import Path,PurePosixPath
import argparse,hashlib,importlib.metadata as metadata,json,re,tarfile,time,zipfile
import requests
ROOT=Path(__file__).resolve().parent.parent
NAMES=('setuptools','pillow','numpy','opencv-python','windows-capture','dxcam','comtypes','winrt-runtime','PyYAML','brotli','charset-normalizer','psutil','pyinstaller','pytesseract','requests','urllib3','certifi','idna','websocket-client','packaging','typing_extensions','winrt-Windows.Foundation','winrt-Windows.Foundation.Collections','winrt-Windows.Media.Ocr','winrt-Windows.Graphics.Imaging','winrt-Windows.Globalization','winrt-Windows.Storage.Streams')

def collect(destination,only=None):
    destination=destination.resolve();destination.mkdir(parents=True,exist_ok=True)
    session=requests.Session();session.trust_env=False;session.headers.update({'User-Agent':'DragonLens-Compliance-Preparation','Accept-Encoding':'identity'})
    index=ROOT/'licenses/python-source-manifest.json';records=json.loads(index.read_text()) if index.exists() else []
    for name in NAMES:
        if only and name not in only.split(','):continue
        dist=metadata.distribution(name);record=dict(name=dist.metadata['Name'],version=dist.version,metadata_license=dist.metadata.get('License-Expression') or dist.metadata.get('License',''),project_urls=dist.metadata.get_all('Project-URL') or [],pypi_url=f'https://pypi.org/pypi/{name}/{dist.version}/json')
        try:
            response=session.get(record['pypi_url'],timeout=(5,20));response.raise_for_status();info=response.json()
            files=[f for f in info['urls'] if f['packagetype']=='sdist']
            if len(files)!=1:raise RuntimeError('No unique source artifact')
            artifact=files[0];path=destination/artifact['filename']
            if path.name!=artifact['filename'] or not artifact['url'].startswith('https://files.pythonhosted.org/'):raise RuntimeError('Unexpected artifact URL')
            expected=artifact['digests']['sha256'];record.update(source_url=artifact['url'],archive=path.name,sha256=expected,bytes=artifact['size'])
            if not path.exists():
                temporary=path.with_suffix(path.suffix+'.part');total=0
                with session.get(artifact['url'],stream=True,timeout=(5,25)) as response:
                    response.raise_for_status()
                    with temporary.open('xb') as out:
                        for block in response.iter_content(1024**2):
                            total+=len(block)
                            if total>256*1024**2:raise RuntimeError('Source artifact too large')
                            out.write(block)
                temporary.rename(path)
            with path.open('rb') as source:actual=hashlib.file_digest(source,'sha256').hexdigest()
            if actual!=expected:raise RuntimeError('Source artifact checksum mismatch')
            target=ROOT/'licenses/upstream'/('pypi-'+name.lower()+'-'+dist.version.replace('!','_'));target.mkdir(parents=True,exist_ok=True);count=0
            def notice(member,data):
                nonlocal count
                parts=PurePosixPath(member).parts
                if member.startswith('/') or '..' in parts or ':' in member or '\\' in member:raise RuntimeError('Unsafe source member')
                relative=PurePosixPath(*parts[1:]);base=relative.name.lower()
                if not (re.search(r'(?:^|[-_.])licen[sc]es?(?:[-_.]|$)',base) or base.startswith(('copying','notice','copyright','authors'))):return
                if len(data)>4*1024**2:raise RuntimeError('Notice too large')
                out=target/str(relative);out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data);count+=1
            if zipfile.is_zipfile(path):
                with zipfile.ZipFile(path) as archive:
                    for entry in archive.infolist():
                        if not entry.is_dir() and entry.file_size<=4*1024**2:notice(entry.filename,archive.read(entry))
            else:
                with tarfile.open(path,'r:*') as archive:
                    for entry in archive:
                        if entry.isfile() and entry.size<=4*1024**2 and PurePosixPath(entry.name).name.lower().startswith(('license','copying','notice','copyright','authors')):notice(entry.name,archive.extractfile(entry).read())
            record.update(status='Source archive verified against PyPI digest; installed-wheel correspondence requires RECORD proof',notice_files=count)
        except Exception as error:record.update(status='BLOCKED',error=type(error).__name__,http_status=getattr(getattr(error,'response',None),'status_code',None))
        records=[item for item in records if item['name'].lower()!=record['name'].lower()]+[record];index.write_text(json.dumps(records,indent=2),encoding='utf-8');print(json.dumps({key:value for key,value in record.items() if key!='metadata_license'}),flush=True);time.sleep(1)
    session.close()
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--destination',type=Path,required=True);parser.add_argument('--only');args=parser.parse_args();collect(args.destination,args.only)
