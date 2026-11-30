"""Owned frozen fixture for installer tests, never packaged in the user build."""
from pathlib import Path
import json,os,sys,time
from dragonlens.update_install import Mutex
from dragonlens.update_package import atomic_json,sha
home=Path(sys.executable).resolve().parent
if len(sys.argv)==4 and sys.argv[1]=='--update-health':
    path=Path(sys.argv[2]);plan=json.loads(path.read_text(encoding='utf-8'))
    if os.environ.get('DRAGONLENS_FIXTURE_HEALTH_FAIL')=='1':raise SystemExit(1)
    if os.environ.get('DRAGONLENS_FIXTURE_HEALTH_PAUSE')=='1':
        atomic_json(path.parent/'health-entered.json',dict(pid=os.getpid()));time.sleep(8)
    atomic_json(path.parent/'health.json',dict(nonce=sys.argv[3],version=plan['new_version'],manifest_sha256=sha(home/'application-manifest.json'),healthy=True))
else:
    with Mutex(home,'App'):time.sleep(3)
