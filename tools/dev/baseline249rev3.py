"""Archive the actual revision2 candidate and source before presentation changes."""
from pathlib import Path
import sys,json,shutil,hashlib,os,re
from PIL import Image
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.9-rev3';QA.mkdir(exist_ok=True)
archive=ROOT/'.tools/previous-releases/2.4.9-rev2-before-rev3'
expected=os.environ.get('DRAGONLENS_EXPECTED_PREVIOUS_SHA256','')
assert re.fullmatch('[a-f0-9]{64}',expected),'Supply the independently reviewed previous EXE digest in DRAGONLENS_EXPECTED_PREVIOUS_SHA256'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(ROOT/'DragonLens.exe')==sha(ROOT/'release/DragonLens-Desktop/DragonLens.exe')==expected
assert not archive.exists(),'Archive already exists: inspect rather than overwrite'
archive.mkdir();shutil.copytree(ROOT/'release/DragonLens-Desktop',archive/'DragonLens-Desktop')
for name in ('DragonLens-Desktop-Windows-x64.zip','SHA256SUMS.txt'):
    shutil.copy2(ROOT/'release'/name,archive/name)
shutil.copy2(ROOT/'CLAUDE_ATADASI_NAPLO_2.4.9.log',archive/'CLAUDE_ATADASI_NAPLO_2.4.9.log')
for name in ('dragonlens','tests','scripts'):
    shutil.copytree(ROOT/name,QA/'baseline-src'/name,ignore=shutil.ignore_patterns('__pycache__'))
shutil.copy2(ROOT/'README.md',QA/'baseline-src/README.md')
shutil.copy2(ROOT/'.tools/native-verification/2.4.9/pytest.txt',QA/'baseline-pytest.txt')
icon=ROOT/'dragonlens/assets/dragonlens.ico'
ico=Image.open(icon)
data=dict(baseline_exe_sha256=expected,baseline_tests=501,settings_sha256=sha(ROOT/'user_data/settings.json'),
    rollback=str(archive.relative_to(ROOT)),approved_ico_sizes=sorted(ico.ico.sizes()),
    source_sha256={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'dragonlens').rglob('*.py')})
(QA/'baseline.json').write_text(json.dumps(data,indent=2),encoding='utf-8');print(json.dumps(data|{'source_sha256':'saved in baseline.json'},indent=2))
