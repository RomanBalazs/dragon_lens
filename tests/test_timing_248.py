"""Independent one/two-region clock checks, complementing three-region246."""
import pytest
from dragonlens.streamer import SubtitleQueue


@pytest.mark.parametrize('regions',[1,2])
@pytest.mark.parametrize('latency',[0,500,2000,5000])
def test_capture_interval_shift_and_clear_without_double_delay(regions,latency):
    now=[0.];queue=SubtitleQueue(lambda:now[0]);start=.1017;end=.6017
    for region in range(regions):
        queue.submit_event(str(region),dict(event_id=1,capture_ts=start,end_ts=end,
            epoch=1,routing_generation=1,translation='owned fixture'),latency)
    first={};clear={}
    for tick in range(round((end+latency/1000+.02)/.005)+1):
        now[0]=tick*.005;queue.drain(latency)
        for region in range(regions):
            key=str(region)
            if queue.visible.get(key,{}).get('translation'):first.setdefault(key,now[0])
            elif key in first:clear.setdefault(key,now[0])
    assert len(first)==len(clear)==regions
    for key in first:
        assert first[key]==pytest.approx(start+latency/1000+.0033,abs=1e-8)
        assert clear[key]==pytest.approx(end+latency/1000+.0033,abs=1e-8)
    assert queue.expired==0 and queue.timeline_drops==0
