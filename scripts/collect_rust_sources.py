"""Collect Cargo.lock source/notice superset for the Windows capture wheel.

No cargo/build command is executed. Exact registry crate bytes are checked
against the lockfile; dev and non-Windows entries are explicitly a superset.
"""
from pathlib import Path,PurePosixPath
import argparse,hashlib,json,tarfile,tomllib,time
import requests
ROOT=Path(__file__).resolve().parent.parent
def collect(destination):
    destination=destination.resolve();destination.mkdir(parents=True,exist_ok=True)
    source=next(destination.glob('windows_capture-2.0.1.tar.gz'))
    with tarfile.open(source) as archive:
        entry=next(member for member in archive if member.name.endswith('/Cargo.lock'));raw=archive.extractfile(entry).read();lock=tomllib.loads(raw.decode())
    target=ROOT/'licenses/upstream/windows-capture-cargo';target.mkdir(parents=True,exist_ok=True);(target/'Cargo.lock').write_bytes(raw)
    records=[];session=requests.Session();session.trust_env=False
    for package in lock['package']:
        if not package.get('source','').startswith('registry+'):continue
        name=package['name'];version=package['version'];filename=name+'-'+version+'.crate';path=destination/filename;url=f'https://static.crates.io/crates/{name}/{filename}'
        if not path.exists():
            response=session.get(url,timeout=(5,25));response.raise_for_status()
            if len(response.content)>32*1024**2:raise RuntimeError('Crate size bound exceeded')
            path.write_bytes(response.content)
        with path.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
        if sha!=package['checksum']:raise RuntimeError('Cargo checksum mismatch: '+name)
        folder=target/(name+'-'+version);folder.mkdir(exist_ok=True);manifest={};count=0
        with tarfile.open(path,'r:gz') as archive:
            for member in archive:
                if not member.isfile():continue
                parts=PurePosixPath(member.name).parts
                if member.name.startswith('/') or '..' in parts or ':' in member.name or '\\' in member.name:raise RuntimeError('Unsafe crate member')
                relative=PurePosixPath(*parts[1:]);base=relative.name.lower()
                if relative.as_posix()=='Cargo.toml':manifest=tomllib.loads(archive.extractfile(member).read().decode())['package']
                if 'license' in base or base.startswith(('copying','copyright','notice','authors')) or relative.as_posix()=='Cargo.toml':
                    if member.size>4*1024**2:raise RuntimeError('Crate notice too large')
                    out=folder/str(relative);out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(archive.extractfile(member).read());count+=1
        records.append(dict(name=name,version=version,license=manifest.get('license'),license_file=manifest.get('license-file'),repository=manifest.get('repository'),source_url=url,archive=filename,sha256=sha,bytes=path.stat().st_size,notice_files=count,scope='Cargo.lock superset: includes build/dev/platform-conditional crates; not a claim that every crate is linked'))
        (ROOT/'licenses/rust-source-manifest.json').write_text(json.dumps(records,indent=2),encoding='utf-8');print(json.dumps(dict(name=name,version=version,license=manifest.get('license'))),flush=True);time.sleep(1)
    session.close()
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--destination',type=Path,required=True);args=parser.parse_args();collect(args.destination)
