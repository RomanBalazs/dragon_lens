"""DXGI monitor sampling with per-region stability and bounded latest-only mailboxes."""
from .clock import now as timestamp
from collections import deque,OrderedDict
import ctypes
import json
import logging
import queue
import threading
import time
import cv2
import numpy as np
from .dxgi import DesktopCapture
from .monitors import enumerate_monitors,pixel_rect
from .ocr import create_backend,crop_region
from .stabilizer import CaptionTracker,normalize,comparison_key,uncertain_variant
from .glossary import Glossary
from .translate import TranslationService
from .translation_router import TranslationRouter
from .window_capture import WindowCapture
from .windows import enumerate_windows,selected_window,client_rect
from .region_analysis import crop_hash,estimate_style,StyleStability,CaptionGeometry,glyph_pattern,glyph_threshold,representative_lines,unread_glyphs_present
from .ocr import OCRResult
from .google_public import Superseded
from .http_sessions import measure

log=logging.getLogger(__name__)

def capture_obstructions():
    # Includes tool/projector HWNDs; normal source-picker filtering is unchanged.
    from .windows import enumerate_windows as scan
    return [w.rect for w in scan(include_tools=True) if w.process.casefold() in ('obs64.exe','obs32.exe')]

def overlaps(a,b):
    return bool(a and b and a[0]<b[0]+b[2] and b[0]<a[0]+a[2] and a[1]<b[1]+b[3] and b[1]<a[1]+a[3])

class LogTail(logging.Handler):
    def __init__(self): super().__init__(); self.lines=deque(maxlen=50)
    def emit(self,record):
        with self.lock: self.lines.append(self.format(record))
    def snapshot(self):
        with self.lock: return list(self.lines)


class DesktopRuntime:
    def __init__(self,settings):
        self.settings=settings; self.lock=threading.RLock(); self.stopping=threading.Event()
        self.state={'running':False,'status':'ready','detail':'','monitors':[], 'regions':{},'warning':'',
                    'cache_hits':0,'cache_cleared':0,'provider_notice':'','error':None,'repeats':0,
                    'windows':[],'window_rect':None,'window_hwnd':0,'window_source':'','active_count':0}
        self.frames={}; self.jobs={}; self.epoch=0; self.signature=None; self.guard=None
        self.stream_jobs=OrderedDict();self.routing_generation=0
        self.route_mode=settings.get()['ui']['mode'];self.route_latency=settings.get()['streamer']['target_latency_ms']
        self.visible_cover_ids=set(); self.capture_extras={}; self.refresh_event=threading.Event(); self.clear_cache_event=threading.Event()
        self.capture_obstacles=[]
        self.translator=TranslationService(settings.folder/'cache.sqlite3'); self.router=TranslationRouter(self.translator)
        self.processing=set(); self.window_capture=None; self.window_opened=0; self.window_retry=0
        self.capture_source_id=None; self.client_size=None
        self.threads=[]
        self.ocr_shards={}; self.frame_traces=OrderedDict()
        self.diagnostics={'frames_replaced':0,'jobs_replaced':0,'stale_responses':0,
            'expired_jobs':0,'expired_results':0,'overload_jobs':0,'route_drops':0}
        for name,fn in [('capture',self.capture_loop)]+[(f'ocr-{i}',lambda i=i:self.ocr_loop(i)) for i in range(3)]+[(f'translation-{i}',self.translate_loop) for i in range(3)]:
            t=threading.Thread(target=fn,name=name,daemon=True); self.threads.append(t); t.start()

    def snapshot(self):
        with self.lock:
            return {**self.state,'epoch':self.epoch,'routing_generation':self.routing_generation,'monitors':list(self.state['monitors']),
                    'diagnostics':dict(self.diagnostics),
                    'regions':{k:{**v,'events':[dict(e) for e in v.get('events',())]} for k,v in self.state['regions'].items()}}
    def update(self,**patch):
        with self.lock: self.state.update(patch)
    def switch_route(self,mode,latency=None,force=False):
        """Invalidate presentation work without reopening the source/provider."""
        with self.lock:
            latency=self.route_latency if latency is None else latency
            if not force and (mode,latency)==(self.route_mode,self.route_latency):return self.routing_generation
            self.route_mode=mode;self.route_latency=latency;self.routing_generation+=1
            self.diagnostics['route_drops']+=len(self.jobs)+len(self.stream_jobs)
            self.frames.clear();self.jobs.clear();self.stream_jobs.clear()
            self.visible_cover_ids=set();self.capture_extras={}
            for state in self.state['regions'].values():
                state['generation']+=1;state['events'].clear()
                state.update(ocr_text='',accepted_text='',translation='',pending=False,lines=(),inferred_style=None)
            return self.routing_generation
    def start(self):
        with self.lock:
            self.epoch+=1; self.frames.clear(); self.jobs.clear();self.stream_jobs.clear(); self.state.update(running=True,status='running',detail='',error=None)
    def stop(self):
        with self.lock:
            active_hwnd=self.window_capture.hwnd if self.window_capture and not self.window_capture.closed else None
            selected=next((w for w in self.state['windows'] if w.hwnd==active_hwnd),None)
            self.epoch+=1; self.frames.clear(); self.jobs.clear();self.stream_jobs.clear()
            self.state.update(running=False,status='stopped',detail='',regions={},error=None)
        # Save title changes only for the HWND that was explicitly being captured.
        c=self.settings.get(); sid=c['selected_window']; record=c['window_sources'].get(sid)
        if c['capture_mode']=='window' and record and selected and selected.process.casefold()==record['process'].casefold() and selected.title!=record['title']:
            record['title']=selected.title; self.settings.update({'window_sources':c['window_sources']})

    def rendered(self,key,generation,started):
        with self.lock:
            state=self.state['regions'].get(key)
            if state and state['generation']==generation:
                state['timings']['render']=round((timestamp()-started)*1000,2)
                state['paint_latency_ms']=round((timestamp()-state['capture_ts'])*1000,2) if state.get('capture_ts') else 0
                if state.get('events'):state['events'][-1]['painted_ts']=timestamp()
    def shutdown(self):
        self.stop(); self.stopping.set()
        for t in self.threads: t.join(1)
        if not any(t.is_alive() for t in self.threads): self.translator.close()
    def publish(self,box,key,item):
        with self.lock:
            if key in box: self.diagnostics['frames_replaced' if box is self.frames else 'jobs_replaced']+=1
            if box is self.frames:
                crops,stamp,c,epoch=item
                if c['ui']['mode']!=self.route_mode:return
                c=dict(c,_routing_generation=self.routing_generation)
                item=(crops,stamp,c,epoch)
                for region,image in crops:
                    self.frame_traces[(region,stamp)]=dict(capture_ts=stamp,mailbox_published_ts=timestamp())
                while len(self.frame_traces)>384:self.frame_traces.popitem(last=False)
            box[key]=item
    def pop(self,box,worker=None):
        with self.lock:
            if not box: return None
            if worker is not None and box is self.frames:
                for key,(crops,stamp,c,epoch) in list(box.items()):
                    selected=[]; remaining=[]
                    for crop in crops:
                        shard=self.ocr_shards.setdefault(crop[0],len(self.ocr_shards)%3)
                        (selected if shard==worker else remaining).append(crop)
                    if not selected: continue
                    if remaining: box[key]=(remaining,stamp,c,epoch)
                    else: box.pop(key)
                    return key,(selected,stamp,c,epoch)
                return None
            key=next(iter(box)); return key,box.pop(key)

    def pop_job(self):
        with self.lock:
            if self.route_mode=='streamer':
                candidates=[]
                for token,job in list(self.stream_jobs.items()):
                    key,generation=token;captured=job[1]
                    if not self.useful(job[3],key,generation,job[2].get('_routing_generation')):
                        self.stream_jobs.pop(token);self.diagnostics['expired_jobs']+=1;continue
                    if key not in self.processing:
                        event=next(e for e in self.state['regions'][key]['events'] if e['event_id']==generation)
                        candidates.append(((event.get('end_ts') or captured)+self.route_latency/1000,captured,token))
                if not candidates:return None
                _,_,token=min(candidates);key=token[0];self.processing.add(key)
                return key,self.stream_jobs.pop(token)
            for key in self.jobs:
                if key not in self.processing:
                    self.processing.add(key); return key,self.jobs.pop(key)
        return None

    def enqueue_job(self,key,job):
        if self.route_mode!='streamer':
            if key in self.jobs:self.diagnostics['jobs_replaced']+=1
            self.jobs[key]=job;return
        generation=job[-1];token=(key,generation)
        if token in self.stream_jobs:return
        same=[t for t in self.stream_jobs if t[0]==key]
        if len(same)>=64:
            self.stream_jobs.pop(same[0]);self.diagnostics['overload_jobs']+=1
        if len(self.stream_jobs)>=192:
            self.stream_jobs.popitem(last=False);self.diagnostics['overload_jobs']+=1
        self.stream_jobs[token]=job

    def source_lost(self,state):
        if self.route_mode=='streamer' and (state.get('online') or state.get('events')):
            self.epoch+=1;self.frames.clear();self.jobs.clear();self.stream_jobs.clear()
            state['generation']+=1;state['events'].clear();state['pending']=False
        state.update(online=False,translation='')

    @staticmethod
    def region_state(key,source,identifier,online):
        return {'id':identifier,'monitor':source,'ocr_text':'','accepted_text':'','translation':'','generation':0,
                'frame_count':0,'cache_hit':False,'latency_ms':0,'ocr_engine':'','online':online,
                'rect':None,'pending':False,'lines':(),'inferred_style':None,'overlay_blocked':False,'capture_ts':None,'events':deque(maxlen=64),
                'timings':dict(capture=0,ocr=0,stability=0,translation=0,http=0,render=0)}

    def close_window_capture(self):
        if self.window_capture: self.window_capture.close(); self.window_capture=None

    def capture_window(self,c,epoch,windows):
        sid=c['selected_window']; record=c['window_sources'].get(sid)
        interval=min(.05,c['poll_interval_sec']) if c.get('adaptive_sampling',True) else c['poll_interval_sec']
        if sid!=self.capture_source_id or (self.window_capture and self.window_capture.interval!=interval):
            self.close_window_capture(); self.capture_source_id=sid
        chosen=selected_window(record,windows) if record else None
        if chosen and chosen.process.casefold() in ('obs64.exe','obs32.exe','dragonlens.exe'):
            raise RuntimeError('OBS/DragonLens is not a clean source')
        if self.window_capture and not self.window_capture.closed:
            # Keep an explicitly selected HWND across dynamic title changes, never profile-match.
            existing=next((w for w in windows if w.hwnd==self.window_capture.hwnd and record and w.process.casefold()==record['process'].casefold()),None)
            if existing: chosen=existing
        rect=client_rect(chosen.hwnd) if chosen else None
        active=[r for r in record['regions'] if r['active']] if record else []
        self.update(window_rect=rect,window_hwnd=chosen.hwnd if chosen else 0,window_source=sid,active_count=len(active) if rect else 0)
        if not rect or not active:
            self.close_window_capture()
            with self.lock:
                if any(s['online'] for s in self.state['regions'].values()):
                    self.epoch+=1; self.frames.clear(); self.jobs.clear();self.stream_jobs.clear(); self.state['regions']={}
            self.update(status='window_missing' if record and not rect else 'no_regions',detail='')
            return
        if self.window_capture and (self.window_capture.hwnd!=chosen.hwnd or self.window_capture.closed): self.close_window_capture()
        if self.window_capture is None:
            if timestamp()<self.window_retry: return
            self.window_capture=WindowCapture(chosen.hwnd,interval); self.window_capture.start()
            self.window_opened=timestamp()
        image,sequence,stamp=self.window_capture.latest()
        if self.client_size!=rect[2:]: self.client_size=rect[2:]; self.window_opened=timestamp()
        if image is None or image.size!=rect[2:]:
            if timestamp()-self.window_opened>4: raise TimeoutError('No client WGC frame')
            self.update(status='connecting'); return
        began=timestamp(); crops=[]
        with self.lock:
            if not self.current(epoch): return
            for r in active:
                key='window:'+sid+':'+r['id']
                s=self.state['regions'].setdefault(key,self.region_state(key,sid,r['id'],True))
                s.update(rect=pixel_rect(r,rect),online=True); s['frame_count']+=1
                s['timings']['capture']=getattr(self.window_capture,'capture_ms',round((timestamp()-began)*1000,2))
                crops.append((key,crop_region(image,r)))
        self.publish(self.frames,'window:'+sid,(crops,stamp or began,c,epoch))
        if self.snapshot()['status'] in ('window_missing','connecting','capture_error','no_regions','ready'): self.update(status='running',detail='')
    def current(self,epoch,key=None,generation=None,route=None):
        with self.lock:
            return self.state['running'] and epoch==self.epoch and (route is None or route==self.routing_generation) and (key is None or generation==self.state['regions'].get(key,{}).get('generation'))

    def useful(self,epoch,key,generation,route=None):
        if self.route_mode!='streamer':return self.current(epoch,key,generation,route)
        with self.lock:
            state=self.state['regions'].get(key,{})
            if not self.current(epoch,route=route) or not state.get('online'):return False
            event=next((e for e in state.get('events',()) if e['event_id']==generation),None)
            return bool(event and event.get('routing_generation',self.routing_generation)==self.routing_generation and
                (event.get('end_ts') is None or timestamp()<event['end_ts']+self.route_latency/1000))

    def capture_loop(self):
        ctypes.windll.ole32.CoInitializeEx(None,0)
        cameras={}; retry={}; scanned=0; monitors=[]; windows=[]; errors={}
        try:
            while not self.stopping.is_set():
                now=timestamp(); c=self.settings.get(); cycle_start=now
                try:
                    if now-scanned>1 or self.refresh_event.is_set():
                        monitors=enumerate_monitors(); windows=enumerate_windows(); scanned=now; self.refresh_event.clear()
                        self.update(monitors=monitors,windows=windows)
                    if not self.snapshot()['running']:
                        self.close_window_capture()
                        for cam in cameras.values(): cam.close()
                        cameras.clear(); self.stopping.wait(.1); continue
                    glossary_stamp=self.settings.glossary_path(c).stat().st_mtime_ns
                    sig=json.dumps([c[k] for k in ('capture_mode','selected_window','window_sources','monitors','source_language','target_language','translate_backend','providers','allow_paid_auto','google_public_endpoint','ocr_backend','preprocess','stability_frames','poll_interval_sec','adaptive_sampling')],sort_keys=True)+str(glossary_stamp)
                    with self.lock:
                        if sig!=self.signature:
                            self.signature=sig; self.epoch+=1; self.frames.clear(); self.jobs.clear();self.stream_jobs.clear()
                            self.state['regions']={};self.ocr_shards.clear();self.frame_traces.clear()
                        epoch=self.epoch
                    if c['capture_mode']=='window':
                        for cam in cameras.values(): cam.close()
                        cameras.clear()
                        self.capture_window(c,epoch,windows)
                        interval=min(.05,c['poll_interval_sec']) if c.get('adaptive_sampling',True) else c['poll_interval_sec']
                        self.stopping.wait(max(.003,interval-(timestamp()-cycle_start))); continue
                    self.close_window_capture(); self.update(window_rect=None,window_hwnd=0)
                    online={m.id:m for m in monitors}; needed=set()
                    active_count=0
                    for mid,record in c['monitors'].items():
                        if self.route_mode=='streamer' and mid!=c['selected_monitor']:continue
                        active=[r for r in record['regions'] if r['active']]
                        for r in active:
                            key=mid+':'+r['id']
                            with self.lock:
                                self.state['regions'].setdefault(key,self.region_state(key,mid,r['id'],mid in online))
                                if mid not in online:self.source_lost(self.state['regions'][key])
                                else:self.state['regions'][key]['online']=True
                        if not active or mid not in online: continue
                        active_count+=len(active); needed.add(mid)
                        monitor=online[mid]
                        camera_key=(monitor.device,monitor.rect)
                        try:
                            if self.route_mode=='streamer':
                                obstacles=capture_obstructions()+list(self.capture_obstacles)
                                if any(overlaps(pixel_rect(r,monitor.rect),box) for r in active for box in obstacles):
                                    with self.lock:
                                        self.epoch+=1;self.frames.clear();self.jobs.clear();self.stream_jobs.clear();self.state['regions']={}
                                    self.update(status='capture_error',detail='OBS/DragonLens overlaps source ROI',warning='stream.source_obstructed')
                                    continue
                                if self.snapshot()['warning']=='stream.source_obstructed':self.update(warning='')
                            if now<retry.get(mid,(0,1))[0]: continue
                            if mid in cameras and getattr(cameras[mid],'monitor_key',None)!=camera_key:
                                cameras.pop(mid).close()
                            if mid not in cameras:
                                cameras[mid]=DesktopCapture(monitor); cameras[mid].monitor_key=camera_key
                            ids=[] if self.route_mode=='streamer' else [mid+':'+r['id'] for r in active if mid+':'+r['id'] in self.visible_cover_ids]
                            if self.route_mode!='streamer':ids+=self.capture_extras.get(mid,[])
                            began=timestamp()
                            if ids and not self.guard: raise RuntimeError('Overlay capture guard not ready')
                            image=self.guard.capture(cameras[mid],ids) if ids else cameras[mid].grab()
                            if image is None: continue
                            crops=[]
                            with self.lock:
                                if not self.current(epoch): continue
                                for r in active:
                                    key=mid+':'+r['id']; state=self.state['regions'][key]
                                    state['rect']=pixel_rect(r,monitor.rect); state['frame_count']+=1
                                    state['timings']['capture']=round((timestamp()-began)*1000,2)
                                    crops.append((key,crop_region(image,r)))
                            # One frame slot per monitor, all regions come from the same source frame.
                            self.publish(self.frames,mid,(crops,began,c,epoch)); retry[mid]=(0,1); errors.pop(mid,None)
                        except Exception as exc:
                            if mid in cameras: cameras.pop(mid).close()
                            delay=retry.get(mid,(0,1))[1]; retry[mid]=(timestamp()+delay,min(15,delay*2))
                            self.update(status='capture_error',detail=f'DXGI: {type(exc).__name__}')
                            errors[mid]=f'DXGI: {type(exc).__name__}'
                            with self.lock:
                                for r in active:
                                    state=self.state['regions'].get(mid+':'+r['id'])
                                    if state:self.source_lost(state)
                    for mid in list(cameras):
                        if mid not in needed: cameras.pop(mid).close()
                    self.update(active_count=active_count)
                    if not active_count: self.update(status='no_regions')
                    elif any(mid in errors for mid in needed): self.update(status='capture_error',detail=next(errors[mid] for mid in needed if mid in errors))
                    elif self.snapshot()['status'] in ('no_regions','ready','capture_error') and any(k in cameras for k in needed): self.update(status='running',detail='')
                except Exception as exc:
                    self.close_window_capture(); self.window_retry=timestamp()+1
                    with self.lock:
                        for s in self.state['regions'].values(): s.update(online=False,translation='')
                    self.update(status='capture_error',detail=('WGC: ' if c['capture_mode']=='window' else 'DXGI: ')+type(exc).__name__)
                self.stopping.wait(max(.005,c['poll_interval_sec']-(timestamp()-cycle_start)))
        finally:
            self.close_window_capture()
            for cam in cameras.values(): cam.close()
            ctypes.windll.ole32.CoUninitialize()

    def ocr_loop(self,worker=0):
        ctypes.windll.ole32.CoInitializeEx(None,0)
        backend=None; previous=None; previous_route=None; stable={}; queued={}; analyses={}; styles={};geometry={};patterns={};attempts={};boxes={}
        try:
            while not self.stopping.is_set():
                item=self.pop(self.frames,worker)
                if item is None: self.stopping.wait(.003); continue
                _,(crops,captured,c,epoch)=item
                route=c.get('_routing_generation',self.routing_generation)
                dequeued=timestamp()
                if not self.current(epoch,route=route): continue
                try:
                    if previous!=epoch:
                        if hasattr(backend,'close'): backend.close()
                        backend=create_backend({'backend':c['ocr_backend'],'source':c['source_language'],'preprocess':c['preprocess']})
                        previous=epoch;previous_route=None
                    if previous_route!=route:
                        stable={}; queued={}; analyses={}; styles={};geometry={};patterns={};attempts={};boxes={};previous_route=route
                    for key,image in crops:
                        began=timestamp(); signature=crop_hash(image); cached=analyses.get(key)
                        age=began-cached['ocr_done'] if cached else float('inf')
                        changed=not cached or (cached['hash']!=signature and age>=.075) or age>=max(.25,c['poll_interval_sec'])
                        # A cached result cannot corroborate text when the image
                        # already changed but OCR is still inside its rate bound.
                        if cached and cached['hash']!=signature and age<.075:continue
                        if changed:
                            if began-attempts.get(key,-1e9)<.075:continue
                            attempts[key]=began
                            try:result=backend.read_result(image) if hasattr(backend,'read_result') else OCRResult(backend.read(image))
                            except Exception as exc:
                                stable.setdefault(key,CaptionTracker(c['stability_frames'])).interrupt()
                                self.update(status='ocr_error',detail='OCR: '+type(exc).__name__)
                                continue
                            cached={'hash':signature,'result':result,'first':captured,
                                    'ocr_done':timestamp(),'ocr_ms':round((timestamp()-began)*1000,2),
                                    'style':estimate_style(image,result.lines,c['style_size_ratio'])}
                            analyses[key]=cached
                        result=cached['result']; text=normalize(result.text); now=timestamp()
                        if not self.current(epoch,route=route): break
                        with self.lock:
                            if not self.current(epoch,route=route): break
                            state=self.state['regions'][key]
                            if state.get('overlay_blocked') and c['overlay']['mode']=='beside':
                                state['overlay_blocked']=False; queued[key]=0
                            from .feedback import looks_like_overlay
                            if c['capture_mode']=='monitor' and c['overlay']['mode']=='cover' and self.guard and looks_like_overlay(text,state['translation'],state.get('accepted_text') or state['ocr_text']):
                                state.update(overlay_blocked=True,translation='')
                                self.guard.unsafe.emit('overlay_feedback'); continue
                            tracker=stable.setdefault(key,CaptionTracker(c['stability_frames']))
                            if text and comparison_key(text)!=comparison_key(tracker.accepted):
                                sample=boxes.setdefault(key,{'text':comparison_key(text),'lines':[]})
                                if sample['text']!=comparison_key(text):sample=boxes[key]={'text':comparison_key(text),'lines':[]}
                                if changed or not sample['lines']:sample['lines']=(sample['lines']+[result.lines])[-5:]
                            present=False;partial=False
                            if key in patterns and (not text or uncertain_variant(tracker.accepted,text)):
                                pattern=patterns[key]
                                if 'mask' not in pattern:
                                    source_image=pattern.pop('image');source_lines=pattern.pop('lines')
                                    threshold=glyph_threshold(source_image,source_lines)
                                    pattern.update(threshold=threshold,mask=glyph_pattern(source_image,source_lines,threshold))
                                threshold,reference=pattern['threshold'],pattern['mask']
                                observed=cv2.dilate(glyph_pattern(image,threshold=threshold),np.ones((3,3),np.uint8))
                                present=reference.sum()>=12 and float((reference*observed).sum())/max(1,int(reference.sum()))>=.65
                                if text:partial=unread_glyphs_present(image,reference,observed,result.lines)
                            transition=tracker.feed(text,captured,now,fresh=changed,glyphs_present=present,partial_supported=partial)
                            # Keep the existing OCR preview live without coupling
                            # its layout work or noisy text to the confirmed HUD.
                            state.update(ocr_text=text,observed_ocr=text,ocr_engine=backend.name,observation_reason=tracker.reason)
                            inferred=styles.setdefault(key,StyleStability()).feed(cached['style'],now) if text and comparison_key(text)==comparison_key(tracker.accepted) else None
                            if transition:
                                action,accepted,boundary=transition
                                if state['events']:state['events'][-1].update(end_ts=boundary,clear_reason=tracker.reason)
                                state['generation']+=1
                                state.update(accepted_text=accepted,translation='',pending=False,overlay_blocked=False,capture_ts=boundary,
                                    candidate_captured=boundary,candidate_ocr_done=cached['ocr_done'],clear_reason=tracker.reason)
                                if action=='accept':
                                    representative=representative_lines(boxes.pop(key,{}).get('lines',[result.lines]))
                                    geometry[key]=CaptionGeometry(representative,image.size,inferred or cached['style'])
                                    # Keep one owned crop, and compute evidence only
                                    # if a weak observation actually needs it. Cache
                                    # hits/clean captions must not wait for pixel work.
                                    patterns[key]={'image':image,'lines':geometry[key].lines}
                                else:
                                    geometry.pop(key,None);patterns.pop(key,None);state.update(lines=(),inferred_style=None)
                                state['events'].append(dict(event_id=state['generation'],epoch=epoch,routing_generation=route,capture_ts=boundary,source_text=accepted,
                                    source_bounds=self.state.get('window_rect') or next((m.rect for m in self.state['monitors'] if m.id==state['monitor']),None),
                                    end_ts=None,translation='',translation_status='queued' if action=='accept' else 'ended',lines=(),rect=state['rect'],clear_reason=tracker.reason,
                                    ocr_start_ts=began,ocr_end_ts=cached['ocr_done'],ocr_dequeued_ts=dequeued,ocr_engine=backend.name,
                                    **{k:v for k,v in self.frame_traces.get((key,captured),{}).items() if k!='capture_ts'}))
                            if key in geometry:
                                latch=geometry[key]
                                old_revision=latch.geometry_revision
                                if text and comparison_key(text)==comparison_key(tracker.accepted) and changed:
                                    source=self.state.get('window_rect')
                                    source_height=source[3] if source else next((m.rect[3] for m in self.state['monitors'] if m.id==state['monitor']),1080)
                                    latch.observe(result.lines,image.size,now,inferred,source_height)
                                if latch.geometry_revision!=old_revision:
                                    patterns[key]={'image':image,'lines':latch.lines}
                                state.update(lines=latch.lines,inferred_style=latch.style,geometry_revision=latch.geometry_revision,style_revision=latch.style_revision)
                                if state['events']:state['events'][-1].update(lines=latch.lines,inferred_style=latch.style,geometry_revision=latch.geometry_revision,style_revision=latch.style_revision)
                            state['timings']['ocr']=cached['ocr_ms']
                            state['ocr_skipped']=not changed
                            generation=state['generation']
                            emitted=bool(transition and transition[0]=='accept')
                            retry=tracker.accepted and not state['translation'] and not state['pending'] and now-queued.get(key,0)>5
                            if emitted or retry:
                                state['pending']=True; queued[key]=now
                                state['timings']['stability']=round(max(0,now-state.get('candidate_ocr_done',cached['ocr_done']))*1000,2) if emitted else state['timings']['stability']
                                state['stable_ts']=now
                                if state['events']:state['events'][-1].update(stable_ts=now,translation_queued_ts=now,inferred_style=state.get('inferred_style'))
                                self.enqueue_job(key,(tracker.accepted,state.get('candidate_captured',cached['first']),c,epoch,generation))
                except Exception as exc:
                    self.update(status='ocr_error',detail='OCR: '+type(exc).__name__)
                    self.stopping.wait(.5)
        finally:
            if hasattr(backend,'close'): backend.close()
            ctypes.windll.ole32.CoUninitialize()

    def translate_loop(self):
        while not self.stopping.is_set():
            with self.lock:
                clear=self.clear_cache_event.is_set()
                if clear: self.clear_cache_event.clear()
            if clear:
                self.translator.clear()
                self.update(cache_hits=0,cache_cleared=self.snapshot()['cache_cleared']+1)
            item=self.pop_job()
            if item is None: self.stopping.wait(.003); continue
            key,(text,captured,c,epoch,generation)=item
            route=c.get('_routing_generation',self.routing_generation)
            if not self.useful(epoch,key,generation,route):
                with self.lock: self.processing.discard(key)
                continue
            began=timestamp()
            metrics={'http_ms':0.}
            try:
                with measure() as metrics:
                    output,hit=self.router.translate(text,c,Glossary(self.settings.glossary_path(c)),
                        is_current=lambda:self.useful(epoch,key,generation,route))
                with self.lock:
                    if self.useful(epoch,key,generation,route):
                        event=next((e for e in self.state['regions'].get(key,{}).get('events',()) if e['event_id']==generation),None)
                        if event is not None:event.update(translation=output,translation_status='ready',cache_hit=hit,translation_start_ts=began,
                            translation_end_ts=timestamp(),processing_ms=round((timestamp()-captured)*1000,2),
                            provider=metrics.get('provider',c['translate_backend']),http_ms=metrics['http_ms'],metrics=dict(metrics))
                    if self.current(epoch,key,generation,route) and self.useful(epoch,key,generation,route):
                        self.state['regions'][key].update(translation=output,cache_hit=hit,pending=False,latency_ms=round((timestamp()-captured)*1000))
                        self.state['regions'][key]['timings']['translation']=round((timestamp()-began)*1000,2)
                        self.state['regions'][key]['timings']['http']=round(metrics['http_ms'],2)
                        self.state['regions'][key]['provider']=metrics.get('provider',c['translate_backend'])
                        self.state['regions'][key]['request_metrics']=dict(metrics)
                        self.state['regions'][key]['render_started']=timestamp()
                        self.state.update(status='running',detail='',error=None,cache_hits=self.translator.hits,provider_notice=self.router.notice)
                    elif not self.useful(epoch,key,generation,route):self.diagnostics['expired_results']+=1
            except Superseded:
                with self.lock:
                    self.diagnostics['stale_responses']+=1
                    if route!=self.routing_generation:self.diagnostics['route_drops']+=1
                    elif self.route_mode=='streamer':self.diagnostics['expired_results']+=1
            except Exception as exc:
                from .translation_errors import sanitize
                error=sanitize(exc,c['translate_backend'],'translation')
                with self.lock:
                    if self.current(epoch,key,generation,route) and self.useful(epoch,key,generation,route):
                        self.state['regions'][key]['pending']=False
                        self.state['regions'][key]['timings']['translation']=getattr(error,'request_elapsed_ms',round((timestamp()-began)*1000,2))
                        self.state['regions'][key]['timings']['http']=round(metrics['http_ms'],2)
                        self.state.update(status='translation_error',error=error,detail=error.safe_message,repeats=self.router.repeats,provider_notice=self.router.notice)
            finally:
                with self.lock: self.processing.discard(key)
