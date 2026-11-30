"""Up to three persistent, exclusively leased HTTP sessions per provider."""
from contextlib import contextmanager
from contextvars import ContextVar
import time
import queue,threading
import requests

_lock=threading.Lock(); _pools={}
_metrics=ContextVar('dragonlens_http_metrics',default=())

def metric_sinks(): return _metrics.get()

@contextmanager
def forward_metrics(sinks):
    unique={id(s):s for s in sinks}
    token=_metrics.set(tuple(unique.values()))
    try: yield
    finally: _metrics.reset(token)

@contextmanager
def measure():
    result={'http_ms':0.}
    with forward_metrics([result]): yield result

def mark_provider(provider):
    for sink in metric_sinks(): sink['provider']=provider

def elapsed_metric(name,started):
    elapsed=(time.perf_counter()-started)*1000
    for sink in metric_sinks():sink[name]=sink.get(name,0.)+elapsed

def request(method,provider,url,kwargs):
    queued=time.perf_counter()
    with lease(provider) as session:
        started=time.perf_counter()
        for sink in metric_sinks(): sink['lease_ms']=sink.get('lease_ms',0.)+(started-queued)*1000
        try: return getattr(session,method)(url,**kwargs)
        finally:
            elapsed=(time.perf_counter()-started)*1000
            for sink in metric_sinks(): sink['http_ms']=sink.get('http_ms',0.)+elapsed

@contextmanager
def lease(provider):
    with _lock:
        if provider not in _pools:
            size=1 if provider=='google' else 3
            pool=queue.LifoQueue(size)
            for _ in range(size): pool.put(requests.Session())
            _pools[provider]=pool
        pool=_pools[provider]
    session=pool.get()
    try: yield session
    finally: pool.put(session)

def get(provider,url,**kwargs):
    return request('get',provider,url,kwargs)

def post(provider,url,**kwargs):
    return request('post',provider,url,kwargs)
