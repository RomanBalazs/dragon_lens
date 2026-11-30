"""Preserve the actual working2.4.9 rev3 before the narrowly scoped cover hotfix."""
from pathlib import Path
import hashlib,shutil,json
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.5.0';QA.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
root_sha=sha(ROOT/'DragonLens.exe');assert root_sha==sha(ROOT/'release/DragonLens-Desktop/DragonLens.exe')
rollback=ROOT/'.tools/previous-releases/2.4.9-rev3-before-2.5.0'
assert not rollback.exists(),'Inspect existing rollback instead of overwriting it'
rollback.mkdir();shutil.copytree(ROOT/'release/DragonLens-Desktop',rollback/'DragonLens-Desktop')
for name in ('DragonLens-Desktop-Windows-x64.zip','SHA256SUMS.txt'):shutil.copy2(ROOT/'release'/name,rollback/name)
shutil.copy2(ROOT/'CLAUDE_ATADASI_NAPLO_2.4.9.log',rollback/'CLAUDE_ATADASI_NAPLO_2.4.9.log')
for name in ('dragonlens','tests','scripts'):shutil.copytree(ROOT/name,QA/'baseline-src'/name,ignore=shutil.ignore_patterns('__pycache__'))
shutil.copy2(ROOT/'README.md',QA/'baseline-src/README.md')
private=QA/'private-user-data';private.mkdir()
for p in (ROOT/'user_data').glob('*'):
    if p.is_file() and p.suffix in ('.json','.txt'):shutil.copy2(p,private/p.name)
old=json.loads((ROOT/'.tools/native-verification/2.4.9-rev3/package-verification.json').read_text(encoding='utf-8'))
result=dict(version='2.4.9 rev3',exe_sha256=root_sha,zip_sha256=sha(ROOT/'release/DragonLens-Desktop-Windows-x64.zip'),baseline_tests=old['full_tests'],settings_sha256=sha(ROOT/'user_data/settings.json'),rollback=str(rollback.relative_to(ROOT)),source_sha256={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'dragonlens').glob('*.py')})
(QA/'baseline.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result|{'source_sha256':'saved in baseline.json'},indent=2))
