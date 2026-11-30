"""Reviewed geometry recovery and the independent5ms publication path."""
from copy import deepcopy
import pytest
from test_compact_ui import make_window
from test_streamer_246 import qt,dispose,region

def setup(window,manager,monkeypatch,latency=0):
    c=manager.get();c['ui']['mode']='streamer';c['streamer']['target_latency_ms']=latency
    c['selected_window']='owned';c['window_sources']={'owned':dict(title='owned',process='fixture.exe',hwnd=1,pid=1,regions=[dict(id='1',active=True,x=.1,y=.7,w=.4,h=.2),dict(id='2',active=True,x=.5,y=.7,w=.4,h=.2)])}
    manager.update(c);window.sync_route(c)
    now=[0.];window.stream_queue.clock=lambda:now[0]
    monkeypatch.setattr(window.output,'open_on_source',lambda *a:None)
    state=window.runtime.snapshot();state.update(running=True,epoch=1,window_rect=(10,20,640,480),regions={'r':region(stamp=0.)})
    window.obs_geometry_confirmed(dict(source_size=(640,480)))
    return c,state,now

def test_initial_unknown_size_does_not_permanently_invalidate_unchanged_review(manager,qt,monkeypatch):
    w=make_window(manager)
    try:
        c,state,now=setup(w,manager,monkeypatch);state['window_rect']=None
        w.update_streamer(state,c);assert not w.output.items
        state['window_rect']=(10,20,640,480);w.update_streamer(state,c)
        assert not w.stream_geometry_warning and w.output.items
    finally:dispose(w)

def test_region_storage_order_is_not_a_geometry_change(manager,qt,monkeypatch):
    w=make_window(manager)
    try:
        c,state,now=setup(w,manager,monkeypatch);c['window_sources']['owned']['regions'].reverse()
        w.update_streamer(state,c)
        assert not w.stream_geometry_warning and w.output.items
    finally:dispose(w)

def test_fast_flush_cannot_publish_pending_caption_after_real_resize(manager,qt,monkeypatch):
    w=make_window(manager)
    try:
        c,state,now=setup(w,manager,monkeypatch,2000);w.update_streamer(state,c)
        assert not any(v.get('translation') for v in w.output.items.values())
        state['window_rect']=(10,20,800,600);now[0]=2.
        w.flush_output()
        assert not any(v.get('translation') for v in w.output.items.values())
        assert w.stream_geometry_warning and not w.stream_queue.events
    finally:dispose(w)

def test_real_change_during_unknown_size_still_requires_review(manager,qt,monkeypatch):
    w=make_window(manager)
    try:
        c,state,now=setup(w,manager,monkeypatch);state['window_rect']=None
        c['window_sources']['owned']['regions'][0]['x']=.15
        w.update_streamer(state,c);state['window_rect']=(10,20,640,480);w.update_streamer(state,c)
        assert w.stream_geometry_warning and not w.output.items
    finally:dispose(w)
