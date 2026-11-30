"""Portable data beside the executable; source tools may override their checkout root."""
from pathlib import Path
import os
import sys

PROJECT = Path(__file__).resolve().parent.parent
ASSETS = Path(getattr(sys, '_MEIPASS', PROJECT)) / 'dragonlens' / 'assets'
LOCALES = Path(getattr(sys, '_MEIPASS', PROJECT)) / 'dragonlens' / 'locales'


def app_home():
    if getattr(sys,'frozen',False): return Path(sys.executable).resolve().parent
    explicit = os.environ.get('DRAGONLENS_ROOT') or os.environ.get('DRAGONLENS_HOME')
    return Path(explicit).resolve() if explicit else PROJECT


def prepare_paths(home=None):
    root = Path(home) if home else app_home()
    for name in ('user_data', 'logs', '.runtime/temp', '.runtime/cache'):
        (root/name).mkdir(parents=True, exist_ok=True)
    os.environ['TEMP'] = os.environ['TMP'] = str(root/'.runtime/temp')
    os.environ['XDG_CACHE_HOME'] = str(root/'.runtime/cache')
    import tempfile
    tempfile.tempdir = str(root/'.runtime/temp')
    return root
