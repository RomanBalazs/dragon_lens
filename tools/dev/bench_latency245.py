"""Execute the unchanged 2.4.4 corpus; redirect artifacts only, no live HTTP."""
from pathlib import Path
import sys,hashlib,json
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));qa=ROOT/'.tools/native-verification/2.4.5'
label=sys.argv[1]
if label.startswith('baseline'):
    sys.path.insert(0,str(qa/'baseline-src'))
    import dragonlens.monitor_runtime # Pin all package imports to the preserved baseline.
source=ROOT/'tools/dev/benchmark_pipeline244.py';code=source.read_text(encoding='utf-8')
(qa/(label+'-method.json')).write_text(json.dumps({'original_script_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
    'changes':'artifact directory only','corpus':'unchanged 96 events, three regions, native WGC/Windows OCR, owned 200ms HTTP'},indent=2),encoding='utf-8')
code=code.replace("ROOT/'.tools/native-verification/2.4.4'","ROOT/'.tools/native-verification/2.4.5'")
exec(compile(code,str(source),'exec'),{'__name__':'__main__','__file__':str(source)})
