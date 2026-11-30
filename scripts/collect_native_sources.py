"""Explicit, sequential upstream source/notice collection. Never run sources.

Not a claim that upstream tag archives reproduce vendor binaries. The inventory
must separately establish vendor patches/configuration and binary provenance.
"""
from pathlib import Path,PurePosixPath
import argparse,hashlib,json,tarfile,time
import requests
ROOT=Path(__file__).resolve().parent.parent
SOURCES={
 'rust-31fca3adb283cc9dfd56b49cdee9a96eb9c96ffd':'https://codeload.github.com/rust-lang/rust/tar.gz/31fca3adb283cc9dfd56b49cdee9a96eb9c96ffd',
 'gcc-10.3.0':'https://ftp.gnu.org/gnu/gcc/gcc-10.3.0/gcc-10.3.0.tar.xz',
 'llvm-3.6.2':'https://releases.llvm.org/3.6.2/llvm-3.6.2.src.tar.xz',
 'ffmpeg-9.0.2':'https://codeload.github.com/FFmpeg/FFmpeg/tar.gz/refs/tags/n9.0.2',
 'libvpx-1.17.0':'https://codeload.github.com/webmproject/libvpx/tar.gz/refs/tags/v1.17.0',
 'aom-3.15.0':'https://aomedia.googlesource.com/aom/+archive/refs/tags/v3.15.0.tar.gz',
 'openh264-2.7.0':'https://codeload.github.com/cisco/openh264/tar.gz/refs/tags/v2.7.0',
 'openssl-3.5.8':'https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.5.8',
 'openssl-3.3.1':'https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.3.1',
 'sqlite-3.53.1':'https://codeload.github.com/sqlite/sqlite/tar.gz/refs/tags/version-3.53.1',
 'cpython-3.12.14':'https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.14',
 'gcc-14.1.0':'https://ftp.gnu.org/gnu/gcc/gcc-14.1.0/gcc-14.1.0.tar.xz',
 'libarchive-3.7.4':'https://codeload.github.com/libarchive/libarchive/tar.gz/refs/tags/v3.7.4',
 'brotli-1.1.0':'https://codeload.github.com/google/brotli/tar.gz/refs/tags/v1.1.0',
 'bzip2-1.0.8':'https://sourceware.org/pub/bzip2/bzip2-1.0.8.tar.gz',
 'expat-2.6.2':'https://codeload.github.com/libexpat/libexpat/tar.gz/refs/tags/R_2_6_2',
 'fontconfig-2.15.0':'https://www.freedesktop.org/software/fontconfig/release/fontconfig-2.15.0.tar.xz',
 'freetype-2.13.2':'https://download.savannah.gnu.org/releases/freetype/freetype-2.13.2.tar.xz',
 'harfbuzz-8.5.0':'https://codeload.github.com/harfbuzz/harfbuzz/tar.gz/refs/tags/8.5.0',
 'icu-75.1':'https://github.com/unicode-org/icu/releases/download/release-75-1/icu4c-75_1-src.tgz',
 'graphite2-1.3.14':'https://codeload.github.com/silnrsi/graphite/tar.gz/refs/tags/1.3.14',
 'libjpeg-turbo-3.0.3':'https://codeload.github.com/libjpeg-turbo/libjpeg-turbo/tar.gz/refs/tags/3.0.3',
 'lz4-1.9.4':'https://codeload.github.com/lz4/lz4/tar.gz/refs/tags/v1.9.4',
 'xz-5.6.2':'https://github.com/tukaani-project/xz/releases/download/v5.6.2/xz-5.6.2.tar.xz',
 'openjpeg-2.5.2':'https://codeload.github.com/uclouvain/openjpeg/tar.gz/refs/tags/v2.5.2',
 'pcre2-10.43':'https://codeload.github.com/PCRE2Project/pcre2/tar.gz/refs/tags/pcre2-10.43',
 'pixman-0.43.4':'https://cairographics.org/releases/pixman-0.43.4.tar.gz',
 'libtiff-4.6.0':'https://download.osgeo.org/libtiff/tiff-4.6.0.tar.gz',
 'libwebp-1.4.0':'https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.4.0.tar.gz',
 'zstd-1.5.6':'https://codeload.github.com/facebook/zstd/tar.gz/refs/tags/v1.5.6',
 'zlib-1.3.1':'https://zlib.net/fossils/zlib-1.3.1.tar.gz',
 'libdatrie-0.2.13-candidate':'https://linux.thai.net/pub/thailinux/software/libthai/libdatrie-0.2.13.tar.xz',
 'libthai-0.1.29-candidate':'https://linux.thai.net/pub/thailinux/software/libthai/libthai-0.1.29.tar.xz',
 'libb2-0.98.1-candidate':'https://github.com/BLAKE2/libb2/releases/download/v0.98.1/libb2-0.98.1.tar.gz',
 'libdeflate-1.20-candidate':'https://codeload.github.com/ebiggers/libdeflate/tar.gz/refs/tags/v1.20',
 'libffi-3.4.6-candidate':'https://github.com/libffi/libffi/releases/download/v3.4.6/libffi-3.4.6.tar.gz',
 'lerc-4.0.0-candidate':'https://codeload.github.com/Esri/lerc/tar.gz/refs/tags/v4.0.0',
 'tesseract-ub-5.4.0.20240606':'https://codeload.github.com/UB-Mannheim/tesseract/tar.gz/refs/tags/v5.4.0.20240606',
 'leptonica-1.84.1':'https://codeload.github.com/DanBloomberg/leptonica/tar.gz/refs/tags/1.84.1',
 'jbigkit-2.1':'https://www.cl.cam.ac.uk/~mgk25/jbigkit/download/jbigkit-2.1.tar.gz',
 'glib-2.80.2':'https://download.gnome.org/sources/glib/2.80/glib-2.80.2.tar.xz',
 'pango-1.52.2':'https://download.gnome.org/sources/pango/1.52/pango-1.52.2.tar.xz',
 'cairo-1.18.0':'https://cairographics.org/releases/cairo-1.18.0.tar.xz',
 'fribidi-1.0.14':'https://codeload.github.com/fribidi/fribidi/tar.gz/refs/tags/v1.0.14',
 'libiconv-1.17':'https://ftp.gnu.org/gnu/libiconv/libiconv-1.17.tar.gz',
 'gettext-0.22.5':'https://ftp.gnu.org/gnu/gettext/gettext-0.22.5.tar.xz',
 'mesa-11.2.2':'https://archive.mesa3d.org/older-versions/11.x/11.2.2/mesa-11.2.2.tar.xz',
}

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def collect(destination,only=None):
    destination=destination.resolve();destination.mkdir(parents=True,exist_ok=True)
    session=requests.Session();session.trust_env=False;session.headers.update({'User-Agent':'DragonLens-Compliance-Preparation','Accept-Encoding':'identity'})
    index=ROOT/'licenses/native-source-manifest.json'
    records=json.loads(index.read_text()) if index.exists() else []
    sources=dict(SOURCES)
    if only=='msys2':
        response=session.get('https://api.github.com/repos/msys2/MINGW-packages/commits',params={'until':'2024-06-07T23:59:59Z','per_page':1},timeout=(5,25))
        response.raise_for_status();commit=response.json()[0]['sha']
        sources={'msys2-recipes-'+commit:'https://codeload.github.com/msys2/MINGW-packages/tar.gz/'+commit}
    elif only:sources={key:value for key,value in sources.items() if key in only.split(',')}
    for component,url in sources.items():
        suffix='.tar.xz' if '.tar.xz' in url else '.tar.gz';path=destination/(component+suffix)
        if not path.exists():
            started=time.monotonic();temporary=path.with_suffix(path.suffix+'.part');total=0
            try:
                with session.get(url,stream=True,timeout=(5,25)) as response:
                    response.raise_for_status()
                    if not response.url.startswith('https://'):raise RuntimeError('Insecure source redirect')
                    with temporary.open('xb') as out:
                        for block in response.iter_content(1024**2):
                            total+=len(block)
                            if total>256*1024**2 or time.monotonic()-started>600:raise RuntimeError('Download bound exceeded')
                            out.write(block)
                temporary.rename(path)
            except Exception as error:
                print(json.dumps(dict(component=component,error=type(error).__name__,status=getattr(getattr(error,'response',None),'status_code',None))),flush=True)
                continue
        previous=next((item for item in records if item['component']==component and item['source_url']==url),None)
        if previous and sha(path)!=previous['sha256']:raise RuntimeError('Previously reviewed source archive changed: '+component)
        notices=ROOT/'licenses/upstream'/component;notices.mkdir(parents=True,exist_ok=True);count=0
        with tarfile.open(path,'r:*') as archive:
            tops={PurePosixPath(member.name).parts[0] for member in archive.getmembers() if member.name and member.isfile()}
            strip_top=len(tops)==1 and all('/' in member.name for member in archive.getmembers() if member.isfile())
            for item in archive:
                if not item.isfile():continue
                parts=PurePosixPath(item.name).parts
                if item.name.startswith('/') or '..' in parts or ':' in item.name or '\\' in item.name:raise RuntimeError('Unsafe source member')
                relative=PurePosixPath(*parts[1:]) if strip_top else PurePosixPath(*parts);lower=relative.name.lower()
                selected=('LICENSES' in relative.parts or re.search(r'(?:^|[-_.])licen[sc]es?(?:[-_.]|$)',lower) or lower in ('ftl.txt','gplv2.txt','ofl.txt') or lower.startswith(('copying','copyright','notice','authors','credits')) or (component=='jbigkit-2.1' and relative.name in ('jbig.c','jbig.h','jbig85.c','jbig85.h','Makefile','README','INSTALL')))
                if component.startswith('msys2-recipes-'):
                    selected=relative.parts[0] in ('mingw-w64-jbigkit','mingw-w64-tesseract-ocr','mingw-w64-leptonica','mingw-w64-fribidi','mingw-w64-libdatrie','mingw-w64-libthai','mingw-w64-gcc','mingw-w64-crt','mingw-w64-headers','mingw-w64-winpthreads','mingw-w64-libffi','mingw-w64-libsystre','mingw-w64-pcre2','mingw-w64-libb2','mingw-w64-libdeflate','mingw-w64-libtiff','mingw-w64-libjpeg-turbo','mingw-w64-lerc','mingw-w64-brotli')
                    if lower.endswith(('.tar','.gz','.xz','.zst','.bz2','.zip','.7z')):selected=False
                if not selected:continue
                if item.size>8*1024**2:raise RuntimeError('Notice too large')
                target=notices/str(relative);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(archive.extractfile(item).read());count+=1
        record=dict(component=component,source_url=url,archive=path.name,bytes=path.stat().st_size,sha256=sha(path),checksum_basis='Locally computed from upstream HTTPS; not an independently signed release checksum',notices=count,vendor_correspondence='Requires exact vendor patch/configuration comparison')
        records=[r for r in records if r['component']!=component]+[record]
        index.write_text(json.dumps(records,indent=2),encoding='utf-8');print(json.dumps(record),flush=True)
        time.sleep(1)
    session.close()
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--destination',type=Path,required=True);parser.add_argument('--only');args=parser.parse_args();collect(args.destination,args.only)
