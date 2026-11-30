"""Official-build provenance and external Windows-runtime packaging policy.

These checks run at build time. They never verify publisher signatures or
restrict replacement libraries at application startup.
"""
from pathlib import Path
import hashlib,json,os,re,sys,zipfile

MS_RUNTIME=re.compile(r'^(?:vcruntime\d+[^.]*|msvcp\d+[^.]*|msvcr\d+[^.]*|concrt\d+[^.]*|vcomp\d+[^.]*|mfc\d+[^.]*|atl\d+[^.]*|msvcrt|ucrtbase(?:d)?|api-ms-win-crt-[^.]+)\.dll$',re.I)
AGENT_MARKERS=('codex-primary-runtime','codex-runtimes','.codex')

def external_microsoft_runtime(name):
    return bool(MS_RUNTIME.fullmatch(str(name).replace('\\','/').rsplit('/',1)[-1]))

def agent_runtime(path):
    return any(part.casefold() in AGENT_MARKERS for part in Path(path).parts)

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def verify_build_runtime(repository):
    custom=os.environ.get('DRAGONLENS_LOCAL_CUSTOM_BUILD')=='1'
    if agent_runtime(sys.base_prefix) or agent_runtime(sys.executable):
        raise RuntimeError('Agent-managed Python is not an approved release build environment')
    if sys.maxsize<=2**32 or (sys.version_info[:2]!=(3,13) and not custom):
        raise RuntimeError('Use the reviewed Windows x64 CPython 3.13 environment')
    manifest=json.loads((Path(repository)/'licenses/python-runtime-provenance.json').read_text(encoding='utf-8'))
    mismatches=[]
    for file in manifest['native_files']:
        path=Path(sys.base_prefix)/file['runtime_path']
        if not path.is_file() or sha(path)!=file['sha256']:mismatches.append(file['runtime_path'])
    if mismatches and not custom:
        raise RuntimeError('Official Python package correspondence differs: '+', '.join(mismatches))
    return dict(custom_library_build=custom,python_core_matches_manifest=not mismatches,mismatches=mismatches)

def filter_binaries(entries,allowed_roots,system_root,approved_files=None):
    roots=[Path(p).resolve() for p in allowed_roots]
    system=Path(system_root).resolve();kept=[];excluded=[]
    for entry in entries:
        destination,source,kind=entry
        path=Path(source).resolve()
        if agent_runtime(path):raise RuntimeError('Agent runtime dependency is forbidden: '+path.name)
        if external_microsoft_runtime(destination) or external_microsoft_runtime(path.name):
            excluded.append(dict(file=destination,reason='External official Microsoft VC/UCRT prerequisite'));continue
        if path.is_relative_to(system):
            excluded.append(dict(file=destination,reason='Windows OS prerequisite; never redistribute from System32'));continue
        expected=(approved_files or {}).get(str(path))
        if expected is not None and sha(path)!=expected:
            raise RuntimeError('Verified first-party build output changed: '+path.name)
        if expected is None and not any(path.is_relative_to(root) for root in roots):
            raise RuntimeError('Native dependency has no reviewed build-environment origin: '+path.name)
        kept.append(entry)
    return kept,excluded

def record_built_helper(repository):
    """Allow exactly our freshly built helper after inspecting its nested core."""
    repository=Path(repository);helper=repository/'build/helper-dist/DragonLensUpdater.exe'
    from PyInstaller.archive.readers import CArchiveReader
    reader=CArchiveReader(str(helper))
    manifest=json.loads((repository/'licenses/python-runtime-provenance.json').read_text())
    approved={r['sha256'] for r in manifest['native_files']}
    for name in reader.toc:
        if external_microsoft_runtime(name):raise RuntimeError('Helper still embeds a Microsoft prerequisite')
        if Path(name).suffix.lower() in ('.dll','.pyd'):
            if hashlib.sha256(reader.extract(name)).hexdigest() not in approved:
                raise RuntimeError('Helper contains an unreviewed native dependency: '+name)
    receipt=dict(sha256=sha(helper),entry_sha256=sha(repository/'scripts/updater_entry.py'),
                 native_core_matches_official_package=True)
    (repository/'build/verified-helper.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    return receipt

def apply_spec_policy(analysis,repository,label):
    repository=Path(repository)
    roots=[Path(sys.prefix),Path(sys.base_prefix)]
    custom=os.environ.get('DRAGONLENS_LOCAL_CUSTOM_BUILD')=='1'
    if custom:
        extra=os.environ.get('DRAGONLENS_NATIVE_LIBRARY_ROOT')
        if extra:roots.append(Path(extra))
    files={}
    if label=='application':
        receipt=json.loads((repository/'build/verified-helper.json').read_text())
        if receipt['entry_sha256']!=sha(repository/'scripts/updater_entry.py'):
            raise RuntimeError('Updater entry differs from its completed build receipt')
        files[str((repository/'build/helper-dist/DragonLensUpdater.exe').resolve())]=receipt['sha256']
    binaries,excluded=filter_binaries(analysis.binaries,roots,os.environ['SystemRoot'],files)
    analysis.binaries=binaries
    destination=repository/'build'/('native-policy-'+label+'.json')
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(json.dumps(dict(excluded=excluded,kept=len(binaries),local_custom_build=custom),indent=2),encoding='utf-8')

def assert_ocr_bundle(repository):
    repository=Path(repository)
    manifest=json.loads((repository/'licenses/ocr-source-build-manifest.json').read_text(encoding='utf-8'))
    bundle=repository/'.tools/ocr-runtime.zip'
    if sha(bundle)!=manifest['zip_sha256']:raise RuntimeError('OCR runtime differs from its complete source-build manifest')
    with zipfile.ZipFile(bundle) as archive:
        names=archive.namelist()
        if len(names)!=len(set(names)) or set(names)!={f['path'] for f in manifest['files']}:
            raise RuntimeError('OCR archive membership differs from its source-build manifest')
        if any(external_microsoft_runtime(name) for name in names):raise RuntimeError('OCR bundle contains a Microsoft prerequisite DLL')
        for file in manifest['files']:
            if hashlib.sha256(archive.read(file['path'])).hexdigest()!=file['sha256']:
                raise RuntimeError('OCR file identity differs: '+file['path'])
    return manifest

def assert_package_without_microsoft_runtime(package):
    package=Path(package)
    forbidden=[p.relative_to(package).as_posix() for p in package.rglob('*') if p.is_file() and external_microsoft_runtime(p.name)]
    archive_path=package/'_internal/ocr-runtime.zip'
    with zipfile.ZipFile(archive_path) as archive:
        forbidden.extend('ocr-runtime.zip!/'+n for n in archive.namelist() if external_microsoft_runtime(n))
    from PyInstaller.archive.readers import CArchiveReader
    helper=CArchiveReader(str(package/'_internal/DragonLensUpdater.exe'))
    forbidden.extend('DragonLensUpdater.exe!/'+n for n in helper.toc if external_microsoft_runtime(n))
    if forbidden:raise RuntimeError('Bundled Microsoft runtime copies remain: '+', '.join(forbidden))
    return dict(passed=True,helper_checked=True,ocr_zip_checked=True,bundled_microsoft_runtime_files=[])


def normalize_external_runtime_imports(package):
    """Resolve wheel-private MSVCP names through the independent prerequisite.

    NumPy wheels import a hash-renamed MSVCP140 DLL. Omitting that DLL alone
    leaves an unresolvable import even when the official runtime is installed.
    Change only that import name (and the PE checksum), never vendor instructions
    or Microsoft DLL bytes. Retain exact before/after and patch-offset evidence.
    """
    import pefile
    package=Path(package).resolve(strict=True);records=[]
    for path in sorted((package/'_internal').rglob('*.pyd')):
        original=path.read_bytes();pe=pefile.PE(data=original)
        changes=[];data=bytearray(original)
        for key in ('DIRECTORY_ENTRY_IMPORT','DIRECTORY_ENTRY_DELAY_IMPORT'):
            for entry in getattr(pe,key,[]):
                name=entry.dll.decode('ascii')
                if not re.fullmatch(r'msvcp140-[a-f0-9]{32}\.dll',name,re.I):continue
                if pe.OPTIONAL_HEADER.DATA_DIRECTORY[4].Size:
                    raise RuntimeError('Refusing to modify a signed vendor extension')
                new=b'MSVCP140.dll';offset=pe.get_offset_from_rva(entry.struct.Name if key=='DIRECTORY_ENTRY_IMPORT' else entry.struct.szName)
                old=name.encode('ascii')+b'\0'
                if original[offset:offset+len(old)]!=old:raise RuntimeError('PE import name location differs')
                data[offset:offset+len(old)]=new+b'\0'*(len(old)-len(new))
                changes.append(dict(before=name,after=new.decode(),offset=offset,original_bytes=len(old)))
        checksum_offset=pe.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum');pe.close()
        if not changes:continue
        parsed=pefile.PE(data=bytes(data));checksum=parsed.generate_checksum();parsed.close()
        data[checksum_offset:checksum_offset+4]=checksum.to_bytes(4,'little')
        allowed=set(range(checksum_offset,checksum_offset+4))
        for change in changes:allowed.update(range(change['offset'],change['offset']+change['original_bytes']))
        if len(data)!=len(original) or any(a!=b and i not in allowed for i,(a,b) in enumerate(zip(original,data))):
            raise RuntimeError('Native import normalization changed unapproved bytes')
        path.write_bytes(data)
        records.append(dict(file=path.relative_to(package).as_posix(),original_sha256=hashlib.sha256(original).hexdigest(),sha256=hashlib.sha256(data).hexdigest(),imports=changes,checksum_offset=checksum_offset))
    return dict(schema=1,purpose='Use independently installed official MSVCP140.dll instead of wheel-private hash alias; no Microsoft DLL redistributed',changed_files=records)
