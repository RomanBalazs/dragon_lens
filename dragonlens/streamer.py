"""Latest-only region deadlines, using the capture clock shared by the pipeline."""
from collections import deque
from copy import deepcopy
import math
import time
from .clock import now as timestamp


class SubtitleQueue:
    def __init__(self, clock=timestamp):
        self.clock=clock
        self.pending={}
        self.visible={}
        self.seen={}
        self.samples=deque(maxlen=120)
        self.late_ms=0
        self.processing_ms=None
        self.events={};self.expired=0;self.timeline_drops=0;self.expired_tokens={};self.context={};self.stale=0

    def reset(self):
        self.pending.clear(); self.visible.clear(); self.seen.clear(); self.samples.clear(); self.late_ms=0; self.processing_ms=None
        self.events.clear();self.expired=0;self.timeline_drops=0;self.expired_tokens.clear();self.context.clear();self.stale=0

    def retain(self, keys):
        keys=set(keys)
        for box in (self.pending,self.visible,self.seen,self.events,self.context):
            for key in list(box):
                if key not in keys: box.pop(key,None)

    def submit(self, key, token, captured, payload, latency_ms):
        if self.seen.get(key)==token: return False
        self.seen[key]=token
        # Invalidate an older pending caption even while the new one is processing.
        self.pending.pop(key,None)
        if captured is None or not math.isfinite(captured): return False
        now=self.clock()
        if payload.get('translation'):
            self.processing_ms=max(0.,(now-captured)*1000)
            measured=payload.get('processing_ms')
            self.samples.append(measured if isinstance(measured,(int,float)) and not isinstance(measured,bool) and math.isfinite(measured) and measured>=0 else self.processing_ms)
            self.late_ms=max(0,math.ceil(self.processing_ms-latency_ms))
        self.pending[key]=(captured,deepcopy(payload))
        return True

    def drain(self, latency_ms):
        now=self.clock(); changed=False
        self.late_ms=max(0,math.ceil(self.processing_ms-latency_ms)) if self.processing_ms is not None else 0
        for key,(captured,payload) in list(self.pending.items()):
            if now>=captured+latency_ms/1000:
                self.visible[key]=payload
                self.pending.pop(key); changed=True
        position=now-latency_ms/1000+1e-9 # Exact decimal deadlines can subtract one binary ULP early.
        for key,events in self.events.items():
            # Choose by source interval, never response arrival order. A delayed
            # clear event supersedes the prior translation at the same deadline.
            eligible=[item for item in events if item['capture_ts']<=position]
            current=max(eligible,key=lambda item:(item['capture_ts'],item['event_id'])) if eligible else None
            if current and current.get('end_ts') is not None and position>=current['end_ts']:current=None
            payload=deepcopy(current) if current else {'translation':''}
            if self.visible.get(key)!=payload:self.visible[key]=payload;changed=True
        return changed

    def submit_event(self,key,event,latency_ms):
        """Bounded useful intervals, unlike the legacy latest-pending interface."""
        payload=deepcopy(event);captured=payload.get('capture_ts')
        if captured is None or not math.isfinite(captured):return False
        context=(payload.get('epoch',0),payload.get('routing_generation',0))
        previous=self.context.get(key)
        if previous and context!=previous:
            if context<previous:self.stale+=1;return False
            self.events.pop(key,None);self.visible.pop(key,None)
        self.context[key]=context;events=self.events.setdefault(key,deque())
        existing=next((item for item in events if item['event_id']==payload['event_id']),None)
        if payload.get('translation') and payload.get('end_ts') is not None and self.clock()>=payload['end_ts']+latency_ms/1000:
            if existing is None or existing.get('_ready_translation')!=hash(payload['translation']):
                token=(key,payload['event_id'],hash(payload['translation']))
                if token not in self.expired_tokens:
                    self.expired_tokens[token]=True;self.expired+=1
                    if len(self.expired_tokens)>256:self.expired_tokens.pop(next(iter(self.expired_tokens)))
            payload['translation']=''
        elif payload.get('translation'):payload['_ready_translation']=hash(payload['translation'])
        if existing is not None:
            if existing==payload:return False
            was_ready=bool(existing.get('translation'));existing.update(payload)
        else:
            was_ready=False;events.append(payload)
            ordered=sorted(events,key=lambda item:(item['capture_ts'],item['event_id']))
            events.clear();events.extend(ordered)
            if len(events)>64:events.popleft();self.timeline_drops+=1
        if payload.get('translation') and not was_ready:
            measured=payload.get('processing_ms',max(0,(self.clock()-captured)*1000))
            self.samples.append(measured);self.processing_ms=measured
            self.late_ms=max(0,math.ceil((self.clock()-captured)*1000-latency_ms))
        return True

    @property
    def processing_p95_ms(self):
        if not self.samples: return None
        values=sorted(self.samples)
        return values[math.ceil(.95*len(values))-1]

    def ready_to_prepare(self,latency_ms):
        position=self.clock()-latency_ms/1000;result=[]
        for events in self.events.values():
            ready=[e for e in events if e.get('translation') and (e.get('end_ts') is None or e['end_ts']>position)]
            current=[e for e in ready if e['capture_ts']<=position]
            future=[e for e in ready if e['capture_ts']>position]
            if current:result.append(max(current,key=lambda e:(e['capture_ts'],e['event_id'])))
            if future:result.append(min(future,key=lambda e:(e['capture_ts'],e['event_id'])))
        return result

    @property
    def recommendation_ms(self):
        p95=self.processing_p95_ms
        return math.ceil(p95+300) if p95 is not None else None


def render_delay_parts(latency_ms):
    """OBS Render Delay supports 0..500 ms per filter, unlike async delay."""
    whole,remainder=divmod(int(latency_ms),500)
    return [500]*whole+([remainder] if remainder else [])


def raster_mapping(source_size,canvas_size):
    """Physical source pixels -> aspect-preserving raster (scale, pad x/y)."""
    w,h=source_size;cw,ch=canvas_size
    if min(w,h,cw,ch)<=0:raise ValueError('Nonpositive source/raster size')
    scale=min(cw/w,ch/h)
    return scale,(cw-w*scale)/2,(ch-h*scale)/2

def rebase_event(event,current_bounds):
    """Historical physical source ROI follows the current source canvas origin."""
    source=event.get('source_bounds');rect=event.get('rect')
    if not source or not rect or not current_bounds:return dict(event)
    x,y,w,h=source;cx,cy,cw,ch=current_bounds
    if min(w,h,cw,ch)<=0:return dict(event)
    rx,ry,rw,rh=rect
    return dict(event,rect=(cx+(rx-x)*cw/w,cy+(ry-y)*ch/h,rw*cw/w,rh*ch/h),source_bounds=current_bounds)
