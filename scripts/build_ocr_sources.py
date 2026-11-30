"""Pinned, offline, full-codec MSVC OCR build. Build recipe; no downloads or system installation."""
from pathlib import Path
import hashlib,json,os,re,shutil,subprocess,sys,tarfile,time

import argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--archives',type=Path,required=True)
parser.add_argument('--work',type=Path,required=True)
parser.add_argument('--cmake',type=Path,required=True)
parser.add_argument('--vs-instance',type=Path,required=True)
parser.add_argument('--sdk',default='10.0.22621.0')
args=parser.parse_args()
ROOT=Path(os.environ.get('DRAGONLENS_ROOT',Path(__file__).resolve().parents[1])).resolve()
BASE=args.work.resolve();SRC=BASE/'sources';BUILD=BASE/'build';PREFIX=BASE/'prefix';AUDIT=BASE/'audit';LOGS=AUDIT/'logs'
CMAKE=args.cmake.resolve(strict=True);VS=args.vs_instance.resolve(strict=True);ARCHIVES=args.archives.resolve(strict=True)
AUDIT.mkdir(parents=True,exist_ok=True)
for folder in (SRC,BUILD,PREFIX,LOGS,BASE/'temp'): folder.mkdir(parents=True,exist_ok=True)
env=dict(os.environ)
for key in ('PYTHONHOME','PYTHONPATH','VIRTUAL_ENV','CONDA_PREFIX','DESTDIR','CMAKE_PREFIX_PATH'):
    env.pop(key,None)
env.update(TEMP=str(BASE/'temp'),TMP=str(BASE/'temp'),
           PATH=os.pathsep.join([str(CMAKE.parent),str(Path(sys.executable).parent),str(Path(sys.base_prefix)),str(Path(os.environ['SystemRoot'])/'System32'),os.environ['SystemRoot']]),
           MSBUILDDISABLENODEREUSE='1',DOTNET_CLI_TELEMETRY_OPTOUT='1',VSCMD_SKIP_SENDTELEMETRY='1',
           DOTNET_CLI_HOME=str(BASE/'cache/dotnet'),NUGET_PACKAGES=str(BASE/'cache/nuget'),
           NUGET_HTTP_CACHE_PATH=str(BASE/'cache/nuget-http'))
state=dict(status='IN_PROGRESS',source_inputs=[],steps=[],prefix=str(PREFIX),network_requests_during_build=0)
def save():
    (AUDIT/'ocr-build-state.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def run(args,log):
    started=time.monotonic()
    with log.open('a',encoding='utf-8') as out:
        out.write('\nCOMMAND '+subprocess.list2cmdline([str(v) for v in args])+'\n');out.flush()
        process=subprocess.run([str(v) for v in args],cwd=BASE,env=env,stdout=out,stderr=subprocess.STDOUT)
    row=dict(command=[str(v) for v in args],log=str(log),seconds=round(time.monotonic()-started,3),exit_code=process.returncode)
    state['steps'].append(row);save()
    if process.returncode:raise RuntimeError(f'Native build failed ({process.returncode}); inspect {log}')
def extract(path,key,expected):
    assert digest(path)==expected, f'Source identity changed: {path.name}'
    target=SRC/key
    if target.exists():
        marker=target/'.archive-sha256'
        assert marker.is_file() and marker.read_text()==expected,'Do not overwrite partial/unreviewed source extraction'
        state['source_inputs'].append(dict(component=key,archive=path.name,sha256=expected,reused_extraction=True));save()
        return next(p for p in target.iterdir() if p.is_dir())
    target.mkdir()
    archive=path
    with tarfile.open(archive) as tar:
        members=tar.getmembers()
        for member in members:
            name=Path(member.name)
            if name.is_absolute() or '..' in name.parts or '\\' in member.name or ':' in member.name:
                raise ValueError('Unsafe source archive member')
        # Full original archives remain untouched. Build extraction skips only
        # symlinks/devices; no source-corpus filtering or test-key stripping.
        regular=[m for m in members if m.isfile() or m.isdir()]
        tar.extractall(target,members=regular,filter='data')
    (target/'.archive-sha256').write_text(expected)
    roots=[p for p in target.iterdir() if p.is_dir()]
    assert len(roots)==1, f'Unexpected source root: {key}'
    state['source_inputs'].append(dict(component=key,archive=path.name,sha256=expected));save()
    return roots[0]

def apply_unified_patch(source,patch):
    """Exact complete-context matching, including deterministic line offsets."""
    lines=patch.read_text(encoding='utf-8').splitlines(keepends=True);index=0;changed=[];outputs=[]
    while index<len(lines):
        if not lines[index].startswith('--- '):index+=1;continue
        old_name=lines[index][4:].split()[0];index+=1
        assert lines[index].startswith('+++ ')
        new_name=lines[index][4:].split()[0];index+=1
        old_parts=Path(old_name).parts;new_parts=Path(new_name).parts
        assert len(old_parts)>1 and old_parts[1:]==new_parts[1:]
        relative=Path(*old_parts[1:]);assert '..' not in relative.parts and not relative.is_absolute()
        target=source/relative;before=target.read_bytes();content=before.decode('utf-8').splitlines(keepends=True)
        while index<len(lines) and lines[index].startswith('@@'):
            match=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',lines[index]);assert match
            index+=1;old=[];new=[]
            while index<len(lines) and not lines[index].startswith(('@@','--- ','diff ')):
                row=lines[index]
                if row.startswith(' '):old.append(row[1:]);new.append(row[1:])
                elif row.startswith('-'):old.append(row[1:])
                elif row.startswith('+'):new.append(row[1:])
                elif row.startswith('\\ No newline'):raise ValueError('Explicit no-newline patch case requires review')
                else:break
                index+=1
            assert len(old)==int(match[2] or 1) and len(new)==int(match[4] or 1),'Hunk counts differ'
            candidates=[i for i in range(len(content)-len(old)+1) if content[i:i+len(old)]==old]
            if len(candidates)!=1:raise ValueError(f'Patch context is not uniquely exact: {relative}, hunk {match[0]}, matches={len(candidates)}')
            start=candidates[0];content[start:start+len(old)]=new
        data=''.join(content).encode('utf-8');outputs.append((target,data))
        changed.append(dict(file=relative.as_posix(),before_sha256=hashlib.sha256(before).hexdigest(),after_sha256=hashlib.sha256(data).hexdigest()))
    for target,data in outputs:target.write_bytes(data)
    return changed

def wrapper(key,sources,headers,definitions=()):
    folder=BUILD/(key+'-wrapper');folder.mkdir(exist_ok=True)
    source=paths[key]
    includes=[source]
    if (source/'src').is_dir():includes.append(source/'src')
    text='cmake_minimum_required(VERSION 3.15)\nproject('+key+' VERSION 1.0 LANGUAGES C)\n'
    text+='add_library('+key+' SHARED\n'+''.join(' "'+str(source/v).replace('\\','/')+'"\n' for v in sources)+')\n'
    text+='set_target_properties('+key+' PROPERTIES WINDOWS_EXPORT_ALL_SYMBOLS ON)\n'
    text+='target_include_directories('+key+' PRIVATE '+''.join('"'+str(v).replace('\\','/')+'" ' for v in includes)+')\n'
    text+='target_compile_definitions('+key+' PRIVATE _CRT_SECURE_NO_WARNINGS '+ ' '.join(definitions)+')\n'
    if key=='b2':
        (folder/'config.h').write_text('#define NATIVE_LITTLE_ENDIAN 1\n#define SUFFIX\n')
        text+='target_include_directories(b2 PRIVATE "'+str(folder).replace('\\','/')+'")\n'
    text+='install(TARGETS '+key+' RUNTIME DESTINATION bin ARCHIVE DESTINATION lib)\n'
    text+='install(FILES '+''.join('"'+str(source/v).replace('\\','/')+'" ' for v in headers)+' DESTINATION include)\n'
    (folder/'CMakeLists.txt').write_text(text,encoding='utf-8')
    return folder

def build(key,options=(),subdir=''):
    source=Path(subdir) if isinstance(subdir,Path) else paths[key]/subdir
    folder=BUILD/key;log=LOGS/(key+'.txt')
    if (folder/'.install-complete.json').exists():return
    print('BUILD '+key,flush=True)
    common=['-G','Visual Studio 17 2022','-A','x64','-T','v143',
            '-DCMAKE_GENERATOR_INSTANCE='+str(VS),'-DCMAKE_SYSTEM_VERSION='+args.sdk,
            '-DCMAKE_INSTALL_PREFIX='+str(PREFIX),'-DCMAKE_PREFIX_PATH='+str(PREFIX),
            '-DCMAKE_INSTALL_LIBDIR=lib','-DBUILD_SHARED_LIBS=ON','-DBUILD_TESTING=OFF',
            '-DCMAKE_INSTALL_SYSTEM_RUNTIME_LIBS_SKIP=TRUE','-DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF',
            '-DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF','-DCMAKE_DISABLE_FIND_PACKAGE_PkgConfig=TRUE']
    run([CMAKE,'-S',source,'-B',folder,*common,*options],log)
    run([CMAKE,'--build',folder,'--config','Release','--parallel','2'],log)
    run([CMAKE,'--install',folder,'--config','Release'],log)
    (folder/'.install-complete.json').write_text(json.dumps(dict(component=key,source=str(source),options=list(options))),encoding='utf-8')

try:
    inputs=json.loads((ROOT/'licenses/ocr-source-inputs.json').read_text(encoding='utf-8'))
    paths={}
    for item in inputs:
        if item.get('build_key'):paths[item['build_key']]=extract(ARCHIVES/item['archive'],item['build_key'],item['sha256'])
    patch=next(p for p in inputs if 'APNG' in p['component'])
    patch_file=ARCHIVES/patch['archive'];assert digest(patch_file)==patch['sha256']
    patch_record=BASE/'png-apng-patch.json'
    if not patch_record.exists():
        # The pinned Mozilla patch retains an old version-name context and
        # export ordinals which collide with the later eXIf_1 APIs. Port only
        # those header details to 1.6.43; preserve every API implementation.
        adapted=patch_file.read_text(encoding='utf-8').replace('png_libpng_version_1_6_37','png_libpng_version_1_6_43')
        adapted=re.sub(r'^\+PNG_EXPORT\((\d+),',lambda m:'+PNG_EXPORT('+str(int(m[1])+2)+',',adapted,flags=re.M)
        adapted_path=BASE/'apng-libpng-1.6.43.patch';adapted_path.write_text(adapted,encoding='utf-8',newline='')
        changes=apply_unified_patch(paths['png'],adapted_path)
        patch_record.write_text(json.dumps(dict(original_patch_sha256=patch['sha256'],adapted_patch_sha256=digest(adapted_path),adaptation='Version context 1.6.37 -> 1.6.43; twenty APNG export ordinals 248..267 -> 250..269, preserving existing 248/249 eXIf_1 APIs',files=changes),indent=2),encoding='utf-8')
    build('zlib',['-DZLIB_BUILD_EXAMPLES=OFF'])
    build('png',['-DPNG_SHARED=ON','-DPNG_STATIC=OFF','-DPNG_TESTS=OFF','-DPNG_TOOLS=OFF'])
    build('jpeg',['-DENABLE_SHARED=ON','-DENABLE_STATIC=OFF','-DWITH_SIMD=OFF','-DWITH_JAVA=OFF'])
    build('deflate',['-DLIBDEFLATE_BUILD_SHARED_LIB=ON','-DLIBDEFLATE_BUILD_STATIC_LIB=OFF','-DLIBDEFLATE_BUILD_GZIP=OFF','-DLIBDEFLATE_BUILD_TESTS=OFF'])
    build('lerc',['-DBUILD_TESTING=OFF'])
    build('xz',['-DXZ_TOOL_XZ=OFF','-DXZ_TOOL_XZDEC=OFF','-DXZ_TOOL_LZMADEC=OFF','-DXZ_TOOL_LZMAINFO=OFF','-DENABLE_NLS=OFF'])
    build('zstd',['-DZSTD_BUILD_SHARED=ON','-DZSTD_BUILD_STATIC=OFF','-DZSTD_BUILD_PROGRAMS=OFF','-DZSTD_BUILD_TESTS=OFF',
                  '-DCMAKE_RC_FLAGS=/I'+str(paths['zstd']/'lib')],subdir='build/cmake')
    build('lz4',['-DBUILD_SHARED_LIBS=ON','-DBUILD_STATIC_LIBS=OFF','-DLZ4_BUILD_CLI=OFF','-DLZ4_BUILD_LEGACY_LZ4C=OFF'],subdir='build/cmake')
    build('webp',['-DWEBP_BUILD_ANIM_UTILS=OFF','-DWEBP_BUILD_CWEBP=OFF','-DWEBP_BUILD_DWEBP=OFF','-DWEBP_BUILD_GIF2WEBP=OFF','-DWEBP_BUILD_IMG2WEBP=OFF','-DWEBP_BUILD_VWEBP=OFF','-DWEBP_BUILD_WEBPMUX=OFF','-DWEBP_BUILD_WEBPINFO=OFF','-DWEBP_BUILD_EXTRAS=OFF'])
    build('openjpeg',['-DBUILD_CODEC=OFF','-DBUILD_TESTING=OFF','-DBUILD_DOC=OFF','-DBUILD_JPIP=OFF'])
    jbig_sources=['libjbig/jbig.c','libjbig/jbig_ar.c','libjbig/jbig85.c']
    build('jbig',subdir=wrapper('jbig',jbig_sources,['libjbig/jbig.h','libjbig/jbig_ar.h','libjbig/jbig85.h']))
    build('bz2',subdir=wrapper('bz2',['blocksort.c','huffman.c','crctable.c','randtable.c','compress.c','decompress.c','bzlib.c'],['bzlib.h'],['BZ_EXPORT']))
    gif_sources=['dgif_lib.c','egif_lib.c','gifalloc.c','gif_err.c','gif_font.c','gif_hash.c','openbsd-reallocarray.c']
    gif_sources=[v for v in gif_sources if (paths['gif']/v).is_file()]
    build('gif',subdir=wrapper('gif',gif_sources,['gif_lib.h'],['strtok_r=strtok_s']))
    b2_sources=[str(v.relative_to(paths['b2'])) for v in (paths['b2']/'src').glob('*-ref.c')]
    assert b2_sources,'BLAKE2 reference implementation missing'
    b2_sources += ['src/blake2bp.c','src/blake2sp.c']
    build('b2',subdir=wrapper('b2',b2_sources,['src/blake2.h']))
    build('tiff',['-Dtiff-tools=OFF','-Dtiff-tests=OFF','-Dtiff-contrib=OFF','-Dtiff-docs=OFF'])
    build('expat',['-DEXPAT_SHARED_LIBS=ON','-DEXPAT_BUILD_TESTS=OFF','-DEXPAT_BUILD_EXAMPLES=OFF','-DEXPAT_BUILD_TOOLS=OFF','-DEXPAT_BUILD_DOCS=OFF'],subdir='expat')
    build('archive',['-DENABLE_TEST=OFF','-DENABLE_TAR=OFF','-DENABLE_CPIO=OFF','-DENABLE_CAT=OFF',
                     '-DENABLE_OPENSSL=OFF','-DENABLE_NETTLE=OFF','-DENABLE_MBEDTLS=OFF',
                     '-DENABLE_CNG=ON','-DENABLE_ICONV=OFF','-DENABLE_LIBXML2=OFF',
                     '-DLIBB2_INCLUDE_DIR='+str(PREFIX/'include'),'-DLIBB2_LIBRARY='+str(PREFIX/'lib/b2.lib'),
                     '-DCMAKE_REQUIRED_INCLUDES='+str(PREFIX/'include'),'-U','HAVE_EXPAT_H'])
    build('leptonica',['-DSW_BUILD=OFF','-DBUILD_PROG=OFF','-DSTRICT_CONF=ON',
                       '-DENABLE_ZLIB=ON','-DENABLE_PNG=ON','-DENABLE_GIF=ON','-DENABLE_JPEG=ON',
                       '-DENABLE_TIFF=ON','-DENABLE_WEBP=ON','-DENABLE_OPENJPEG=ON'])
    build('tesseract',['-DSW_BUILD=OFF','-DBUILD_TRAINING_TOOLS=OFF','-DBUILD_TESTS=OFF',
                       '-DOPENMP_BUILD=OFF','-DENABLE_NATIVE=OFF','-DDISABLE_CURL=ON',
                       '-DDISABLE_ARCHIVE=OFF','-DDISABLE_TIFF=OFF','-DGRAPHICS_DISABLED=ON',
                       '-DLeptonica_DIR='+str(PREFIX/'cmake')])
    state['status']='COMPILED_PENDING_NATIVE_FORMAT_AND_SOURCE_AUDITS';save()
except BaseException as error:
    state['status']='STOPPED';state['error']=str(error);save();raise
