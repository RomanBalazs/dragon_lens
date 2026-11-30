"""Bounded network calls, glossary and persistent translation cache."""
from __future__ import annotations
import hashlib
import json
import logging
from pathlib import Path
import sqlite3
import threading
import time
from collections import OrderedDict
from . import http_sessions
from typing import Protocol
import requests
from .languages import translator_code
from .translation_errors import sanitize

log = logging.getLogger(__name__)


class TranslatorBackend(Protocol):
    def translate(self, text: str) -> str: ...


class GoogleBackend:
    def __init__(self, config): self.config=config
    def translate(self,text):
        from .google_public import public_google
        return public_google.translate(text,self.config,self.config.get('is_current',lambda:True))


class DeepLBackend:
    def __init__(self, config):
        self.config = config

    def translate(self, text):
        from .credentials import read_key
        key = read_key(self.config.get('key_ref', 'Dragon989.DragonLens.DeepL'))
        if not key:
            raise RuntimeError('DeepL credential is missing')
        host = 'api-free.deepl.com' if key.endswith(':fx') else 'api.deepl.com'
        response = http_sessions.post('deepl',f'https://{host}/v2/translate',
                                 headers={'Authorization': 'DeepL-Auth-Key ' + key},
                                 data={'text': text, 'source_lang': translator_code(self.config['source'], 'deepl').split('-')[0],
                                       'target_lang': translator_code(self.config['target'], 'deepl')},
                                 timeout=(3, self.config['timeout_sec']))
        response.raise_for_status()
        return response.json()['translations'][0]['text']


class TranslationService:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        # This is a recoverable translation cache. WAL/NORMAL avoids three serialized
        # disk flushes delaying already completed network responses on slower media.
        try:
            if self.db.execute('PRAGMA journal_mode=WAL').fetchone()[0].lower()=='wal':
                self.db.execute('PRAGMA synchronous=NORMAL')
        except sqlite3.OperationalError:
            log.info('Translation cache keeps its existing journal mode')
        self.db.execute('CREATE TABLE IF NOT EXISTS translations (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        self.db.commit()
        self.lock = threading.Lock()
        self.hits = 0
        self.memory=OrderedDict(); self.inflight={}; self.gates={}; self.cache_epoch=0

    @staticmethod
    def identity(text,config,glossary):
        prepared = glossary.apply(text, 'pre')
        identity=[config['backend'],config['source'],config['target'],glossary.fingerprint,prepared]
        if config['backend']=='llm':
            p=config.get('providers',{})
            identity.append([p.get(k,'') for k in ('llm_url','llm_model','llm_preset')])
        # Preserve 2.0 Google/DeepL cache keys; unrelated LLM settings cannot invalidate them.
        key=hashlib.sha256(json.dumps(identity,ensure_ascii=False).encode()).hexdigest()
        return prepared,key

    def lookup(self,text,config,glossary):
        prepared,key=self.identity(text,config,glossary)
        began=time.perf_counter()
        with self.lock:
            cached=self.memory.get(key)
            row=(cached,) if cached is not None else self.db.execute('SELECT value FROM translations WHERE key=?',(key,)).fetchone()
            if row:
                self.hits+=1
                if len(prepared)<=512:
                    self.memory[key]=row[0]; self.memory.move_to_end(key)
                    while len(self.memory)>1024:self.memory.popitem(last=False)
                log.info('CACHE HIT · fordítás a gyorsítótárból')
        for sink in http_sessions.metric_sinks():sink['cache_ms']=sink.get('cache_ms',0.)+(time.perf_counter()-began)*1000
        return (row[0],True) if row else None

    def translate(self, text, config, glossary, backend=None):
        from .google_public import Superseded
        valid=config.get('is_current',lambda:True)
        if not valid(): raise Superseded()
        prepared,key=self.identity(text,config,glossary)
        while True:
            lookup_started=time.perf_counter()
            with self.lock:
                cached=self.memory.get(key)
                row=(cached,) if cached is not None else self.db.execute('SELECT value FROM translations WHERE key=?', (key,)).fetchone()
                if row:
                    self.hits += 1
                    if len(prepared)<=512:
                        self.memory[key]=row[0]; self.memory.move_to_end(key)
                        while len(self.memory)>1024: self.memory.popitem(last=False)
                    log.info('CACHE HIT · fordítás a gyorsítótárból')
                    http_sessions.elapsed_metric('cache_ms',lookup_started)
                    return row[0], True
                http_sessions.elapsed_metric('cache_ms',lookup_started)
                if key not in self.inflight:
                    self.inflight[key]=threading.Event(); event=self.inflight[key]; epoch=self.cache_epoch
                    gate=self.gates.setdefault(config['backend'],threading.BoundedSemaphore(3)); break
                waiting=self.inflight[key]
            while not waiting.wait(.05):
                if not valid(): raise Superseded()
        try:
            if not prepared.strip(): raise ValueError('Empty source')
            injected=backend is not None
            if backend is None:
                if config['backend']=='google': backend=GoogleBackend(config)
                elif config['backend']=='deepl': backend=DeepLBackend(config)
                else:
                    from .provider_http import OfficialBackend
                    backend=OfficialBackend(config)
            try:
                queued=time.perf_counter()
                with gate:
                    for sink in http_sessions.metric_sinks():sink['provider_queue_ms']=sink.get('provider_queue_ms',0.)+(time.perf_counter()-queued)*1000
                    if not valid(): raise Superseded()
                    translated = backend.translate(prepared)
            except Superseded: raise
            except Exception as exc:
                if injected: raise
                raise sanitize(exc,config['backend'],config['backend']) from None
            if not valid(): raise Superseded()
            if not isinstance(translated,str) or not translated.strip(): raise ValueError('Üres fordítás')
            result=glossary.apply(translated.strip(),'post')
            with self.lock:
                if epoch==self.cache_epoch:
                    write_started=time.perf_counter()
                    self.db.execute('INSERT OR REPLACE INTO translations VALUES (?, ?)', (key, result)); self.db.commit()
                    http_sessions.elapsed_metric('cache_write_ms',write_started)
                    if len(prepared)<=512:
                        self.memory[key]=result; self.memory.move_to_end(key)
                        while len(self.memory)>1024: self.memory.popitem(last=False)
            log.info('Fordítás elkészült · %s', config['backend'])
            return result,False
        finally:
            with self.lock: self.inflight.pop(key,None); event.set()

    def close(self):
        with self.lock:
            self.db.close()

    def clear(self):
        with self.lock:
            self.db.execute('DELETE FROM translations')
            self.db.commit()
            self.hits=0
            self.memory.clear(); self.cache_epoch+=1
