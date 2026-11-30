"""Real service/WGC/OCR/native-overlay latency; only owned synthetic subtitles.

Never logs HTTP parameters, headers, credentials, browser content or raw exceptions.
Product modules and user settings/cache remain unchanged. No mocked translations.
"""
from pathlib import Path
import copy,ctypes,json,statistics,sys,threading,time
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths,ASSETS
prepare_paths(root)
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from PySide6.QtCore import QTimer,Qt
from dragonlens.settings import Settings
from dragonlens.credentials import read_key
from dragonlens.providers import credential_target
from dragonlens.monitor_runtime import DesktopRuntime,LogTail
from dragonlens.desktop_ui import MainWindow
from dragonlens import monitor_runtime,http_sessions
from dragonlens.google_public import public_google
from dragonlens.translation_errors import sanitize
from dragonlens.windows import enumerate_windows,client_rect
from dragonlens.monitors import enumerate_monitors
from dragonlens.dxgi import DesktopCapture,compositor_flush
from dragonlens.version import VERSION
from source_fixture import Source,TEXTS
import numpy as np

clock=time.perf_counter
try: local_zone=ZoneInfo('Europe/Budapest')
except Exception: local_zone=timezone(timedelta(hours=1))  # CET: this November 2026 test.
stamp=datetime.now(local_zone).strftime('%Y-%m-%d_%H-%M-%S')
output=root/'.tools/native-verification'/('translator-latency-'+stamp);output.mkdir(parents=True)
settings=Settings(root/'.runtime'/('translator-latency-'+stamp))
saved=Settings(root).get(); key=read_key(credential_target('deepl',saved['providers']))
credentials={'deepl_present':bool(key),'deepl_type':('free' if key.endswith(':fx') else 'pro') if key else 'none',
             'google_cloud_present':bool(read_key(credential_target('google_cloud',saved['providers'])))}
del key
settings.update({'ui_language':'hu','google_notice_seen':True,'capture_mode':'window','window_sources':{},'selected_window':'',
 'source_language':'en','target_language':'hu','providers':saved['providers'],'google_public_endpoint':saved['google_public_endpoint'],
 'translate_provider_explicit':True,'allow_paid_auto':False,'minimize_to_tray':False,
 'poll_interval_sec':.2,'stability_frames':2,'game_style_enabled':False,'style_manual_override':True,
 'overlay':{'font_family':'Arial','font_size_px':34,'font_weight':400,'mode':'cover','background_opacity':1.}})
settings.glossary_path().write_text('# Empty benchmark glossary\n',encoding='utf-8')
app=QApplication([])
for font in ASSETS.glob('*.ttf'):QFontDatabase.addApplicationFont(str(font))
TEXTS[:]=['','','']
trial=None; source_paint=None
class Scene(Source):
    def paintEvent(self,event):
        global source_paint
        super().paintEvent(event)
        if trial and source_paint is None and TEXTS[0]: source_paint=clock()
monitor=enumerate_monitors()[0];source=Scene(monitor);source.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.WindowStaysOnTopHint)
source.setWindowTitle('DragonLens owned translator benchmark');source.show()
monitor_runtime.enumerate_windows=lambda:enumerate_windows(exclude_own=False)
runtime=DesktopRuntime(settings);window=MainWindow(settings,runtime,LogTail());window.show()
requests_log=[];provider_counts={};network_lock=threading.Lock();original_get=http_sessions.get;original_post=http_sessions.post
def transport(original):
    def call(provider,url,**kwargs):
        entry={'trial_id':trial['id'] if trial else None,'provider':provider,'started':clock()}
        with network_lock:
            provider_counts[provider]=provider_counts.get(provider,0)+1
            entry['provider_request_index']=provider_counts[provider]
        if provider not in ('google','google_cloud','deepl'):raise RuntimeError('Unexpected benchmark provider')
        try:
            response=original(provider,url,**kwargs);entry['http_status']=response.status_code;return response
        except Exception as exc:
            error=sanitize(exc,provider,'benchmark');entry.update(http_status=error.status,reason=error.reason);raise
        finally:
            entry['duration_ms']=round((clock()-entry.pop('started'))*1000,2)
            with network_lock:requests_log.append(entry)
    return call
http_sessions.get=transport(original_get);http_sessions.post=transport(original_post)
results=[];phases=[];original_rendered=runtime.rendered
def rendered(key,generation,began):
    original_rendered(key,generation,began)
    if not trial or trial.get('paint_at'):return
    state=runtime.snapshot()['regions'].get(key)
    overlay=window.overlays.get(key)
    if state and state['generation']==generation and state['translation'] and overlay and overlay.isVisible():
        trial.update(paint_at=clock(),state=copy.deepcopy(state),overlay_visible=True,translation=state['translation'])
runtime.rendered=rendered
sentences=['Keep your voice down. Someone is outside.','We should leave before the guards return.','There is another road through the forest.']
tasks=[]
for mode in ('deepl','google','auto'):
    for i,text in enumerate(sentences):tasks.append((mode,'network',i+1,text))
    tasks.append((mode,'cache',1,sentences[0]))
current_mode=None;mode_failed=False;phase='setup';deadline=clock()+200;next_at=0;trial_index=0;visual_done=threading.Event()

def confirm_pixels(state,translation,identifier):
    camera=None
    try:
        ctypes.windll.ole32.CoInitializeEx(None,0);camera=DesktopCapture(monitor);compositor_flush();desktop=camera.grab(timeout=.1)
        raw=runtime.window_capture.latest()[0] if runtime.window_capture else None;client=client_rect(int(source.winId()))
        if desktop is None or raw is None or not client:raise RuntimeError('No comparison frame')
        x,y,w,h=state['rect'];cx,cy,_,_=client
        a=np.asarray(raw.crop((x-cx,y-cy,x-cx+w,y-cy+h))).astype(float)
        b=np.asarray(desktop.crop((x-monitor.rect[0],y-monitor.rect[1],x-monitor.rect[0]+w,y-monitor.rect[1]+h))).astype(float)
        trial['pixel_change_fraction']=round(float((np.abs(a-b).max(axis=2)>20).mean()),4)
        trial['desktop_pixels_changed']=trial['pixel_change_fraction']>.002
        trial['pixel_confirmation_ms']=round((clock()-source_paint)*1000,2)
        x,y,w,h=client;desktop.crop((x-monitor.rect[0],y-monitor.rect[1],x-monitor.rect[0]+w,y-monitor.rect[1]+h)).save(output/(identifier+'-screen.png'))
    except Exception as exc:trial['pixel_check_error']=type(exc).__name__
    finally:
        if camera:camera.close()
        ctypes.windll.ole32.CoUninitialize();visual_done.set()

def finish_trial(error=None):
    global trial,phase,next_at,mode_failed
    s=trial.get('state') or next(iter(runtime.snapshot()['regions'].values()),{})
    item={k:trial[k] for k in ('id','mode','kind','number','source_text','paint_at','overlay_visible','translation','desktop_pixels_changed','pixel_change_fraction','pixel_confirmation_ms','pixel_check_error') if k in trial}
    with network_lock:item['http_calls']=[e for e in requests_log if e['trial_id']==trial['id']]
    item['selected_provider']=runtime.router.active;item['cache_hit']=s.get('cache_hit',False);item['stage_ms']=copy.deepcopy(s.get('timings',{}))
    item['ocr_text']=s.get('ocr_text','');item['pipeline_to_translation_ms']=s.get('latency_ms')
    item['ocr_engine']=s.get('ocr_engine','')
    item['success']=bool(trial.get('paint_at') and trial.get('overlay_visible'))
    if item['success']:
        item['text_paint_to_overlay_paint_ms']=round((item.pop('paint_at')-source_paint)*1000,2)
        item['text_request_to_overlay_paint_ms']=round((trial['paint_at']-trial['requested_at'])*1000,2)
    else:
        item['failure_after_ms']=round((clock()-trial['requested_at'])*1000,2)
        item['error']={'http_status':getattr(error,'status',None),'reason':getattr(error,'reason',type(error).__name__)}
        item['backoff_remaining_sec']=round(runtime.router.status()['remaining'],1);mode_failed=True
    results.append(item);print(json.dumps({'mode':item['mode'],'kind':item['kind'],'success':item['success'],
      'provider':item['selected_provider'],'latency_ms':item.get('text_paint_to_overlay_paint_ms'),'error':item.get('error')},ensure_ascii=True),flush=True)
    TEXTS[0]='';source.update();trial=None;phase='blank';next_at=clock()+.8

def finalize(reason='complete'):
    runtime.stop()
    report={'version':VERSION,'time_local':stamp,'timezone':'Europe/Budapest','reason':reason,
      'measurement':'source Qt paint end to first visible native overlay Qt paint end; not hardware photon latency',
      'network_mocked':False,'capture':'real WGC, owned synthetic window','ocr':'Windows OCR','source':'en','target':'hu',
      'benchmark_clock':vars(time.get_clock_info('perf_counter')),'product_stage_clock':vars(time.get_clock_info('monotonic')),
      'poll_interval_sec':.2,'stable_frames':2,'auto_paid_allowed':False,'credentials':credentials,'results':results,'waiting':phases}
    (output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    write_log(report)
    print('REPORT '+str(output/'results.json'),flush=True)
    runtime.shutdown();window.quit();source.close();app.quit()

def write_log(report):
    lines=['DRAGONLENS '+VERSION+' – CLAUDE FORDÍTÁSI SEBESSÉG TESZTNAPLÓ',stamp+' Europe/Budapest','',
      'Valódi hálózati mérés, nincs mock vagy előre feltöltött fordítás. Saját tesztablak, EN→HU.',
      'A fő idő az angol szöveg Qt-kirajzolásának végétől a magyar overlay első natív Qt paint végéig tart.',
      'A DWM/monitor fizikai fotonidejét nem méri. Külön DXGI-pixelvizsgálat igazolja a képernyőkép változását.',
      'WGC, Windows OCR, 0,2 s mintavétel, N=2; egy régió; Arial34, fix kézi stílus.',
      'Nagy felbontású QueryPerformanceCounter időalap; a termék saját stádiumai GetTickCount64 alapúak (~15,625 ms).',
      'A capture/OCR indulását üres képpel melegítjük. Új HTTP-session az első szolgáltatói híváskor van, nem minden módnál.',
      'Három külön mondat/mód, utána az első mondat cache-ből. Hiba után a hátralevő eseteket kihagyjuk.',
      'A cache izolált, módváltáskor törölve. A felhasználói cache és beállítások nem változtak.',
      'Auto: fizetős automatizmus KI, a tényleges szolgáltató külön szerepel. A szolgáltatói cooldownot kivárjuk.',
      'Sorrend: DeepL, Google, Auto. Auto a Google már létező sessionjét és ugyanazokat a mondatokat használja.',
      'A szolgáltató saját cache-e, DNS/TLS/TCP állapota és hálózati ingadozása nem kontrollált. Ez nem független motor-rangsor.',
      'A napló csak saját tesztmondatokat tartalmaz; nincs kulcs, hitelesítési fejléc, privát ablakcím vagy URL.','']
    for mode,title in [('deepl','DEEPL'),('google','GOOGLE PUBLIKUS / INGYENES'),('auto','AUTO')]:
        lines.append(title)
        samples=[r for r in results if r['mode']==mode]
        for r in samples:
            if r.get('skipped'):
                lines.append('  Kihagyva: '+r['reason']);continue
            if r['success']:
                net=sum(e['duration_ms'] for e in r['http_calls'])
                lines.append(f"  {r['kind']} #{r['number']}: teljes {r['text_paint_to_overlay_paint_ms']} ms; HTTP {net:.2f} ms; cache={r['cache_hit']}; szolgáltató={r['selected_provider']}; képernyőpixel-igazolás={r.get('desktop_pixels_changed',False)}")
                lines.append('    EN: '+r['source_text']+' | HU: '+r['translation'])
                lines.append('    HTTP: '+json.dumps(r['http_calls'],ensure_ascii=False))
                lines.append('    Stádiumok ms: '+json.dumps(r['stage_ms'],ensure_ascii=False))
            else:lines.append(f"  NEM SIKERÜLT: {r['error']}; hibáig {r['failure_after_ms']} ms; tényleges HTTP-hívás={len(r['http_calls'])}; cooldown={r['backoff_remaining_sec']} s. Nincs fordítás és nincs megjelenítési idő.")
        for kind in ('network','cache'):
            values=[r['text_paint_to_overlay_paint_ms'] for r in samples if r.get('success') and r.get('kind')==kind]
            if values:lines.append(f'  {kind}: n={len(values)}, medián={statistics.median(values):.2f} ms, min={min(values):.2f}, max={max(values):.2f}.')
        lines.append('')
    lines+=['Nem sikeres esetnél a hiba válaszideje nem fordítási késleltetés. A cache nem hálózati mérés.',
      'Az Auto sebessége az aktív szolgáltató sebessége; nem önálló fordítómotor.',
      'Részletes JSON és saját tesztképek: '+str(output),'A termék forrása és az EXE változatlan.']
    (root/'CLAUDE_FORDITASI_SEBESSEG_TESZT.log').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def tick():
    global trial,current_mode,mode_failed,phase,next_at,source_paint,trial_index
    if clock()>deadline:finalize('overall_timeout');return
    if phase=='setup':return
    if trial:
        state=runtime.snapshot()
        if trial.get('paint_at'):
            if not trial.get('checking'):
                trial['checking']=True;visual_done.clear()
                threading.Thread(target=confirm_pixels,args=(trial['state'],trial['translation'],trial['id']),daemon=True).start()
            elif visual_done.is_set():finish_trial()
        elif state.get('error'):finish_trial(state['error'])
        elif clock()-trial['requested_at']>18:finish_trial(TimeoutError())
        return
    if clock()<next_at:return
    if not tasks:finalize();return
    mode,kind,number,text=tasks[0]
    if mode!=current_mode:
        runtime.stop()
        if runtime.processing:next_at=clock()+.1;return
        remaining=public_google.status()['remaining'] if mode in ('google','auto') else 0
        if remaining>0:
            if phase!='cooldown':phases.append({'mode':mode,'wait_sec':round(remaining,1)});print('WAIT '+mode+' '+str(round(remaining,1)),flush=True)
            phase='cooldown';next_at=clock()+min(1,remaining+.05);return
        current_mode=mode;mode_failed=False
        if mode=='deepl' and not credentials['deepl_present']:
            results.append({'mode':mode,'skipped':True,'reason':'Nincs mentett DeepL-kulcs.'});tasks[:]=[t for t in tasks if t[0]!=mode];return
        settings.update({'translate_backend':mode});runtime.translator.clear();runtime.start();phase='warmup';next_at=clock()+1.2;return
    if mode_failed:tasks.pop(0);return
    if phase=='warmup' and not any(s.get('ocr_engine') for s in runtime.snapshot()['regions'].values()):next_at=clock()+.1;return
    tasks.pop(0);trial_index+=1;source_paint=None
    trial={'id':mode+'-'+kind+'-'+str(number),'mode':mode,'kind':kind,'number':number,'source_text':text,'requested_at':clock()}
    TEXTS[0]=text;source.update();phase='measure'

def setup():
    global phase
    rect=client_rect(int(source.winId()));w=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(source.winId()))
    settings.select_window(w);rid=settings.add_source_region();settings.change_source_region(rid,dict(x=15/rect[2],y=30/rect[3],w=(rect[2]-30)/rect[2],h=125/rect[3]))
    phase='blank'
timer=QTimer();timer.timeout.connect(tick);timer.start(20);QTimer.singleShot(500,setup)
sys.exit(app.exec())
