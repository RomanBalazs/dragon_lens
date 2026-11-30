# Portable build entry point. scripts/build.py supplies onedir options, helper,
# gates, licensing resources and manifests; this wrapper contains no host paths.
from pathlib import Path
import subprocess,sys
root=Path(SPEC).resolve().parent
subprocess.run([sys.executable,str(root/'scripts/build.py')],cwd=root,check=True)
raise SystemExit(0)
