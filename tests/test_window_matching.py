from dragonlens.windows import Window,match_window
from dragonlens.settings import DEFAULTS
import copy


def window(title,process,hwnd=1): return Window(hwnd,title,process,123,(0,0,1280,720))


def test_profiles_runtime_process_and_title_detection():
    xbox=window('Xbox','ApplicationFrameHost.exe')
    ps=window('PS Remote Play','RemotePlay.exe',2)
    settings=window('Settings','ApplicationFrameHost.exe',3)
    assert match_window(DEFAULTS['profiles']['xbox'],[settings,ps,xbox])==xbox
    assert match_window(DEFAULTS['profiles']['playstation'],[settings,xbox,ps])==ps
    assert match_window(DEFAULTS['profiles']['other'],[settings,xbox,ps]) is None


def test_selected_window_reacquires_after_title_change():
    profile=copy.deepcopy(DEFAULTS['profiles']['other'])
    profile.update(window_title='old game title',window_process='RemotePlay.exe')
    restarted=window('new game title','RemotePlay.exe',99)
    assert match_window(profile,[window('other','other.exe'),restarted])==restarted


def test_missing_explicit_window_does_not_capture_another_application():
    profile=copy.deepcopy(DEFAULTS['profiles']['other']); profile.update(window_title='game',window_process='game.exe')
    assert match_window(profile,[window('not the game','unrelated.exe')]) is None
