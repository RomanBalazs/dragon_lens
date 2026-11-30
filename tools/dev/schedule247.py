"""Deterministic offline interval matrix; no claim of OBS timing."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dragonlens.streamer import SubtitleQueue,render_delay_parts
rows=[]
for latency in (0,500,2000,5000):
    for duration in (.25,.5,1.,1.5):
        now=[0.];queue=SubtitleQueue(lambda:now[0]);start=.1017;end=start+duration
        for region in range(3):
            queue.submit_event(str(region),dict(event_id=1,epoch=1,routing_generation=1,capture_ts=start,
                end_ts=end,translation='Saját szintetikus próba'),latency)
        first={};cleared={}
        for tick in range(int((end+latency/1000+.02)/.005)+1):
            now[0]=tick*.005;queue.drain(latency)
            for region in range(3):
                key=str(region);visible=bool(queue.visible.get(key,{}).get('translation'))
                if visible:first.setdefault(key,now[0])
                elif key in first:cleared.setdefault(key,now[0])
        onset=[(first[str(r)]-start-latency/1000)*1000 for r in range(3)]
        disappearance=[(cleared[str(r)]-end-latency/1000)*1000 for r in range(3)]
        assert all(-1e-6<=value<5.001 for value in onset+disappearance)
        parts=render_delay_parts(latency);assert sum(parts)==latency and all(0<part<=500 for part in parts)
        rows.append(dict(latency_ms=latency,duration_ms=duration*1000,regions=3,
            onset_late_ms=onset,end_late_ms=disappearance,game_delay_parts=parts,output_delay_parts=[]))
out=ROOT/'.tools/native-verification/2.4.7/fake-clock-scheduling.json'
out.write_text(json.dumps(dict(tick_ms=5,cases=rows,obs_verified=False),indent=2),encoding='utf-8')
print('16 cases,48 intervals: bounded5ms tick,game-only delay,0 real network/OBS calls')
