"""Package an explicitly reviewed source-built OCR runtime, without the VC CRT."""
from pathlib import Path
import argparse,hashlib,json,os,sys,zipfile
ROOT=Path(os.environ.get('DRAGONLENS_ROOT',Path(__file__).resolve().parent.parent)).resolve()
sys.path.insert(0,str(ROOT))
from scripts.build_policy import external_microsoft_runtime
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--build-record',type=Path,required=True);args=parser.parse_args()
    source=args.source.resolve()
    record=json.loads(args.build_record.read_text(encoding='utf-8'))
    if record.get('status')!='SOURCE_BUILD_VERIFIED':raise SystemExit('A verified source-build record is required; see BUILDING.md.')
    if not (source/'tesseract.exe').is_file() or not (source/'tessdata/eng.traineddata').is_file():raise SystemExit('The reviewed source-built runtime or English model is missing.')
    files=[source/'tesseract.exe',*sorted(source.glob('*.dll')),*sorted((source/'tessdata').glob('*.traineddata'))]
    if any(external_microsoft_runtime(p.name) for p in files):raise SystemExit('Do not bundle the external Microsoft runtime prerequisite.')
    target=ROOT/'.tools/ocr-runtime.zip';target.parent.mkdir(exist_ok=True)
    for p in files:
        if p.is_symlink() or p.stat().st_file_attributes&0x400:raise SystemExit('Reparse points are not accepted')
    manifest={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    if manifest!=record['files']:raise SystemExit('Runtime bytes differ from the verified build record.')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
        for p in files:archive.write(p,p.relative_to(source).as_posix())
    (ROOT/'.tools/ocr-input-sha256.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    public=dict(schema=1,zip_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                files=[dict(path=k,sha256=v) for k,v in sorted(manifest.items())],
                build_record=record,vc_runtime='External Microsoft prerequisite; no copies bundled')
    (ROOT/'licenses/ocr-source-build-manifest.json').write_text(json.dumps(public,indent=2),encoding='utf-8')
    print('OCR archive assembled from',len(files),'local files. Review DLL-specific licenses/source obligations before redistribution.')
if __name__=='__main__':main()
