"""Reviewed OBS geometry invalidation, with no OBS connection or HTTP."""
from copy import deepcopy
import pytest
from test_compact_ui import make_window
from test_streamer_246 import qt,region,dispose


@pytest.mark.parametrize('change',['resize','roi','mode','hwnd'])
def test_reviewed_geometry_change_clears_and_latches_until_new_plan(manager,qt,monkeypatch,change):
    window=make_window(manager)
    try:
        config=manager.get();config['ui']['mode']='streamer'
        config['streamer']['target_latency_ms']=0
        config['selected_window']='owned'
        config['window_sources']={'owned':dict(title='owned',process='test.exe',hwnd=1,pid=1,
            regions=[dict(id='1',active=True,x=.1,y=.7,w=.8,h=.2)])}
        manager.update(config)
        state=window.runtime.snapshot();state.update(running=True,epoch=1,window_rect=(10,20,640,480),regions={'r':region(stamp=0.)})
        monkeypatch.setattr(window.output,'open_on_source',lambda *a:None)
        window.obs_geometry_confirmed(dict(source_size=(640,480)))
        window.update_streamer(state,config)
        assert window.output.items and not window.stream_geometry_warning
        changed=deepcopy(config)
        if change=='resize':state['window_rect']=(10,20,800,600)
        if change=='roi':changed['window_sources']['owned']['regions'][0]['x']=.15
        if change=='mode':changed['streamer']['output_size']='1080p'
        if change=='hwnd':
            original=int(window.output.winId())
            monkeypatch.setattr(window.output,'winId',lambda:original+1)
        window.update_streamer(state,changed)
        assert window.stream_geometry_warning and not window.output.items
        assert not window.stream_queue.events
        # Reverting geometry alone never silently accepts an old OBS plan.
        window.update_streamer(state,config)
        assert window.stream_geometry_warning and not window.output.items
        manager.update(changed)
        window.obs_geometry_confirmed(dict(source_size=state['window_rect'][2:]))
        window.update_streamer(state,changed)
        assert not window.stream_geometry_warning and window.output.items
    finally:dispose(window)


def test_source_move_preserves_mapping_and_latency_change_keeps_geometry(manager,qt,monkeypatch):
    window=make_window(manager)
    try:
        config=manager.get();config['ui']['mode']='streamer';config['streamer']['target_latency_ms']=0
        manager.update(config)
        monkeypatch.setattr(window.output,'open_on_source',lambda *a:None)
        state=window.runtime.snapshot();state.update(running=True,epoch=1,window_rect=(-900,40,640,480),regions={'r':region(stamp=0.)})
        window.obs_geometry_confirmed(dict(source_size=(640,480)))
        window.update_streamer(state,config)
        signature=window.obs_geometry
        state['window_rect']=(120,80,640,480)
        window.update_streamer(state,config)
        assert window.output.items and not window.stream_geometry_warning
        config['streamer']['target_latency_ms']=2000
        assert window.geometry_signature((640,480),config)==signature
        # L changes are handled by the existing delay warning/route tests;
        # they do not change the physical raster-to-OBS coordinate mapping.
    finally:dispose(window)
