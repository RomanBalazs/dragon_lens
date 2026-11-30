import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from dragonlens.settings import Settings

@pytest.fixture(autouse=True)
def offline_boundaries(monkeypatch):
    """Tests must not consult real credentials or call any live HTTP endpoint."""
    import requests
    from dragonlens import credentials
    original=credentials.read_key
    monkeypatch.setattr(credentials,'_api',lambda:pytest.fail('Real Credential Manager forbidden in offline tests'))
    for module_name,module in list(sys.modules.items()):
        if module_name.startswith('dragonlens.') and getattr(module,'read_key',None) is original:
            monkeypatch.setattr(module,'read_key',lambda *args,**kw:'')
    monkeypatch.setattr(requests.sessions.Session,'request',lambda *a,**kw:pytest.fail('Live HTTP forbidden in offline tests'))


def pytest_configure(config):
    config.addinivalue_line('markers','native_timing: native runtime scheduler integration; wall-clock waits are intentional')
    import os
    root=Path(__file__).resolve().parent.parent
    os.environ['PYTHONPATH']=os.pathsep.join([str(root/'tests/offline_site'),str(root)])


@pytest.fixture
def manager(tmp_path):
    return Settings(tmp_path)
