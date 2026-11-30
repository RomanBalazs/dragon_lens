import os
import sys
from .build_info import DEV_BUILD

def dev_enabled():
    return bool(DEV_BUILD) if getattr(sys,'frozen',False) else os.environ.get('DRAGONLENS_DEV')=='1'
