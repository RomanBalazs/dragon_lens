"""DragonLens-owned public Google transport: one session, serial paced requests.

No browser, copied translator code, client keys or hidden alternative endpoints.
The wire format is independently probed; this unofficial endpoint can reject it.
"""
from dataclasses import dataclass,field
import threading
import time
import uuid
import math,random
from . import http_sessions
from .languages import translator_code
from .translation_errors import TranslationError,sanitize

DEFAULT_ENDPOINT='https://translate.googleapis.com/translate_a/single'

class Superseded(Exception):
    """A queued subtitle no longer belongs to the current region generation."""

def chunks(text,limit=4000):
    while len(text)>limit:
        end=max(text.rfind('\n',0,limit+1),text.rfind(' ',0,limit+1))
        if end<limit//2: end=limit
        yield text[:end]
        text=text[end:]
    if text: yield text

@dataclass
class Ticket:
    text:str
    config:dict
    valid:object
    done:threading.Event=field(default_factory=threading.Event)
    result:str=''
    error:object=None
    metrics:tuple=field(default_factory=http_sessions.metric_sinks)

class PublicGoogle:
    def __init__(self,clock=time.monotonic,wait=time.sleep,coalesce=0.,jitter=None):
        self.clock=clock; self.wait=wait; self.coalesce=coalesce
        self.jitter=jitter or (lambda delay:random.uniform(0,min(1.,delay*.01)))
        self.condition=threading.Condition(); self.pending=[]; self.worker=None
        self.next_start=0.; self.blocked_until=0.; self.level=0
        self.last_error=None; self.failures=0; self.requests=0

    def status(self):
        with self.condition:
            return {'remaining':max(0,self.blocked_until-self.clock()),'error':self.last_error,
                    'failures':self.failures,'requests':self.requests}

    def translate(self,text,config,valid=lambda:True):
        output=[]
        for part in chunks(text):
            if not valid(): raise Superseded()
            ticket=Ticket(part,config,valid)
            with self.condition:
                if self.clock()<self.blocked_until: raise self.last_error
                self.pending.append(ticket)
                if self.worker is None:
                    self.worker=threading.Thread(target=self.run,name='Google-public',daemon=True); self.worker.start()
                self.condition.notify_all()
            while not ticket.done.wait(.05):
                if not valid(): raise Superseded()
            if ticket.error: raise ticket.error
            if not valid(): raise Superseded()
            output.append(ticket.result)
        return ' '.join(output)

    @staticmethod
    def group_key(ticket):
        c=ticket.config
        return c.get('google_public_endpoint',DEFAULT_ENDPOINT),c['source'],c['target']

    def run(self):
        while True:
            with self.condition:
                while not self.pending: self.condition.wait()
            batching=self.clock()
            with self.condition:hint=self.pending[0].config.get('batch_regions',1)
            if self.coalesce:self.wait(self.coalesce)
            elif hint>1 and self.next_start<=self.clock():self.wait(.005)
            # Collect the batch AFTER pacing. Newer pending generations can then
            # replace obsolete work during the rate-limited wait, not behind it.
            pacing=self.clock()
            while self.next_start>self.clock() and self.clock()>=self.blocked_until:
                self.wait(min(.05,self.next_start-self.clock()))
            with self.condition:
                queued=self.pending; self.pending=[]
            for ticket in queued:
                for sink in ticket.metrics:
                    sink['batch_wait_ms']=sink.get('batch_wait_ms',0.)+max(0,pacing-batching)*1000
                    sink['pacing_ms']=sink.get('pacing_ms',0.)+max(0,self.clock()-pacing)*1000
            while queued:
                first=queued.pop(0); group=[first]; marker='\n[DL_'+uuid.uuid4().hex+']\n'
                length=len(first.text)
                for ticket in list(queued):
                    if self.group_key(ticket)==self.group_key(first) and length+len(marker)+len(ticket.text)<=4000:
                        queued.remove(ticket); group.append(ticket); length+=len(marker)+len(ticket.text)
                try:
                    self.paced_group(group,marker)
                except Exception as exc:
                    for ticket in group:
                        if not ticket.done.is_set(): ticket.error=exc; ticket.done.set()

    def paced_group(self,group,marker):
        # Check after pacing, immediately before network I/O. Queued old generations
        # must not consume a rate-limited request, even if they changed during sleep.
        while True:
            with self.condition:
                if self.clock()<self.blocked_until: raise self.last_error
                delay=self.next_start-self.clock()
            if delay<=0: break
            self.wait(min(delay,.05))
        live=[]
        for ticket in group:
            if ticket.valid(): live.append(ticket)
            else: ticket.error=Superseded(); ticket.done.set()
        if not live: return
        payload=marker.join(t.text for t in live)
        # The network worker serves several caller threads; retain each job's
        # timer, including shared batches and checked single-request retries.
        with http_sessions.forward_metrics(sink for t in live for sink in t.metrics):
            result=self.request(payload,live[0].config)
        parts=result.split(marker.strip()) if len(live)>1 else [result]
        # Exact marker count and nonempty parts are mandatory. Never assign a
        # combined or shifted translation to a region after a damaged separator.
        if len(parts)!=len(live) or any(not p.strip() for p in parts):
            for ticket in live: self.paced_group([ticket],marker)
            return
        for ticket,part in zip(live,parts):
            if ticket.valid(): ticket.result=part.strip()
            else: ticket.error=Superseded()
            ticket.done.set()

    def request(self,text,c):
        if not text.strip() or len(text)>4000: raise ValueError('Invalid Google payload size')
        with self.condition:
            if self.clock()<self.blocked_until: raise self.last_error
            self.next_start=self.clock()+1.; self.requests+=1
        started=self.clock()
        try:
            response=http_sessions.get('google',c.get('google_public_endpoint',DEFAULT_ENDPOINT),
                params={'client':'gtx','sl':translator_code(c['source']),'tl':translator_code(c['target']),
                        'dt':'t','q':text},timeout=(3,5),allow_redirects=False)
            response.raise_for_status()
            if response.status_code!=200: raise TranslationError('google','public','http_error',response.status_code)
            data=response.json()
            if not isinstance(data,list) or not data or not isinstance(data[0],list): raise ValueError('Invalid response shape')
            fragments=data[0]
            if not fragments or any(not isinstance(p,list) or not p or not isinstance(p[0],str) for p in fragments): raise ValueError('Invalid fragments')
            result=''.join(p[0] for p in fragments)
            if not result.strip(): raise ValueError('Empty response')
        except Exception as exc:
            error=sanitize(exc,'google','public')
            error.request_elapsed_ms=round((self.clock()-started)*1000,2)
            with self.condition:
                self.last_error=error; self.failures+=1
                if error.status in (403,429):
                    delay=(60,300,900)[min(self.level,2)]
                    response=getattr(exc,'response',None)
                    raw=getattr(response,'headers',{}).get('Retry-After')
                    if raw:
                        try: retry=float(raw)
                        except (TypeError,ValueError):
                            try:
                                from email.utils import parsedate_to_datetime
                                retry=parsedate_to_datetime(raw).timestamp()-time.time()
                            except (TypeError,ValueError,OverflowError): retry=0
                        if math.isfinite(retry) and retry>0:
                            delay=max(delay,min(86400,retry))
                            delay=min(86400,delay+max(0,min(1.,self.jitter(delay))))
                    self.blocked_until=self.clock()+delay; self.level+=1
            raise error from None
        with self.condition:
            self.failures=0; self.level=0; self.last_error=None; self.blocked_until=0
        return result

public_google=PublicGoogle()
