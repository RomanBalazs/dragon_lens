"""Collect exact official Qt source archives and original notices for review.

Only explicitly invoked HTTPS downloads, sequential and SHA256 checked. No code
from downloaded archives is executed; no symlink/archive extraction is used.
"""
from pathlib import Path,PurePosixPath
import argparse,hashlib,json,os,re,tarfile,time,posixpath
import requests
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent.parent
BASE='https://download.qt.io/official_releases/qt/6.12/6.12.0/submodules/'
SOURCES={
 'qtbase-6.12.0':BASE+'qtbase-everywhere-src-6.12.0.tar.xz',
 'qtsvg-6.12.0':BASE+'qtsvg-everywhere-src-6.12.0.tar.xz',
 'qtimageformats-6.12.0':BASE+'qtimageformats-everywhere-src-6.12.0.tar.xz',
 'pyside-shiboken-6.12.0':'https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/pyside-setup-everywhere-src-6.12.0.tar.xz'}

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def collect(destination):
    destination=destination.resolve();destination.mkdir(parents=True,exist_ok=True)
    session=requests.Session();session.trust_env=False;session.headers.update({'User-Agent':'DragonLens-Compliance-Preparation','Accept-Encoding':'identity'})
    records=[]
    for component,url in SOURCES.items():
        name=url.rsplit('/',1)[1];path=destination/name
        checksum=session.get(url+'.sha256',timeout=(3,20),allow_redirects=False)
        if checksum.status_code!=200:raise RuntimeError('Official checksum unavailable: '+component)
        match=re.fullmatch(r'([a-fA-F0-9]{64})\s+\*?'+re.escape(name)+r'\s*',checksum.text)
        if not match:raise RuntimeError('Unexpected official checksum format: '+component)
        expected=match[1].lower()
        if not path.exists():
            temporary=path.with_suffix(path.suffix+'.part');total=0;began=time.monotonic()
            requested=url+'?direct=1'
            response=None
            mirrors={'download.qt.io','master.qt.io','ftp.fau.de','qt.mirror.constant.com','mirrors.20i.com','mirror.accum.se','www.mirrorservice.org'}
            for hop in range(4):
                address=urlsplit(requested)
                if address.scheme!='https' or address.hostname not in mirrors or address.username or address.password or address.port not in (None,443) or address.path.rsplit('/',1)[-1]!=name:raise RuntimeError('Unexpected Qt source mirror')
                response=session.get(requested,stream=True,timeout=(3,20),allow_redirects=False)
                if response.status_code not in (301,302,303,307,308):break
                requested=response.headers.get('Location','');response.close()
            with response:
                if response.status_code!=200:raise RuntimeError('Direct official source unavailable: '+component)
                with temporary.open('xb') as out:
                    for data in response.iter_content(1024**2):
                        total+=len(data)
                        if total>256*1024**2 or time.monotonic()-began>600:raise RuntimeError('Source download bound exceeded')
                        out.write(data)
            temporary.rename(path)
        if digest(path)!=expected:raise RuntimeError('Official source checksum mismatch: '+component)
        notices=ROOT/'licenses/upstream'/component;notices.mkdir(parents=True,exist_ok=True);count=0;bytes_written=0
        attributions=[]
        with tarfile.open(path,'r:xz') as archive:
            for item in archive:
                if not item.isfile():continue
                parts=PurePosixPath(item.name).parts
                if not parts or item.name.startswith('/') or '..' in parts or ':' in item.name or '\\' in item.name:raise RuntimeError('Unsafe upstream member')
                relative=PurePosixPath(*parts[1:]);lower=relative.name.lower()
                selected=('LICENSES' in relative.parts or re.search(r'(?:^|[-_.])licen[sc]es?(?:[-_.]|$)',lower) or lower.startswith(('copying','copyright','notice','authors')) or lower=='qt_attribution.json')
                if not selected:continue
                if item.size>2*1024**2 or bytes_written+item.size>32*1024**2:raise RuntimeError('License-material bound exceeded')
                content=archive.extractfile(item).read();target=notices/str(relative);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(content)
                count+=1;bytes_written+=len(content)
                if lower=='qt_attribution.json':
                    # Qt's source metadata includes literal newlines inside
                    # copyright strings. Retain originals and parse those
                    # strings without executing code or rewriting the notice.
                    try:attributions.append(dict(path=str(relative),data=json.loads(content,strict=False)))
                    except (ValueError,UnicodeError):attributions.append(dict(path=str(relative),parsed=False,reason='Raw upstream attribution retained; manual review required'))
        # LicenseFile can name README.ijg or a source header rather than a file
        # beginning with LICENSE. Include those original referenced notices too.
        referenced=set()
        for record in attributions:
            data=record.get('data',[]);data=data if isinstance(data,list) else [data]
            for entry in data:
                if not isinstance(entry,dict):continue
                for field in ('LicenseFile','LicenseFiles','CopyrightFile'):
                    values=entry.get(field,[]);values=values if isinstance(values,list) else [values]
                    for value in values:
                        if not isinstance(value,str) or not value:continue
                        name=posixpath.normpath(str(PurePosixPath(record['path']).parent/value))
                        if name.startswith('../') or name.startswith('/') or ':' in name:raise RuntimeError('Unsafe attribution reference')
                        referenced.add(name)
        missing=[]
        with tarfile.open(path,'r:xz') as archive:
            top=archive.getmembers()[0].name.split('/')[0]
            for name in sorted(referenced):
                try:item=archive.getmember(top+'/'+name)
                except KeyError:missing.append(name);continue
                if not item.isfile() or item.size>2*1024**2:raise RuntimeError('Unsafe referenced notice')
                target=notices/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(archive.extractfile(item).read())
        (notices/'notice-reference-review.json').write_text(json.dumps(dict(references=len(referenced),missing=missing),indent=2),encoding='utf-8')
        records.append(dict(component=component,version='6.12.0',source_url=url,upstream_checksum_url=url+'.sha256',archive=path.name,bytes=path.stat().st_size,sha256=expected,notices=count,attribution_files=len(attributions),missing_notice_references=missing))
        (notices/'attribution-index.json').write_text(json.dumps(attributions,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(records[-1]),flush=True);time.sleep(1)
    session.close()
    (ROOT/'licenses/qt-source-manifest.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    (destination/'qt-source-manifest.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    return records
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--destination',type=Path,default=ROOT/'.tools/corresponding-sources')
    collect(parser.parse_args().destination)
