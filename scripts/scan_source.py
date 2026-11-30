"""Offline scan of public source, with exact reviewed false positives only."""
from pathlib import Path
import hashlib,json,os,subprocess,sys
ROOT=Path(__file__).resolve().parent.parent
EXCLUDE=r'^(?:\.[\\/])?(?:\.git|\.venv|\.tools|\.runtime|\.pytest_cache|build|dist|release|logs|user_data)(?:[\\/]|$)|(?:^|[\\/])__pycache__(?:[\\/]|$)'
def main():
    reviewed_path=ROOT/'.security-reviewed-findings.json'
    reviewed=json.loads(reviewed_path.read_text(encoding='utf-8')) if reviewed_path.is_file() else []
    allowed={(r.get('path') or ''.join(r['path_chunks']),r['type'],''.join(r['line_sha256_chunks']),''.join(r['candidate_hash_chunks'])) for r in reviewed}
    result=subprocess.run([sys.executable,'-m','detect_secrets','scan','--no-verify','--all-files','--exclude-files',EXCLUDE,'.'],cwd=ROOT,capture_output=True,text=True)
    if result.returncode:print('Secret scanner failed; review locally.');return 2
    data=json.loads(result.stdout);unreviewed=[];count=0
    for filename,items in data['results'].items():
        path=Path(filename);relative=path.as_posix();lines=(ROOT/path).read_text(encoding='utf-8').splitlines()
        for item in items:
            number=item['line_number'];line_hash=hashlib.sha256(lines[number-1].encode('utf-8')).hexdigest();count+=1
            if (relative,item['type'],line_hash,item['hashed_secret']) not in allowed:unreviewed.append(dict(path=relative,line=number,category=item['type']))
    print(json.dumps(dict(offline=True,candidates=count,unreviewed=unreviewed)))
    return 1 if unreviewed else 0
if __name__=='__main__':raise SystemExit(main())
