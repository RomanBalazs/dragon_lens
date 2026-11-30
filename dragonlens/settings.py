"""Portable JSON settings, profile regions and optional one-time YAML import."""
from __future__ import annotations
import copy
import json
import math
import os
from pathlib import Path
import re
import threading
import tempfile
from .languages import LANGUAGES
from .paths import app_home

DEFAULTS = {
    'version':2, 'ui_language':'auto', 'platform_profile':'xbox',
    'profiles': {
        'xbox':{'process_pattern':r'(?i)^(Xbox.*|GameStreaming).*\.exe$', 'title_pattern':r'(?i)xbox|console companion', 'window_title':'', 'window_process':'', 'region':{'x':0.,'y':.8,'w':1.,'h':.2}},
        'playstation':{'process_pattern':r'(?i)^RemotePlay\.exe$', 'title_pattern':r'(?i)PS Remote Play|PlayStation', 'window_title':'', 'window_process':'', 'region':{'x':0.,'y':.78,'w':1.,'h':.22}},
        'other':{'process_pattern':'', 'title_pattern':'', 'window_title':'', 'window_process':'', 'region':{'x':0.,'y':.8,'w':1.,'h':.2}},
    },
    'source_language':'en', 'target_language':'hu', 'translate_backend':'google',
    'translate_provider_explicit':False,
    'deepl_key_ref':'Dragon989.DragonLens.DeepL', 'ocr_backend':'windows',
    'preprocess':{'grayscale':True,'contrast':2.,'scale':2.},
    'poll_interval_sec':.2, 'stability_frames':2, 'experimental_single_frame':False,'adaptive_sampling':True,
    'capture_mode':'window','selected_window':'','window_sources':{},
    'game_style_enabled':True,'style_manual_override':False,'style_size_ratio':.6,
    'selected_monitor':'', 'monitors':{}, 'google_notice_seen':False,
    'fallback_backend':'auto',
    'allow_paid_auto':False,
    'google_public_endpoint':'https://translate.googleapis.com/translate_a/single',
    'providers':{'azure_region':'','llm_preset':'openai','llm_url':'https://api.openai.com/v1',
                 'llm_model':'gpt-4o-mini'},
    'overlay':{'font_family':'Inter','font_size_px':40,'font_weight':400,
               'text_color':'#FFFFFF','outline_color':'#1E7BFF','outline_width_px':2,
               'background_color':'#05080D','background_opacity':1.,'cover_enabled':True,
               'align':'center','vertical_align':'bottom','offset_x_px':0,'offset_y_px':0,
               'italic':False,'outline_enabled':True,'background_enabled':True,'mode':'cover'},
    'start_with_windows':False,'minimize_to_tray':False,'log_level':'INFO',
    'update_repo':'',
    'legacy_imported':False,
    'ui':{'dialog_geometry':{},'mode':'user'},
    'streamer':{'target_latency_ms':2000,'output_size':'regions'},
}


def merge(base, patch):
    if not isinstance(patch, dict):
        raise ValueError('Settings must be an object')
    result=copy.deepcopy(base)
    for key,value in patch.items():
        if key not in base:
            raise ValueError('Unknown setting: '+key)
        result[key]=copy.deepcopy(value) if key in ('monitors','window_sources','dialog_geometry') else (merge(base[key],value) if isinstance(base[key],dict) else value)
    return result


def validate(value):
    def number(n, lo, hi, integer=False):
        if isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or not lo<=n<=hi or (integer and int(n)!=n):
            raise ValueError(f'Expected number {lo}..{hi}')
    if value['ui']['mode'] not in ('user','streamer'): raise ValueError('Invalid UI mode')
    n=value['streamer']['target_latency_ms']
    if isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or not 0<=n<=5000 or int(n)!=n:
        value['streamer']['target_latency_ms']=2000
    else: value['streamer']['target_latency_ms']=int(n)
    if value['streamer']['output_size'] not in ('regions','1080p'): raise ValueError('Invalid output size')
    if value['ui_language'] not in ('auto',*LANGUAGES): raise ValueError('Invalid UI language')
    from .languages import source_languages,installed_ocr_languages
    if value['source_language'] not in dict(source_languages(installed_ocr_languages())) or value['target_language'] not in LANGUAGES: raise ValueError('Invalid translation language')
    if value['platform_profile'] not in value['profiles']: raise ValueError('Invalid platform profile')
    if value['translate_backend'] not in ('auto','google','google_cloud','deepl','microsoft','llm') or value['ocr_backend'] not in ('windows','tesseract'): raise ValueError('Invalid backend')
    if value['fallback_backend'] not in ('auto','none','google','google_cloud','deepl','microsoft','llm'): raise ValueError('Invalid fallback')
    for profile in value['profiles'].values():
        for key in ('process_pattern','title_pattern','window_title','window_process'):
            if not isinstance(profile[key],str) or len(profile[key])>500: raise ValueError('Invalid window match')
        re.compile(profile['process_pattern']); re.compile(profile['title_pattern'])
        region=profile['region']
        for key in ('x','y','w','h'): number(region[key],.001 if key in ('w','h') else 0,1)
        if region['x']+region['w']>1.000001 or region['y']+region['h']>1.000001: raise ValueError('Region outside window')
    number(value['stability_frames'],1,5,True); number(value['poll_interval_sec'],.1,1)
    if value['capture_mode'] not in ('window','monitor'): raise ValueError('Invalid capture mode')
    for key in ('experimental_single_frame','game_style_enabled','style_manual_override','translate_provider_explicit','allow_paid_auto','adaptive_sampling'):
        if not isinstance(value[key],bool): raise ValueError('Expected boolean')
    if value['stability_frames']==1 and not value['experimental_single_frame']: raise ValueError('N=1 requires experimental switch')
    number(value['style_size_ratio'],.4,1.)
    if not isinstance(value['selected_window'],str): raise ValueError('Invalid selected window')
    for sid,record in value['window_sources'].items():
        if not isinstance(sid,str) or not {'title','process','regions'}<=set(record) or set(record)-{'title','process','regions','hwnd','pid'}: raise ValueError('Invalid window source')
        if not all(isinstance(record[k],str) and len(record[k])<10000 for k in ('title','process')): raise ValueError('Invalid window identity')
        for identity in ('hwnd','pid'):
            if identity in record: number(record[identity],0,2**64-1,True)
        regions=record['regions']
        if len(regions)>3 or len({r['id'] for r in regions})!=len(regions): raise ValueError('Maximum 3 window regions')
        for r in regions:
            if set(r)!={'id','active','x','y','w','h'} or r['id'] not in ('1','2','3') or not isinstance(r['active'],bool): raise ValueError('Invalid window region')
            for k in ('x','y','w','h'): number(r[k],.001 if k in ('w','h') else 0,1)
            if r['x']+r['w']>1.000001 or r['y']+r['h']>1.000001: raise ValueError('Region outside client')
    number(value['preprocess']['contrast'],.1,10); number(value['preprocess']['scale'],1,4)
    if not isinstance(value['preprocess']['grayscale'],bool): raise ValueError('Invalid grayscale')
    o=value['overlay']
    for key,lo,hi in [('font_size_px',8,120),('font_weight',100,900),('outline_width_px',0,8),('offset_x_px',-2000,2000),('offset_y_px',-2000,2000)]: number(o[key],lo,hi,True)
    number(o['background_opacity'],0,1)
    for key in ('text_color','outline_color','background_color'):
        if not isinstance(o[key],str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',o[key]): raise ValueError('Invalid color')
    if o['align'] not in ('left','center','right') or o['vertical_align'] not in ('top','center','bottom'): raise ValueError('Invalid alignment')
    if not isinstance(o['font_family'],str) or not 0<len(o['font_family'])<150: raise ValueError('Invalid font')
    for val in (value['start_with_windows'],value['minimize_to_tray'],o['cover_enabled']):
        if not isinstance(val,bool): raise ValueError('Expected boolean')
    for key in ('italic','outline_enabled','background_enabled'):
        if not isinstance(o[key],bool): raise ValueError('Expected boolean')
    if o['mode'] not in ('cover','beside'): raise ValueError('Invalid overlay mode')
    if value['capture_mode']=='window' and o['mode']!='cover': raise ValueError('Window mode requires cover')
    if not isinstance(value['google_notice_seen'],bool): raise ValueError('Invalid notice')
    if not isinstance(value['selected_monitor'],str): raise ValueError('Invalid monitor')
    for mid,monitor in value['monitors'].items():
        if not isinstance(mid,str) or set(monitor)!={'name','device','rect','regions'}: raise ValueError('Invalid monitor')
        if not all(isinstance(monitor[k],str) for k in ('name','device')): raise ValueError('Invalid monitor metadata')
        if len(monitor['rect'])!=4: raise ValueError('Invalid monitor rectangle')
        for n in monitor['rect']: number(n,-100000,100000,True)
        if monitor['rect'][2]<=0 or monitor['rect'][3]<=0: raise ValueError('Invalid monitor size')
        regions=monitor['regions']
        if len(regions)>3 or len({r['id'] for r in regions})!=len(regions): raise ValueError('Maximum 3 unique regions per monitor')
        for r in regions:
            if set(r)!={'id','active','x','y','w','h'} or r['id'] not in ('1','2','3') or not isinstance(r['active'],bool): raise ValueError('Invalid region')
            for k in ('x','y','w','h'): number(r[k],.001 if k in ('w','h') else 0,1)
            if r['x']+r['w']>1.000001 or r['y']+r['h']>1.000001: raise ValueError('Region outside monitor')
    for name,g in value['ui']['dialog_geometry'].items():
        if name not in ('settings','style') or not isinstance(g,list) or len(g)!=4: raise ValueError('Invalid dialog geometry')
        for n in g: number(n,-100000,100000,True)
        if g[2]<=0 or g[3]<=0: raise ValueError('Invalid dialog size')
    p=value['providers']
    from urllib.parse import urlsplit
    endpoint=urlsplit(value['google_public_endpoint'])
    if endpoint.scheme!='https' or not endpoint.hostname or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment: raise ValueError('Invalid public Google endpoint')
    u=urlsplit(p['llm_url'])
    if u.username or u.password or u.query or u.fragment or not u.hostname: raise ValueError('Endpoint must not contain credentials or query')
    if u.scheme!='https' and not (u.scheme=='http' and u.hostname in ('localhost','127.0.0.1','::1')): raise ValueError('HTTPS required except loopback')
    from .providers import PRESETS
    if p['llm_preset'] not in PRESETS or not isinstance(p['llm_model'],str) or not 0<len(p['llm_model'])<200: raise ValueError('Invalid LLM configuration')
    if not re.fullmatch(r'[a-z0-9-]{0,60}',p['azure_region']): raise ValueError('Invalid Azure region')
    if value['update_repo'] and not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',value['update_repo']): raise ValueError('Expected owner/repository')
    if value['log_level'] not in ('DEBUG','INFO','WARNING','ERROR'): raise ValueError('Invalid log level')
    if value['deepl_key_ref']!='Dragon989.DragonLens.DeepL': raise ValueError('Invalid credential reference')
    return value


class Settings:
    def __init__(self, home=None):
        self.home=Path(home) if home else app_home()
        self.folder=self.home/'user_data'
        self.folder.mkdir(parents=True,exist_ok=True)
        self.path=self.folder/'settings.json'
        self.lock=threading.RLock()
        self.revision=0
        self.error=''
        self.editing=True
        self._saved=None
        self.value=copy.deepcopy(DEFAULTS)
        if self.path.exists():
            try:
                loaded=json.loads(self.path.read_text(encoding='utf-8'))
                loaded.pop('clear_after_sec',None)
                original_loaded=copy.deepcopy(loaded)
                overlay=loaded.setdefault('overlay',{})
                old_bold=overlay.pop('bold',loaded.pop('bold',None))
                if old_bold is not None: overlay['font_weight']=700 if old_bold else 400
                elif 'font_weight' not in overlay: overlay['font_weight']=400
                for key,lo,hi,default in [('outline_width_px',0,8,2)]:
                    n=overlay.get(key,default)
                    if isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or not lo<=n<=hi or int(n)!=n: overlay[key]=default
                ratio=loaded.get('style_size_ratio',.6)
                if isinstance(ratio,bool) or not isinstance(ratio,(int,float)) or not math.isfinite(ratio) or not .4<=ratio<=1.: loaded['style_size_ratio']=.6
                if loaded!=original_loaded:
                    import time
                    (self.folder/f'settings.migrated-{time.time_ns()}.json').write_text(json.dumps(original_loaded,ensure_ascii=False,indent=2),encoding='utf-8')
                # 2.2.0 could select a paid service merely because a key existed.
                # Preserve explicit user choices, retire that automatic selection.
                if not loaded.get('translate_provider_explicit',False) and loaded.get('translate_backend') in ('deepl','microsoft','llm'):
                    loaded['translate_backend']='google'
                if loaded.get('capture_mode','window')=='window': loaded.setdefault('overlay',{})['mode']='cover'
                loaded['poll_interval_sec']=min(1.,loaded.get('poll_interval_sec',.2))
                if loaded.get('stability_frames')==1: loaded.setdefault('experimental_single_frame',True)
                self.value=validate(merge(DEFAULTS,loaded))
            except (ValueError,TypeError,KeyError,AttributeError,re.error):
                # Preserve invalid settings for review; do not discard user data.
                import time
                self.path.rename(self.folder/f'settings.invalid-{time.time_ns()}.json')
                self.error='invalid_settings'
        else:
            self.import_legacy()
        if not self.path.exists(): self.save()
        self._saved=copy.deepcopy(self.value)
        self.ensure_glossary()

    def import_legacy(self):
        legacy=self.home/'config.yaml'
        if not legacy.exists(): return
        try:
            import yaml
            old=yaml.safe_load(legacy.read_text(encoding='utf-8')) or {}
            self.value['profiles']['xbox']['region']=old.get('ocr',{}).get('region',self.value['profiles']['xbox']['region'])
            self.value['preprocess'].update(old.get('ocr',{}).get('preprocess',{}))
            for key in ('font_family','font_size_px','font_weight','text_color','outline_color','outline_width_px','cover_enabled','align'):
                if key in old.get('overlay',{}): self.value['overlay'][key]=old['overlay'][key]
            self.value['overlay']['font_family']=self.value['overlay']['font_family'].split(',')[0].strip(' \"\'')
            self.value['stability_frames']=old.get('stability',{}).get('required_frames',2)
            self.value['translate_backend']=old.get('translate',{}).get('backend','google')
            self.value['legacy_imported']=True
            validate(self.value)
        except (ValueError,TypeError,KeyError,yaml.YAMLError):
            self.value=copy.deepcopy(DEFAULTS)

    def get(self):
        with self.lock: return copy.deepcopy(self.value)

    def begin_editing(self):
        """UI edits stay live in memory until an explicit save action."""
        with self.lock:
            if not self.editing:
                self._saved=copy.deepcopy(self.value); self.editing=True

    @staticmethod
    def _comparable(value):
        result=copy.deepcopy(value)
        # Window placement is presentation metadata, not a user setting edit.
        result['ui']['dialog_geometry']={}
        return result

    @property
    def dirty(self):
        with self.lock:
            return self._saved is not None and self._comparable(self.value)!=self._comparable(self._saved)

    def saved(self):
        with self.lock: return copy.deepcopy(self._saved or self.value)

    def discard(self):
        with self.lock:
            self.value=copy.deepcopy(self._saved); self.revision+=1; self.ensure_glossary()
            return self.get()

    def save(self,files=None,before_commit=None,on_failure=None,include_settings=True):
        """Stage and flush all files; settings.json is the final commit marker.

        Credentials are passed only as opaque callbacks, never as serialised data.
        All fallible external changes happen before the final JSON replacement.
        """
        with self.lock:
            value=validate(copy.deepcopy(self.value))
            targets={Path(p):text for p,text in (files or {}).items()}
            targets.pop(self.path,None)
            if include_settings: targets[self.path]=json.dumps(value,ensure_ascii=False,indent=2)
            staged={}; backups={}; replaced=[]; external_started=False
            def temporary(path,data):
                fd,name=tempfile.mkstemp(prefix='.'+path.name+'-',suffix='.tmp',dir=path.parent)
                name=Path(name)
                try:
                    with os.fdopen(fd,'wb') as handle:
                        handle.write(data); handle.flush(); os.fsync(handle.fileno())
                except BaseException:
                    name.unlink(missing_ok=True); raise
                return name
            try:
                for path,text in targets.items():
                    if path.parent.resolve()!=self.folder.resolve(): raise ValueError('Invalid settings file')
                    staged[path]=temporary(path,text.encode('utf-8'))
                    backups[path]=temporary(path,path.read_bytes()) if path.exists() else None
                if before_commit:
                    external_started=True; before_commit()
                for path,temp in staged.items():
                    os.replace(temp,path); replaced.append(path)
            except BaseException:
                for path in reversed(replaced):
                    backup=backups[path]
                    if backup is None: path.unlink(missing_ok=True)
                    else: os.replace(backup,path)
                if external_started and on_failure: on_failure()
                raise
            finally:
                for path in [*staged.values(),*backups.values()]:
                    if path:
                        try: path.unlink(missing_ok=True)
                        except OSError: pass
            if include_settings: self._saved=copy.deepcopy(value)

    def update(self,patch):
        with self.lock:
            value=validate(merge(self.value,patch))
            self.value=value
            self.revision+=1
            self.ensure_glossary()
            return self.get()

    def glossary_path(self, value=None):
        c=value or self.get()
        return self.folder/f'glossary.{c["source_language"]}-{c["target_language"]}.txt'

    def ensure_glossary(self):
        file=self.glossary_path()
        if not file.exists():
            original=self.home/'glossary.txt'
            content=original.read_text(encoding='utf-8-sig') if original.exists() and file.name=='glossary.en-hu.txt' else '# pre|source|replacement\n# post|translation|replacement\n'
            file.write_text(content,encoding='utf-8')

    def remember_monitors(self,monitors):
        c=self.get(); records=copy.deepcopy(c['monitors'])
        for m in monitors:
            old=records.get(m.id,{})
            records[m.id]={'name':m.name,'device':m.device,'rect':list(m.rect),'regions':old.get('regions',[])}
        patch={'monitors':records}
        if not c['selected_monitor'] and monitors: patch['selected_monitor']=monitors[0].id
        if records!=c['monitors'] or len(patch)>1: self.update(patch)

    def add_region(self,monitor_id):
        c=self.get(); regions=c['monitors'][monitor_id]['regions']
        if len(regions)>=3: raise ValueError('Maximum 3 regions per monitor')
        identifier=next(str(i) for i in range(1,4) if str(i) not in {r['id'] for r in regions})
        roi=c['profiles'][c['platform_profile']]['region']
        regions.append(dict(id=identifier,active=True,**roi))
        self.update({'monitors':c['monitors']}); return identifier

    def change_region(self,monitor_id,region_id,patch=None,delete=False):
        c=self.get(); regions=c['monitors'][monitor_id]['regions']
        for r in list(regions):
            if r['id']==region_id:
                if delete: regions.remove(r)
                else: r.update(patch or {})
        self.update({'monitors':c['monitors']})

    def select_window(self,window):
        # HWND+PID is the live identity. Reuse explicitly reselected legacy regions,
        # but never infer a source by its title at runtime.
        c=self.get(); records=c['window_sources']
        sid=next((key for key,r in records.items() if r.get('hwnd')==window.hwnd and r.get('pid')==window.pid),None)
        if sid is None:
            selected=records.get(c['selected_window'])
            if selected and 'hwnd' not in selected and selected['process'].casefold()==window.process.casefold(): sid=c['selected_window']
            else:
                import uuid
                sid=uuid.uuid4().hex[:24]
        regions=records.get(sid,{}).get('regions',[])
        records[sid]={'process':window.process,'title':window.title,'hwnd':window.hwnd,'pid':window.pid,'regions':regions}
        self.update({'selected_window':sid,'window_sources':records}); return sid

    def region_store(self,c=None):
        c=c or self.get()
        return ('monitors',c['selected_monitor']) if c['capture_mode']=='monitor' else ('window_sources',c['selected_window'])

    def add_source_region(self):
        c=self.get(); store,sid=self.region_store(c)
        if store=='monitors': return self.add_region(sid)
        regions=c[store][sid]['regions']
        if len(regions)>=3: raise ValueError('Maximum 3 regions')
        identifier=next(str(i) for i in range(1,4) if str(i) not in {r['id'] for r in regions})
        regions.append(dict(id=identifier,active=True,**c['profiles'][c['platform_profile']]['region']))
        self.update({store:c[store]}); return identifier

    def change_source_region(self,rid,patch=None,delete=False):
        c=self.get(); store,sid=self.region_store(c)
        if store=='monitors': return self.change_region(sid,rid,patch,delete)
        for r in list(c[store][sid]['regions']):
            if r['id']==rid:
                if delete: c[store][sid]['regions'].remove(r)
                else: r.update(patch or {})
        self.update({store:c[store]})
