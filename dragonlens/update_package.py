"""Fail-closed portable package validation. Only stdlib; shared by frozen helper."""
from pathlib import Path,PurePosixPath
from functools import total_ordering
import hashlib,json,os,re,stat,struct,zipfile,shutil,secrets

PRODUCT='Dragon989.DragonLens'
MANIFEST='application-manifest.json'
MAX_ZIP=1024**3
MAX_EXPANDED=2*1024**3
MAX_FILES=6000
ROOT_FILES={'DragonLens.exe',MANIFEST,'README.md','THIRD_PARTY_NOTICES.md','LICENSE','RELEASE_NOTES.md','CANDIDATE.txt','SHA256.txt'}
class UpdateError(ValueError):
    """A public reason code. Never put remote content or file paths in errors."""
    def __init__(self,code):self.code=code;super().__init__(code)

@total_ordering
class Version:
    def __init__(self,tag):
        if not isinstance(tag,str) or len(tag)>128:raise UpdateError('invalid_version')
        m=re.fullmatch(r'v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?',tag if isinstance(tag,str) else '')
        if not m:raise UpdateError('invalid_version')
        self.numbers=tuple(map(int,m.group(1,2,3)));self.pre=tuple(m[4].split('.')) if m[4] else ()
        if any(p.isdigit() and len(p)>1 and p.startswith('0') for p in self.pre):raise UpdateError('invalid_version')
        self.value='.'.join(map(str,self.numbers))+('-'+'.'.join(self.pre) if self.pre else '')
        self.key=(*self.numbers,not bool(self.pre),tuple((0,int(p)) if p.isdigit() else (1,p) for p in self.pre))
    @property
    def supported(self):return not self.pre or bool(re.fullmatch(r'beta(?:\.(?:0|[1-9]\d*))?','.'.join(self.pre)))
    def __eq__(self,other):return isinstance(other,Version) and self.key==other.key
    def __lt__(self,other):return self.key<other.key

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def atomic_json(path,data,*,replace=None):
    path=Path(path);temporary=path.with_name(path.name+'.'+secrets.token_hex(8)+'.tmp')
    try:
        with temporary.open('x',encoding='utf-8') as f:
            json.dump(data,f,ensure_ascii=True,sort_keys=True);f.flush();os.fsync(f.fileno())
        (replace or os.replace)(temporary,path)
    finally:temporary.unlink(missing_ok=True)

def no_reparse(path):
    path=Path(os.path.abspath(path))
    for part in (path,*path.parents):
        if part.exists() or part.is_symlink():
            s=part.lstat()
            if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:raise UpdateError('unsafe_path')
    return path

def regular_files(root):
    """Bounded walk; reject junctions before descending, never follow them."""
    count=[0]
    def walk(folder):
        for item in os.scandir(folder):
            count[0]+=1
            if count[0]>MAX_FILES*3:raise UpdateError('expanded_limit')
            path=no_reparse(item.path)
            if item.is_dir(follow_symlinks=False):yield from walk(path)
            elif item.is_file(follow_symlinks=False):yield path
            else:raise UpdateError('unsafe_path')
    yield from walk(no_reparse(root))

def safe_name(name):
    if not isinstance(name,str) or not name or len(name)>220 or '\\' in name or ':' in name or '\x00' in name:raise UpdateError('unsafe_archive')
    if name.startswith('/') or any(ord(c)<32 for c in name):raise UpdateError('unsafe_archive')
    parts=name.rstrip('/').split('/')
    if any(not p or p in ('.','..') or p[-1] in ' .' or re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',p,re.I) or any(c in p for c in '<>"|?*') for p in parts):raise UpdateError('unsafe_archive')
    return PurePosixPath(*parts)

def owned_name(name):
    p=safe_name(name)
    if p.parts[0]=='_internal' and len(p.parts)>1:return True
    return len(p.parts)==1 and name in ROOT_FILES

def architecture(path):
    try:
        with Path(path).open('rb') as f:
            head=f.read(64)
            if head[:2]!=b'MZ' or len(head)!=64:raise UpdateError('wrong_architecture')
            offset=struct.unpack_from('<I',head,60)[0]
            if not 64<=offset<=16*1024**2:raise UpdateError('wrong_architecture')
            f.seek(offset);pe=f.read(6)
            if pe!=b'PE\0\0\x64\x86':raise UpdateError('wrong_architecture')
    except (OSError,struct.error):raise UpdateError('wrong_architecture') from None

def validate_metadata(data):
    try:
        if data['product']!=PRODUCT or data['platform']!='Windows-x64' or type(data['schema']) is not int or data['schema']!=1 or not Version(data['version']).supported or Version(data['version']).value!=data['version']:raise UpdateError('invalid_manifest')
        files=data['files']
        if not isinstance(files,dict) or not 4<=len(files)<=MAX_FILES:raise UpdateError('invalid_manifest')
        required={'DragonLens.exe','_internal/DragonLensUpdater.exe','_internal/dragonlens/locales/en.json'}
        runtimes={name for name in files if re.fullmatch(r'_internal/python3(?:12|13)\.dll',name)}
        if not required<=files.keys() or len(runtimes)!=1:raise UpdateError('invalid_manifest')
        seen=set();total=0
        for name,meta in files.items():
            if not owned_name(name) or name==MANIFEST or name.casefold() in seen:raise UpdateError('invalid_manifest')
            seen.add(name.casefold())
            if set(meta)!={'sha256','size'} or not re.fullmatch('[a-f0-9]{64}',meta['sha256']) or type(meta['size']) is not int or not 0<=meta['size']<=MAX_EXPANDED:raise UpdateError('invalid_manifest')
            total+=meta['size']
        if total>MAX_EXPANDED:raise UpdateError('expanded_limit')
        return data
    except UpdateError:raise
    except (KeyError,TypeError,AttributeError):raise UpdateError('invalid_manifest') from None

def read_manifest(root,version=None,verify=True):
    root=no_reparse(root);path=root/MANIFEST
    try:
        if path.stat().st_size>2*1024**2:raise UpdateError('invalid_manifest')
        data=json.loads(path.read_text(encoding='utf-8'))
        validate_metadata(data)
        if data.get('product')!=PRODUCT or data.get('platform')!='Windows-x64' or data.get('schema')!=1:raise UpdateError('invalid_manifest')
        v=Version(data['version'])
        if not v.supported or (version is not None and v!=Version(version)):raise UpdateError('invalid_manifest')
        files=data['files']
        if not isinstance(files,dict) or not 4<=len(files)<=MAX_FILES:raise UpdateError('invalid_manifest')
        required={'DragonLens.exe','_internal/DragonLensUpdater.exe','_internal/dragonlens/locales/en.json'}
        if not required<=files.keys():raise UpdateError('invalid_manifest')
        seen=set()
        for name,meta in files.items():
            if not owned_name(name) or name==MANIFEST or name.casefold() in seen:raise UpdateError('invalid_manifest')
            seen.add(name.casefold())
            if set(meta)!={'sha256','size'} or not re.fullmatch('[a-f0-9]{64}',meta['sha256']) or type(meta['size']) is not int or not 0<=meta['size']<=MAX_EXPANDED:raise UpdateError('invalid_manifest')
            if verify:
                file=no_reparse(root/name)
                if not file.is_file() or file.stat().st_size!=meta['size'] or sha(file)!=meta['sha256']:raise UpdateError('package_changed')
        if sum(m['size'] for m in files.values())>MAX_EXPANDED:raise UpdateError('expanded_limit')
        if verify:
            architecture(root/'DragonLens.exe');architecture(root/'_internal/DragonLensUpdater.exe')
            actual={p.relative_to(root).as_posix() for p in regular_files(root/'_internal')}
            if actual!={p for p in files if p.startswith('_internal/')}:raise UpdateError('unowned_internal_files')
        return data
    except UpdateError:raise
    except PermissionError:raise UpdateError('package_locked') from None
    except (OSError,ValueError,KeyError,TypeError,AttributeError):raise UpdateError('invalid_manifest') from None

def verify_checksum(path,text,basename):
    if not isinstance(text,str) or len(text)>128*1024:raise UpdateError('invalid_checksum')
    entries={};seen=set()
    for line in text.splitlines():
        m=re.fullmatch(r'([a-fA-F0-9]{64}) [ *]([^\r\n]+)',line)
        if not m or m[2].casefold() in seen:raise UpdateError('invalid_checksum')
        seen.add(m[2].casefold());safe_name(m[2]);entries[m[2]]=m[1].lower()
    if basename not in entries or sha(path)!=entries[basename]:raise UpdateError('checksum_mismatch')
    return entries[basename]

def extract_verified(archive,destination,version,cancel=lambda:False):
    destination=no_reparse(destination)
    if destination.exists():raise UpdateError('unsafe_path')
    if Path(archive).stat().st_size>MAX_ZIP:raise UpdateError('download_limit')
    try:
        with zipfile.ZipFile(archive) as z:
            infos=z.infolist();seen=set();total=0;files=[]
            if not infos or len(infos)>MAX_FILES+200:raise UpdateError('expanded_limit')
            for i in infos:
                p=safe_name(i.filename);mode=i.external_attr>>16
                if p.parts[0]!='DragonLens-Desktop' or len(p.parts)<2:raise UpdateError('unsafe_archive')
                key=str(p).casefold()
                if key in seen or mode&0o170000 not in (0,stat.S_IFREG,stat.S_IFDIR) or i.flag_bits&1:raise UpdateError('unsafe_archive')
                seen.add(key)
                if i.is_dir():continue
                relative='/'.join(p.parts[1:])
                if not owned_name(relative):raise UpdateError('unsafe_archive')
                total+=i.file_size
                if i.file_size>MAX_EXPANDED or total>MAX_EXPANDED or (i.file_size>1024**2 and i.file_size>max(1,i.compress_size)*300):raise UpdateError('expanded_limit')
                files.append((i,relative))
            # File/directory collisions are rejected before any extraction.
            file_names={name.casefold() for _,name in files}
            if any('/'.join(PurePosixPath(n).parts[:i]).casefold() in file_names for n in file_names for i in range(1,len(PurePosixPath(n).parts))):raise UpdateError('unsafe_archive')
            if shutil.disk_usage(destination.parent).free<total+64*1024**2:raise UpdateError('disk_space')
            destination.mkdir(mode=0o700)
            for i,name in files:
                if cancel():raise UpdateError('cancelled')
                target=destination/name;target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as src,target.open('xb') as dst:
                    remaining=i.file_size
                    while chunk:=src.read(min(1024**2,remaining+1)):
                        remaining-=len(chunk)
                        if remaining<0:raise UpdateError('expanded_limit')
                        dst.write(chunk)
                    if remaining:raise UpdateError('truncated_zip')
            if cancel():raise UpdateError('cancelled')
            manifest=read_manifest(destination,version)
            if cancel():raise UpdateError('cancelled')
            if file_names!={p.casefold() for p in manifest['files']}|{MANIFEST.casefold()}:raise UpdateError('invalid_manifest')
            return destination
    except (zipfile.BadZipFile,EOFError,RuntimeError):raise UpdateError('truncated_zip') from None
