"""Record only the synthetic demo rectangle with portable OBS Display Capture.

No OBS WebSocket, browser, user profile, microphone or streaming service is used.
The isolated test OBS is stopped after a short Matroska capture; MKV retains
decodable frames without finalization. All test-owned processes are cleaned up.
"""
from pathlib import Path
import ctypes
from ctypes import wintypes
import json
import os
import subprocess
import sys
import time
import uuid
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from dragonlens.version import VERSION
from dragonlens.paths import prepare_paths
from dragonlens.windows import enumerate_windows,_user32,window_rect
from dragonlens.ocr import WindowsOCR,crop_region

root=Path(__file__).resolve().parents[2]
prepare_paths(root)
output=root/'.tools/native-verification/2.2/obs'
output.mkdir(parents=True,exist_ok=True)
run_output=output/('run-'+uuid.uuid4().hex[:8])
run_output.mkdir()
portable=root/'.tools/obs-portable'
obs_path=portable/'bin/64bit/obs64.exe'
if not obs_path.is_file(): raise SystemExit('Official OBS portable ZIP must be extracted to .tools/obs-portable first')
for process in psutil.process_iter(['name','exe']):
    if process.info['name'].lower()=='obs64.exe' and process.info['exe'] and Path(process.info['exe']).resolve()==obs_path.resolve():
        raise SystemExit('An isolated test OBS instance is already running')
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
app=None; obs=None; owned=[]; result={'version':VERSION,'obs_websocket_used':False,'portable_obs':str(portable),'output_directory':str(output)}


def wait(predicate,timeout=130,label='unknown stage'):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        value=predicate()
        if value: return value
        time.sleep(.3)
    raise TimeoutError('OBS test prerequisite timed out: '+label)


def clean(process):
    if not process: return
    try:
        task=psutil.Process(process.pid)
        children=task.children(recursive=True)
        for child in reversed(children):
            try: child.terminate()
            except psutil.Error: pass
        # Give one-file bootloaders time to remove their F: extraction directories.
        _,alive=psutil.wait_procs(children,timeout=5)
        if task.is_running(): task.terminate()
        for child in alive:
            try: child.kill()
            except psutil.Error: pass
    except psutil.Error: pass


try:
    app=subprocess.Popen([sys.executable,str(root/'tools/dev/hold_source.py')],cwd=root,creationflags=subprocess.CREATE_NO_WINDOW)
    ready=root/'.tools/native-verification/2.2/hold-ready.json'
    wait(lambda:ready.exists() and ready.stat().st_mtime>time.time()-20,label='native DXGI/overlay scene')
    source=wait(lambda:next((w for w in enumerate_windows(exclude_own=False) if w.title=='DragonLens DXGI Test Source'),None),label='source window')
    user=_user32(); user.FindWindowW.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR]; user.FindWindowW.restype=wintypes.HWND
    overlay=wait(lambda:user.FindWindowW(None,'DragonLens Overlay') or None,label='overlay HWND')
    wait(lambda:user.IsWindowVisible(overlay),label='visible overlay')
    x,y,w,h=window_rect(source.hwnd)
    class MONITORINFOEX(ctypes.Structure):
        _fields_=[('cbSize',wintypes.DWORD),('rcMonitor',wintypes.RECT),('rcWork',wintypes.RECT),('dwFlags',wintypes.DWORD),('szDevice',wintypes.WCHAR*32)]
    user.MonitorFromWindow.argtypes=[wintypes.HWND,wintypes.DWORD]; user.MonitorFromWindow.restype=wintypes.HANDLE
    user.GetMonitorInfoW.argtypes=[wintypes.HANDLE,ctypes.POINTER(MONITORINFOEX)]
    monitor=MONITORINFOEX(); monitor.cbSize=ctypes.sizeof(monitor)
    assert user.GetMonitorInfoW(user.MonitorFromWindow(source.hwnd,2),ctypes.byref(monitor))
    config=portable/'config/obs-studio'; profile=config/'basic/profiles/DragonLensTest'; scenes=config/'basic/scenes'
    if config.exists():
        previous=portable/'config-history'/uuid.uuid4().hex[:8]
        previous.parent.mkdir(exist_ok=True)
        if not config.resolve().is_relative_to(portable.resolve()) or not previous.resolve().is_relative_to(portable.resolve()): raise ValueError('Unexpected portable OBS config archive path')
        config.rename(previous)
    profile.mkdir(parents=True,exist_ok=True); scenes.mkdir(parents=True,exist_ok=True)
    (portable/'portable_mode.txt').touch()
    general='[General]\nFirstRun=false\nLicenseAccepted=true\nEnableAutoUpdates=false\nLastVersion=553648896\n[Basic]\nProfile=DragonLensTest\nProfileDir=DragonLensTest\nSceneCollection=DragonLensTest\nSceneCollectionFile=DragonLensTest\n[BasicWindow]\nPreviewEnabled=false\n'
    (config/'global.ini').write_text(general,encoding='utf-8')
    (config/'user.ini').write_text(general,encoding='utf-8')
    outw=min(1280,w//2*2); outh=max(2,round(h*outw/w)//2*2)
    ini=f'''[General]
Name=DragonLensTest
[Video]
BaseCX={w}
BaseCY={h}
OutputCX={outw}
OutputCY={outh}
FPSType=0
FPSCommon=30
ColorFormat=NV12
ColorSpace=709
ColorRange=Partial
[Output]
Mode=Simple
[SimpleOutput]
FilePath={run_output.as_posix()}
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
'''
    (profile/'basic.ini').write_text(ini,encoding='utf-8')
    source_id=str(uuid.uuid4()); scene_id=str(uuid.uuid4())
    item={'name':'Display','source_uuid':source_id,'visible':True,'locked':True,'rot':0.,
          'pos':{'x':float(monitor.rcMonitor.left-x),'y':float(monitor.rcMonitor.top-y)},
          'scale':{'x':1.,'y':1.},'align':5,'bounds_type':0,'bounds_align':0,'bounds':{'x':0.,'y':0.}}
    collection={'name':'DragonLensTest','current_scene':'Desktop','current_program_scene':'Desktop',
                'scene_order':[{'name':'Desktop'}],'sources':[
                    {'name':'Display','uuid':source_id,'id':'monitor_capture','versioned_id':'monitor_capture',
                     'settings':{'monitor_id':monitor.szDevice,'method':1,'capture_cursor':False,'force_sdr':True},'mixers':0},
                    {'name':'Desktop','uuid':scene_id,'id':'scene','versioned_id':'scene','settings':{'items':[item]},'mixers':0}],
                'groups':[],'transitions':[],'transition_duration':300,'quick_transitions':[],'saved_projectors':[]}
    (scenes/'DragonLensTest.json').write_text(json.dumps(collection,indent=2),encoding='utf-8')
    websocket=config/'plugin_config/obs-websocket'; websocket.mkdir(parents=True,exist_ok=True)
    (websocket/'config.json').write_text('{"server_enabled":false,"first_load":false}',encoding='utf-8')
    env=dict(os.environ); env['APPDATA']=str(config/'roaming'); env['LOCALAPPDATA']=str(config/'local')
    obs=subprocess.Popen([str(obs_path),'--multi','--portable','--profile','DragonLensTest','--collection','DragonLensTest',
                          '--startrecording','--minimize-to-tray','--disable-shutdown-check','--disable-updater'],
                         cwd=obs_path.parent,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    def find_movie():
        for path in run_output.glob('*.mkv'):
            try:
                if path.stat().st_size>20_000: return path
            except FileNotFoundError: pass
        return None
    movie=wait(find_movie,40,label='new OBS recording')
    time.sleep(10)
    clean(obs); obs=None
    import cv2
    from PIL import Image
    video=cv2.VideoCapture(str(movie)); last=None; count=0
    while True:
        success,frame=video.read()
        if not success: break
        count+=1; last=frame
    video.release()
    assert last is not None and count>30,'OBS recording contains no usable frames'
    image=Image.fromarray(cv2.cvtColor(last,cv2.COLOR_BGR2RGB)); image.save(output/'recorded-frame.png')
    engine=WindowsOCR({'source':'hu','preprocess':{'grayscale':True,'contrast':2.,'scale':2}})
    text=engine.read(crop_region(image,{'x':0.,'y':.72,'w':1.,'h':.28})); engine.close()
    # OCR is not a reliable equality test for a rendered Hungarian font. Match
    # the actual native overlay's white glyph mask against the recorded pixels.
    # The reference is generated by the successful EXE smoke test, not a mock.
    import numpy as np
    reference=Image.open(root/'.tools/native-verification/2.2/obs-overlay-reference.png').convert('RGB')
    reference_array=np.array(reference)
    reference_mask=(reference_array.min(axis=2)>210).astype('uint8')*255
    yy,xx=np.where(reference_mask>0)
    assert len(xx)>100,'Native overlay reference is empty'
    template=reference_mask[max(0,yy.min()-3):yy.max()+4,max(0,xx.min()-3):xx.max()+4]
    recorded_mask=(np.array(image).min(axis=2)>210).astype('uint8')*255
    best=0.
    for scale in (.98,1.,1.02):
        scaled=cv2.resize(template,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
        if scaled.shape[0]>recorded_mask.shape[0] or scaled.shape[1]>recorded_mask.shape[1]: continue
        score=float(cv2.minMaxLoc(cv2.matchTemplate(recorded_mask,scaled,cv2.TM_CCOEFF_NORMED))[1]); best=max(best,score)
    result.update(source='Display Capture / DXGI',source_window=source.title,
                  recording=str(movie),frames=count,resolution=list(image.size),translation_transport='deterministic test backend',native_overlay_pixel_correlation=best)
    scene=json.loads(ready.read_text(encoding='utf-8')); sx,sy,sw,sh=scene['rect']; rx,ry,rw,rh=scene['region']
    original=np.array(Image.open(root/'.tools/native-verification/2.2/obs-original-reference.png').convert('RGB')).min(axis=2)>210
    # Recording is at source size in this fixture; use the configured region only.
    display=np.array(image.crop((rx-sx,ry-sy,rx-sx+rw,ry-sy+rh))).min(axis=2)>210
    a=original.astype(float).reshape(-1); b=display.astype(float).reshape(-1)
    english_correlation=float(np.corrcoef(a,b)[0,1]) if b.std()>0 else 0.
    result.update(original_english_pixel_correlation=english_correlation,english_correlation_threshold=.65,
                  original_english_covered=english_correlation<.65,capture_mode='WGC window',hiding_cycle=False)
    assert english_correlation<.65,'Original English remains correlated in the recorded subtitle region'
    assert best>.78,f'Native overlay pixels not found in Display Capture recording: {best:.3f}'
    result['passed']=True
    print(json.dumps(result,ensure_ascii=False,indent=2))
except Exception as exc:
    result.update(passed=False,error=type(exc).__name__+': '+str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2))
finally:
    clean(obs); clean(app)
    (output/'obs-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
if not result.get('passed'): raise SystemExit(1)
