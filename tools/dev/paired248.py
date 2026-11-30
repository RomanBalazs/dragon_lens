"""Preserved247 corpus wrappers; pin baseline/current,redirect evidence only."""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.8'
sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
kind,label=sys.argv[1:3]
if label.startswith('baseline'):sys.path.insert(0,str(QA/'baseline-src'))
import dragonlens
source=Path(__file__).with_name('paired247.py');code=source.read_text(encoding='utf-8').replace('2.4.7','2.4.8')
# The archival245 raw source is intentionally retained; actual baseline/final
# native background results are used for the raw lifecycle replay.
code=code.replace("'.tools/native-verification/2.4.8/native-background-samples.json'","'.tools/native-verification/2.4.5/native-background-samples.json'")
sys.argv=[str(source),kind,label]
exec(compile(code,str(source),'exec'),{'__name__':'__main__','__file__':str(source)})
