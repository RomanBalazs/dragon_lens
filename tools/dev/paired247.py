"""Run preserved offline fixtures against pinned 2.4.6/current modules.

Changes only artifact destinations/import selection and resource measurement.
No real provider or OBS client is invoked by these fixtures.
"""
from pathlib import Path
import sys, json, hashlib, time, ctypes
ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / '.tools/native-verification/2.4.7'
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
kind, label = sys.argv[1:3]
if label.startswith('baseline'):
    sys.path.insert(0, str(QA / 'baseline-src'))
import dragonlens
scripts = {'latency': 'benchmark_pipeline244.py', 'stability': 'replay_stability245.py',
           'background': 'probe_background245.py', 'streamer': 'replay_streamer246.py'}
source = Path(__file__).with_name(scripts[kind])
code = source.read_text(encoding='utf-8')
for version in ('2.4.4', '2.4.5', '2.4.6'):
    code = code.replace("ROOT/'.tools/native-verification/" + version + "'", "ROOT/'.tools/native-verification/2.4.7'")
# Each own source background run has distinct raw frames/results.
if kind == 'background':
    code = code.replace('from dragonlens.ocr import WindowsOCR', 'from dragonlens.ocr import AutoOCR as WindowsOCR')
    code = code.replace("'native-background-samples.json'", repr(label + '-background.json'))
    code = code.replace("back+'-raw-'", repr(label + '-') + "+back+'-raw-'")
if kind == 'stability':
    original = ROOT / '.tools/native-verification/2.4.5/native-background-samples.json'
    target = QA / 'native-background-samples.json'
    if not target.exists(): target.write_bytes(original.read_bytes())
    if 'raw' in label:
        # Replay that version's actual newly captured OCR, never reuse baseline
        # OCR as evidence that a preprocessing change improved recognition.
        raw_file='baseline-auto-background.json' if label.startswith('baseline') else 'final-background.json'
        code=code.replace("OUT/'native-background-samples.json'", "OUT/"+repr(raw_file))
sys.argv = [str(source), label]
started = time.perf_counter()
method = dict(script=source.name, sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
              module_root=str(Path(dragonlens.__file__).parent),
              adaptation='artifact paths, pinned import, external resource counters only',
              real_network_calls=0, obs_calls=0)
(QA / (label+'-'+kind+'-method.json')).write_text(json.dumps(method, indent=2), encoding='utf-8')
try:
    exec(compile(code, str(source), 'exec'), {'__name__': '__main__', '__file__': str(source)})
finally:
    from ctypes import wintypes as W
    class Memory(ctypes.Structure):
        _fields_=[('cb',W.DWORD),('faults',W.DWORD)]+[(n,ctypes.c_size_t) for n in
          ('peak_working_set','working_set','peak_paged','paged','peak_nonpaged','nonpaged','pagefile','peak_pagefile')]
    m=Memory();m.cb=ctypes.sizeof(m)
    kernel=ctypes.WinDLL('kernel32');kernel.GetCurrentProcess.restype=W.HANDLE
    ps=ctypes.WinDLL('psapi');ps.GetProcessMemoryInfo.argtypes=[W.HANDLE,ctypes.c_void_p,W.DWORD]
    assert ps.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(m),m.cb)
    (QA/(label+'-'+kind+'-resources.json')).write_text(json.dumps(dict(
        wall_sec=time.perf_counter()-started,cpu_sec=time.process_time(),
        peak_working_set_bytes=m.peak_working_set,working_set_bytes=m.working_set),indent=2),encoding='utf-8')
