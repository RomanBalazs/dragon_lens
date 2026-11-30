"""Run before frozen dependencies initialize; portable temp beside the executable."""
import os
import sys
root=os.path.dirname(sys.executable)
temporary=os.path.join(root,'.runtime','temp')
os.makedirs(temporary,exist_ok=True)
os.environ['TEMP']=os.environ['TMP']=temporary
os.environ['DRAGONLENS_HOME']=root
os.environ['XDG_CACHE_HOME']=os.path.join(root,'.runtime','cache')
