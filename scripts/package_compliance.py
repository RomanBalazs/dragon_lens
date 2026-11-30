"""Preserve every original notice byte while keeping Windows paths short."""
from pathlib import Path
import hashlib,json,re,shutil

def sanitize_sbom(data:bytes):
    """Remove vendor build-local identifiers, preserving dependency links/terms."""
    value=json.loads(data);mapping={};occurrences=0
    def walk(item,key=''):
        nonlocal occurrences
        if isinstance(item,dict):return {name:walk(child,name) for name,child in item.items()}
        if isinstance(item,list):return [walk(child,key) for child in item]
        if isinstance(item,str) and re.search(r'[A-Za-z]:[\\/]+Users[\\/]+',item):
            if key not in ('bom-ref','ref','dependsOn'):raise ValueError('SBOM contains a non-identifier local path requiring explicit review')
            occurrences+=1
            return mapping.setdefault(item,'urn:dragonlens:upstream-build-id:'+hashlib.sha256(item.encode()).hexdigest()[:16])
        return item
    clean=walk(value)
    return (json.dumps(clean,ensure_ascii=True,indent=2)+'\n').encode(),dict(unique_identifiers=len(mapping),occurrences=occurrences)

def sanitize_vendor_sboms(package:Path):
    changed=0
    for file in (package/'_internal').glob('*.dist-info/sboms/*.json'):
        original=file.read_bytes();clean,counts=sanitize_sbom(original)
        if counts['occurrences']:file.write_bytes(clean);changed+=1
    return changed

def license_tree(source:Path,target:Path):
    if target.exists():raise ValueError('Use a new compliance staging directory')
    (target/'texts').mkdir(parents=True);index=[]
    for file in sorted(source.rglob('*')):
        if file.is_symlink() or getattr(file,'is_junction',lambda:False)():raise ValueError('License reparse points are not supported')
        if not file.is_file():continue
        data=file.read_bytes();sha=hashlib.sha256(data).hexdigest();suffix='.rtf' if file.suffix.lower()=='.rtf' else '.txt';name='texts/'+sha[:32]+suffix;out=target/name
        if out.exists():
            if out.read_bytes()!=data:raise ValueError('Notice filename collision')
        else:out.write_bytes(data)
        index.append(dict(source=file.relative_to(source).as_posix(),file=name,sha256=sha,bytes=len(data)))
        if file.parent==source:
            # Human-readable entry points and machine inventories remain easy
            # to find. Deep third-party paths are indexed instead of nested.
            shutil.copy2(file,target/file.name)
    for name in ('SOURCES.md','BUILDING.md'):
        file=source.parent/name
        if file.is_file():
            data=file.read_bytes();sha=hashlib.sha256(data).hexdigest();out='texts/'+sha[:32]+'.txt'
            (target/out).write_bytes(data);shutil.copy2(file,target/name)
            index.append(dict(source=name,source_scope='repository root',file=out,sha256=sha,bytes=len(data)))
    (target/'license-index.json').write_text(json.dumps(dict(schema=1,note='Original upstream contents are byte-for-byte preserved. source paths refer to the public repository licenses directory; file paths are relative to this directory.',files=index),indent=2),encoding='utf-8')
    assert all(hashlib.sha256((target/item['file']).read_bytes()).hexdigest()==item['sha256'] for item in index)
    return target

def compact_duplicate_metadata_notices(package:Path,backup:Path):
    """Move only byte-verified redundant notices, preserving original-path index."""
    package=package.resolve(strict=True);backup=backup.absolute()
    if backup.exists() or package==backup or package in backup.parents:raise ValueError('Use a new external notice backup directory')
    index_path=package/'_internal/licenses/license-index.json';index=json.loads(index_path.read_text())
    texts=package/'_internal/licenses';by_hash={item['sha256']:item['file'] for item in index['files']};moves=[];aliases=[]
    for metadata in sorted((package/'_internal').glob('*.dist-info')):
        for candidate in sorted(metadata.iterdir()):
            if not any(part in candidate.name.lower() for part in ('license','copying','notice')):continue
            files=sorted(p for p in candidate.rglob('*') if p.is_file()) if candidate.is_dir() else [candidate]
            for file in files:
                if file.is_symlink() or getattr(file,'is_junction',lambda:False)():raise ValueError('Notice reparse point')
                data=file.read_bytes();sha=hashlib.sha256(data).hexdigest()
                if sha not in by_hash or (texts/by_hash[sha]).read_bytes()!=data:raise ValueError('An original metadata notice is missing from the compact notice set: '+file.name)
                aliases.append(dict(source=file.relative_to(package).as_posix(),source_scope='original portable metadata path; duplicate moved to indexed texts',file=by_hash[sha],sha256=sha,bytes=len(data)))
            moves.append(candidate)
    backup.parent.mkdir(parents=True,exist_ok=True)
    backup_parent=backup.parent.resolve(strict=True)
    if package==backup_parent or package in backup_parent.parents:raise ValueError('Backup must be outside package')
    backup.mkdir()
    for candidate in moves:
        source=candidate.resolve(strict=True)
        if not source.is_relative_to(package):raise ValueError('Notice path escaped package')
        destination=backup/candidate.relative_to(package);destination.parent.mkdir(parents=True,exist_ok=True)
        if not destination.parent.resolve().is_relative_to(backup.resolve()):raise ValueError('Backup path escaped destination')
        candidate.rename(destination)
    index['files'].extend(aliases);index_path.write_text(json.dumps(index,indent=2),encoding='utf-8')
    return len(aliases)
