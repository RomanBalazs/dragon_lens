"""Explicit provider selection; only a user-selected Auto chain may switch."""
import threading,time
from .providers import available
from .translation_errors import ErrorLimiter,TranslationError,sanitize
from .google_public import Superseded,public_google

class TranslationRouter:
    def __init__(self,service,clock=time.monotonic):
        self.service=service; self.clock=clock; self.limiter=ErrorLimiter(clock)
        self.failures={}; self.blocked={}; self.active=None; self.selection=None
        self.notice=''; self.last_error=None; self.repeats=0; self.seen_error=None
        self.lock=threading.RLock()

    def reset(self):
        with self.lock: self.active=None; self.selection=None; self.notice=''

    @staticmethod
    def choice(c):
        return (c['translate_backend'],str(c['providers']),c.get('allow_paid_auto'),c.get('google_public_endpoint'))

    def active_provider(self,c):
        with self.lock: return self.active if self.selection==self.choice(c) else None

    @staticmethod
    def candidates(c):
        names=['google_cloud','google']
        if c.get('allow_paid_auto',False): names+=['deepl','microsoft','llm']
        return [n for n in names if available(n,c['providers'])]

    def candidate(self,c,exclude):
        if c['translate_backend']!='auto': return None
        return next((n for n in self.candidates(c) if n!=exclude and self.clock()>=self.blocked.get(n,0)),None)

    def status(self):
        with self.lock:
            if self.active=='google':
                status=public_google.status()
                return {**status,'failures':max(status['failures'],self.failures.get('google',0))}
            return {'remaining':max(0,self.blocked.get(self.active,0)-self.clock()),
                    'error':self.last_error,'failures':self.failures.get(self.active,0)}

    def translate(self,text,c,glossary,is_current=None):
        choice=self.choice(c)
        with self.lock:
            if self.selection!=choice:
                self.active=(self.candidates(c) or ['google'])[0] if c['translate_backend']=='auto' else c['translate_backend']
                self.selection=choice; self.notice=''; self.last_error=None
            name=self.active
            # A local result remains usable during provider cooldown and never
            # consumes a paced ticket or an HTTP/session lease.
            if self.clock()<self.blocked.get(name,0) and hasattr(self.service,'lookup'):
                cached=self.service.lookup(text,{'backend':name,'source':c['source_language'],
                    'target':c['target_language'],'providers':c['providers']},glossary)
                if cached:
                    from .http_sessions import mark_provider
                    mark_provider(name)
                    return cached
            if self.clock()<self.blocked.get(name,0):
                alternative=self.candidate(c,name)
                if alternative:
                    self.active=name=alternative; self.notice='fallback:'+name
                else: raise self.last_error or TranslationError(name,name,'unavailable')
        if not available(name,c['providers']): raise TranslationError(name,'credentials','key_required')
        cfg={'backend':name,'source':c['source_language'],'target':c['target_language'],
             'timeout_sec':5 if name=='google' else 8,'key_ref':c['deepl_key_ref'],'providers':c['providers'],
             'google_public_endpoint':c.get('google_public_endpoint'), 'is_current':is_current or (lambda:True)}
        records=c.get('window_sources',{}).values() if c.get('capture_mode')=='window' else c.get('monitors',{}).values()
        cfg['batch_regions']=min(3,sum(r.get('active',False) for record in records for r in record.get('regions',())))
        if not cfg['google_public_endpoint']: cfg.pop('google_public_endpoint')
        from .http_sessions import mark_provider
        mark_provider(name)
        try:
            output=self.service.translate(text,cfg,glossary)
            with self.lock: self.failures[name]=0; self.last_error=None
            return output
        except Superseded: raise
        except Exception as exc:
            error=sanitize(exc,name,name)
            with self.lock:
                self.last_error=error
                # A batch and all backoff rejections share the same failure object.
                if self.seen_error is not error:
                    self.seen_error=error; self.repeats,_=self.limiter.report(error)
                    self.failures[name]=self.failures.get(name,0)+1
                failover=self.failures.get(name,0)>=2
                if name!='google' and failover: self.blocked[name]=self.clock()+60
                if name=='google' and failover and c['translate_backend']=='auto':
                    self.blocked[name]=self.clock()+max(1,public_google.status()['remaining'])
                next_provider=self.candidate(c,name) if failover else None
                if next_provider:
                    self.active=next_provider; self.notice='fallback:'+next_provider
                    import logging
                    logging.getLogger(__name__).warning('Auto translator switched: %s -> %s',name,next_provider)
            if next_provider: return self.translate(text,c,glossary,is_current)
            raise error from None
