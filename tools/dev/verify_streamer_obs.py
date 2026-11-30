"""Opt-in owned OBS recording, reversible portable config; NEVER starts a stream.

The user authorized this test on 2026-11-25. Production has no OBS control code.
Real WGC/OCR/pipeline and two OBS Window Captures; deterministic translation only.
"""
from pathlib import Path
import os,sys,json,time,ctypes,subprocess,uuid,hashlib,shutil
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths
prepare_paths(root)
out=root/'.tools/native-verification/2.3.0/obs'; out.mkdir(parents=True,exist_ok=True)
EN=['Keep the door closed.','We must leave this place.','Follow the road to the river.']
HU=['Tartsd csukva az ajtót.','El kell hagynunk ezt a helyet.','Kövesd az utat a folyóig.']

def write(path,value):
    temp=path.with_suffix('.tmp'); temp.write_text(json.dumps(value,indent=2),encoding='utf-8'); os.replace(temp,path)

def fixture(run):
    from PySide6.QtWidgets import QApplication,QWidget
    from PySide6.QtCore import Qt,QTimer,QRectF
    from PySide6.QtGui import QPainter,QColor,QFont
    from dragonlens.settings import Settings
    from dragonlens.monitor_runtime import DesktopRuntime,LogTail
    from dragonlens import monitor_runtime
    from dragonlens.desktop_ui import MainWindow
    from dragonlens.translate import GoogleBackend
    from dragonlens.windows import enumerate_windows,client_rect,position_overlay
    from dragonlens.monitors import enumerate_monitors
    app=QApplication([]); began=time.monotonic(); events=[]; records=[]; local=[]; index=-1
    monitor=enumerate_monitors()[0]; mx,my,mw,mh=monitor.rect
    class Scene(QWidget):
        def __init__(self):
            super().__init__(None,Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
            self.setWindowTitle('DragonLens Streamer Test Game'); self.current=-1; self.last_painted=-2
        def paintEvent(self,event):
            p=QPainter(self); p.fillRect(self.rect(),QColor('#25354C')); d=self.devicePixelRatioF(); p.scale(1/d,1/d)
            if self.current>=0:
                p.fillRect(QRectF(20,20,120,90),QColor(['#C82828','#28C828','#2828C8'][self.current]))
                font=QFont('Arial'); font.setPixelSize(34); p.setFont(font); p.setPen(Qt.GlobalColor.white)
                p.drawText(QRectF(30,300,840,100),Qt.AlignmentFlag.AlignCenter,EN[self.current])
            p.end()
            if self.current!=self.last_painted:
                events.append(dict(index=self.current,paint_ts=time.monotonic())); self.last_painted=self.current
    source=Scene(); source.show(); position_overlay(int(source.winId()),(mx+40,my+40,900,430))
    settings=Settings(root/'.runtime/streamer-obs'/run.name)
    settings.update({'ui_language':'hu','ui':{'mode':'streamer'},'google_notice_seen':True,
        'translate_backend':'google','translate_provider_explicit':True,'capture_mode':'window',
        'window_sources':{},'selected_window':'','poll_interval_sec':.2,'stability_frames':2,
        'game_style_enabled':False,'style_manual_override':True,'streamer':{'target_latency_ms':2000,'output_size':'1080p' if '--fixed' in sys.argv else 'regions'},
        'overlay':{'font_family':'Arial','font_size_px':34,'font_weight':400,'mode':'cover','background_opacity':1.}})
    settings.glossary_path().write_text('# owned fixture\n',encoding='utf-8')
    def translated(self,text):
        time.sleep(.08)
        for en,hu in zip(EN,HU):
            if en.rstrip('.') in text: return hu
        raise ValueError('Unexpected fixture OCR')
    GoogleBackend.translate=translated
    monitor_runtime.enumerate_windows=lambda:enumerate_windows(exclude_own=False)
    runtime=DesktopRuntime(settings); window=MainWindow(settings,runtime,LogTail()); window.show()
    window.move(round((mx+mw-510)/window.devicePixelRatioF()),round((my+30)/window.devicePixelRatioF()))
    original=runtime.rendered
    def local_paint(key,generation,started):
        original(key,generation,started); s=runtime.snapshot()['regions'].get(key,{})
        if s.get('translation') in HU and not any(r['generation']==generation for r in local):
            local.append(dict(index=HU.index(s['translation']),generation=generation,paint_ts=time.monotonic(),capture_ts=s['capture_ts']))
    runtime.rendered=local_paint
    def output_paint(token):
        for key,item in window.output.items.items():
            if item.get('translation') not in HU: continue
            i=HU.index(item['translation'])
            if any(r['index']==i for r in records): continue
            s=runtime.snapshot()['regions'][key]
            records.append(dict(index=i,paint_ts=time.monotonic(),capture_ts=s['capture_ts'],latency_ms=(time.monotonic()-s['capture_ts'])*1000))
            QTimer.singleShot(50,lambda j=i:window.output.grab().save(str(run/f'output-{j}.png')))
    window.output.painted.connect(output_paint)
    state={'setup':False,'ready':False,'go':None}
    def tick():
        if not state['setup']:
            chosen=next((w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(source.winId())),None)
            if not chosen: return
            settings.select_window(chosen); rid=settings.add_source_region()
            settings.change_source_region(rid,dict(x=30/900,y=300/430,w=840/900,h=100/430))
            runtime.clear_cache_event.set(); runtime.start(); window.open_output()
            if '--fixed' not in sys.argv: position_overlay(int(window.output.winId()),(mx+40,my+mh-180,840,100))
            state['setup']=True
        if not state['ready'] and runtime.window_capture and runtime.window_capture.latest()[0] is not None:
            def obs_id(widget):
                from ctypes import wintypes
                api=ctypes.windll.user32; api.GetClassNameW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
                buf=ctypes.create_unicode_buffer(512); api.GetClassNameW(int(widget.winId()),buf,512)
                return widget.windowTitle()+':'+buf.value+':'+Path(sys.executable).name
            write(run/'ready.json',dict(game_window=obs_id(source),output_window=obs_id(window.output),client=client_rect(int(source.winId())),roi=[30,300,840,100],pid=os.getpid()))
            state['ready']=True
        if (run/'go').exists() and state['go'] is None: state['go']=time.monotonic()
        if state['go'] is not None:
            i=min(2,int((time.monotonic()-state['go'])/4))
            if i!=source.current: source.current=i; source.update()
        write(run/'native.json',dict(events=events,local=local,output=records,translation_transport='deterministic owned fixture',latency_ms=2000))
        if (run/'stop').exists() or time.monotonic()-began>120:
            window.grab().save(str(run/'streamer-main.png')); runtime.shutdown(); window.quit(); source.hide(); app.quit()
    timer=QTimer(); timer.timeout.connect(tick); timer.start(50)
    sys.exit(app.exec())

if '--fixture' in sys.argv: fixture(Path(sys.argv[-1])); raise SystemExit()

import psutil
portable=root/'.tools/obs-portable'; obs_exe=portable/'bin/64bit/obs64.exe'
assert obs_exe.exists()
assert not any(p.info['name']=='obs64.exe' and p.info['exe'] and Path(p.info['exe']).resolve()==obs_exe.resolve() for p in psutil.process_iter(['name','exe'])), 'Portable test OBS already running; not touched'
run=out/('run-'+uuid.uuid4().hex[:8]); run.mkdir()
config=portable/'config'; backup=portable/('config-backup-streamer-'+uuid.uuid4().hex[:8])
def manifest(path): return {str(f.relative_to(path)):hashlib.sha256(f.read_bytes()).hexdigest() for f in path.rglob('*') if f.is_file()} if path.exists() else {}
before=manifest(config); obs=None; scene=None; result={'passed':False,'stream_started':False,'obs_websocket_used':False,'run':str(run)}
def wait(fn,timeout=35):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        value=fn()
        if value: return value
        time.sleep(.2)
    raise TimeoutError('Owned test prerequisite')
def stop(process):
    if process and process.poll() is None:
        # WM_CLOSE lets OBS finalize recording; no global keys or user windows touched.
        from ctypes import wintypes
        user=ctypes.windll.user32
        user.PostMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
        callback=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        def visit(hwnd,unused):
            pid=wintypes.DWORD(); user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            if pid.value==process.pid: user.PostMessageW(hwnd,0x10,0,0)
            return True
        user.EnumWindows(callback(visit),0)
        try: process.wait(timeout=8)
        except subprocess.TimeoutExpired: process.terminate(); process.wait(timeout=5)
try:
    scene=subprocess.Popen([sys.executable,__file__,*(['--fixed'] if '--fixed' in sys.argv else []),'--fixture',str(run)],cwd=root,creationflags=subprocess.CREATE_NO_WINDOW)
    ready=wait(lambda:json.loads((run/'ready.json').read_text()) if (run/'ready.json').exists() else None)
    if config.exists(): config.rename(backup)
    cfg=config/'obs-studio'; profile=cfg/'basic/profiles/DragonLensStreamTest'; scenes=cfg/'basic/scenes'
    profile.mkdir(parents=True); scenes.mkdir(parents=True)
    general='[General]\nFirstRun=false\nLicenseAccepted=true\nEnableAutoUpdates=false\nLastVersion=553648896\n[Basic]\nProfile=DragonLensStreamTest\nProfileDir=DragonLensStreamTest\nSceneCollection=DragonLensStreamTest\nSceneCollectionFile=DragonLensStreamTest\n[BasicWindow]\nPreviewEnabled=false\n'
    for name in ('global.ini','user.ini'): (cfg/name).write_text(general,encoding='utf-8')
    (profile/'basic.ini').write_text(f'''[General]
Name=DragonLensStreamTest
[Video]
BaseCX=900
BaseCY=430
OutputCX=900
OutputCY=430
FPSType=0
FPSCommon=30
ColorFormat=NV12
ColorSpace=709
ColorRange=Partial
[Output]
Mode=Simple
[SimpleOutput]
FilePath={run.as_posix()}
RecFormat=mkv
RecFormat2=mkv
RecQuality=Small
RecEncoder=x264
UseAdvanced=false
Preset=veryfast
[Audio]
SampleRate=48000
ChannelSetup=Stereo
DesktopDevice1=disabled
AuxDevice1=disabled
''',encoding='utf-8')
    sources=[]; items=[]
    fixed='--fixed' in sys.argv
    for name,window,x,y in [('Game',ready['game_window'],0,0),('Translation',ready['output_window'],0 if fixed else 30,0 if fixed else 300)]:
        uid=str(uuid.uuid4()); source={'name':name,'uuid':uid,'id':'window_capture','versioned_id':'window_capture',
            'settings':{'window':window,'method':2,'priority':0,'cursor':False,'client_area':True,'capture_audio':False,'force_sdr':True},'mixers':0}
        if name=='Game': source['filters']=[{'name':f'Render Delay {i+1}','id':'gpu_delay','versioned_id':'gpu_delay','settings':{'delay_ms':500},'enabled':True} for i in range(4)]
        scale={'x':900/1920,'y':430/1080} if fixed and name=='Translation' else {'x':1.,'y':1.}
        sources.append(source); items.append({'name':name,'source_uuid':uid,'visible':True,'locked':True,'rot':0.,'pos':{'x':float(x),'y':float(y)},'scale':scale,'align':5,'bounds_type':0,'bounds_align':0,'bounds':{'x':0.,'y':0.}})
    sources.append({'name':'Streamer','uuid':str(uuid.uuid4()),'id':'scene','versioned_id':'scene','settings':{'items':items},'mixers':0})
    write(scenes/'DragonLensStreamTest.json',{'name':'DragonLensStreamTest','current_scene':'Streamer','current_program_scene':'Streamer','scene_order':[{'name':'Streamer'}],'sources':sources,'groups':[],'transitions':[],'transition_duration':300,'quick_transitions':[],'saved_projectors':[]})
    ws=cfg/'plugin_config/obs-websocket'; ws.mkdir(parents=True); write(ws/'config.json',{'server_enabled':False,'first_load':False})
    env=dict(os.environ); env['APPDATA']=str(cfg/'roaming'); env['LOCALAPPDATA']=str(cfg/'local')
    obs=subprocess.Popen([str(obs_exe),'--multi','--portable','--profile','DragonLensStreamTest','--collection','DragonLensStreamTest','--startrecording','--minimize-to-tray','--disable-shutdown-check','--disable-updater'],cwd=obs_exe.parent,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    movie=wait(lambda:next(iter(run.glob('*.mkv')),None),45)
    time.sleep(4); (run/'go').touch(); time.sleep(15)
    stop(obs); obs=None; (run/'stop').touch(); scene.wait(timeout=15); scene=None
    import cv2,numpy as np
    native=json.loads((run/'native.json').read_text()); result['native']=native
    templates=[]
    for i in range(3):
        image=cv2.imread(str(run/f'output-{i}.png')); assert image is not None,'Missing native output reference'
        if fixed: image=cv2.resize(image,(900,430))[300:400,30:870]
        templates.append((image.min(axis=2)>210).astype('uint8')*255)
    video=cv2.VideoCapture(str(movie)); fps=video.get(cv2.CAP_PROP_FPS); rows=[]; n=0
    while True:
        ok,frame=video.read()
        if not ok: break
        bgr=frame[40:70,40:70].mean(axis=(0,1)); dominant=int(np.argmax(bgr)); game={2:0,1:1,0:2}[dominant] if max(bgr)-min(bgr)>70 else -1
        roi=frame[300:400,30:870]; mask=(roi.min(axis=2)>210).astype('uint8')*255
        scores=[float(cv2.matchTemplate(mask,t,cv2.TM_CCOEFF_NORMED)[0,0]) for t in templates]
        translated=int(np.argmax(scores)) if max(scores)>.78 else -1
        rows.append(dict(t=n/fps,game=game,translation=translated,score=max(scores))); n+=1
        if game==2 and translated==2: cv2.imwrite(str(run/'recorded-match.png'),frame)
    video.release(); write(run/'frame-analysis.json',rows)
    transitions=[]
    for i in range(3):
        g=next((r['t'] for r in rows if r['game']==i),None); t=next((r['t'] for r in rows if r['translation']==i),None)
        transitions.append(dict(index=i,game_sec=g,translation_sec=t,delta_ms=round((t-g)*1000,1) if t is not None and g is not None else None))
    result.update(recording=str(movie),frames=n,fps=fps,transitions=transitions,output_size='1080p' if fixed else 'regions',
        source='two real WGC Window Capture sources, game Render Delay 4 x 500 ms',translation_transport='deterministic owned fixture (not live provider latency)')
    result['passed']=len(native['output'])==3 and len(native['local'])==3 and all(abs(r['latency_ms']-2000)<100 for r in native['output']) and all(r['delta_ms'] is not None and abs(r['delta_ms'])<400 for r in transitions)
except Exception as exc:
    result['error']=type(exc).__name__+': '+str(exc)
finally:
    stop(obs)
    if scene and scene.poll() is None:
        (run/'stop').touch()
        try: scene.wait(timeout=10)
        except subprocess.TimeoutExpired: stop(scene)
    # Preserve evidence, restore the entire original portable config byte-for-byte.
    if backup.exists():
        if config.exists(): config.rename(run/'test-obs-config')
        backup.rename(config)
    result['original_obs_config_restored']=manifest(config)==before
    result['passed']=result['passed'] and result['original_obs_config_restored']
    write(run/'result.json',result); write(out/('result-fixed.json' if '--fixed' in sys.argv else 'result.json'),result)
print(json.dumps(result,ensure_ascii=True,indent=2)); raise SystemExit(0 if result['passed'] else 1)
