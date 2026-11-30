"""Stage distributor-controlled source attachments; never upload or publish."""
from pathlib import Path
import argparse,hashlib,json,sys,zipfile
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
def create(archives,output):
    from dragonlens.version import VERSION
    output.mkdir(parents=True,exist_ok=True);records=[]
    for name in ('qt-source-manifest.json','native-source-manifest.json','python-source-manifest.json','rust-source-manifest.json','msys-source-manifest.json','remediation-source-manifest.json','ocr-source-inputs.json'):
        for item in json.loads((ROOT/'licenses'/name).read_text()):
            if item.get('status') in (404,'BLOCKED'):continue
            if item.get('notice') and not item.get('archive'):continue
            filename=item.get('archive');expected=item.get('sha256')
            if not filename or not expected:raise ValueError('Incomplete source manifest')
            if Path(filename).name!=filename:raise ValueError('Unsafe source artifact name')
            path=archives/filename
            with path.open('rb') as source:actual=hashlib.file_digest(source,'sha256').hexdigest()
            if actual!=expected:raise ValueError('Source artifact checksum mismatch: '+filename)
            records.append(dict(file=filename,sha256=actual,bytes=path.stat().st_size,manifest=name))
    unique={item['file']:item for item in records}
    target=output/('DragonLens-'+VERSION+'-ThirdPartySources-CANDIDATE.zip')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_STORED,allowZip64=True) as archive:
        for item in sorted(unique.values(),key=lambda r:r['file']):archive.write(archives/item['file'],'DragonLens-ThirdPartySources/archives/'+item['file'])
        for file in sorted((ROOT/'licenses').rglob('*')):
            if file.is_file():archive.write(file,'DragonLens-ThirdPartySources/licenses/'+file.relative_to(ROOT/'licenses').as_posix())
        for name in ('SOURCES.md','THIRD_PARTY_NOTICES.md','BUILDING.md','LICENSE'):
            archive.write(ROOT/name,'DragonLens-ThirdPartySources/'+name)
        for name in ('build_ocr_sources.py','prepare_ocr_bundle.py','build_policy.py'):
            archive.write(ROOT/'scripts'/name,'DragonLens-ThirdPartySources/scripts/'+name)
        archive.writestr('DragonLens-ThirdPartySources/source-index.json',json.dumps(dict(status='INCOMPLETE CANDIDATE: see licenses/COMPLIANCE.md; do not publish binaries while listed blockers remain',archives=list(unique.values())),indent=2))
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:raise ValueError('Source attachment CRC failure')
    print(json.dumps(dict(archive=target.name,source_artifacts=len(unique),bytes=target.stat().st_size,sha256=hashlib.file_digest(target.open('rb'),'sha256').hexdigest())))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--archives',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();create(args.archives.resolve(),args.output.resolve())
