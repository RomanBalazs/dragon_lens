"""Run the common value-free, offline public-source scanner."""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).resolve().parents[2]/'scripts/scan_source.py'),run_name='__main__')
