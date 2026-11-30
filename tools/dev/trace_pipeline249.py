"""Bounded owned-source WGC/OCR/real backend-parser trace; mock HTTP only."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];Q=ROOT/'.tools/native-verification/2.4.9'
sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
version=sys.argv[1];delay=int(sys.argv[2]);label=version+'-L'+str(delay)
if version=='247':sys.path.insert(0,str(ROOT/'.tools/native-verification/2.4.8/baseline-src'))
elif version=='248':sys.path.insert(0,str(Q/'baseline-src'))
import dragonlens
script=Path(__file__).with_name('benchmark_pipeline244.py');code=script.read_text(encoding='utf-8')
code=code.replace("ROOT/'.tools/native-verification/2.4.4'","ROOT/'.tools/native-verification/2.4.9'")
code=code.replace("'mode':'user'","'mode':'streamer'")
code=code.replace("'ui':{'mode':'streamer'},","'ui':{'mode':'streamer'},'streamer':{'target_latency_ms':"+str(delay)+"},")
start=code.index("schedule=[]\n");end=code.index('\ndef phrase(',start)
code=code[:start]+"schedule=[(False,4000,0)]\n"+code[end:]
code=code.replace("mode='user',deliberate_delay_ms=0","mode='streamer',deliberate_delay_ms="+str(delay))
code=code.replace("    def json(self):return {'translation':'Őrizd a kaput '+re.search(r'\\d+',self.text).group()+'. Ne nyisd ki!'}", "    def raise_for_status(self):pass\n    def json(self):return [{'translations':[{'text':'Őrizd a kaput '+re.search(r'\\d+',self.text).group()+'. Ne nyisd ki!'}]}]")
code=code.replace("kw['json']['text']","kw['json'][0]['Text']")
code=code.replace("Response(text).json()['translation']","Response(text).json()[0]['translations'][0]['text']")
override=next(s for s in code.splitlines() if s.startswith('OfficialBackend.translate='))
code=code.replace(override,"import dragonlens.credentials as credentials,dragonlens.provider_http as provider_http\ncredentials.read_key=lambda target:'owned-fixture-placeholder' if target and target.endswith('Microsoft') else None\nprovider_http.read_key=credentials.read_key")
code=code.replace("window=MainWindow(settings,runtime,LogTail());window.show()",'''window=MainWindow(settings,runtime,LogTail());window.show()
window.output.setWindowTitle('DragonLens owned249 Trace '+label)
import numpy as np
from PySide6.QtGui import QImage
stages=[];last_stage=[None];output_capture=[None];output_control=[None];native_frames=[]
def alpha(image):
    image=image.convertToFormat(QImage.Format.Format_RGBA8888)
    a=np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.width(),4)[:,:,3]
    y,x=np.where(a>0)
    return dict(nonzero=int(len(x)),bounds=[int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)] if len(x) else None,size=[image.width(),image.height()])
surface=window.output.surface.present
def uploaded(hwnd,image):
    data=alpha(image);key=(data['nonzero']>0,tuple(data['size']))
    if key!=last_stage[0]:
        state=runtime.snapshot()
        stages.append(dict(at=clock(),epoch=state.get('epoch'),route=window.routing_generation,regions=len(state['regions']),accepted=sum(len(s.get('events',())) for s in state['regions'].values()),translated=sum(bool(e.get('translation')) for s in state['regions'].values() for e in s.get('events',())),visible=sum(bool(v.get('translation')) for v in window.stream_queue.visible.values()),geometry_blocked=getattr(window,'stream_geometry_warning',False),alpha=data))
        last_stage[0]=key
    return surface(hwnd,image)
window.output.surface.present=uploaded
def observe_output():
    if output_capture[0] is not None or not window.output.native_open:return
    capture=windows_capture.WindowsCapture(cursor_capture=False,draw_border=False,window_hwnd=int(window.output.winId()),minimum_update_interval=10)
    def on_frame_arrived(frame,control):
        a=frame.frame_buffer[:,:,3];key=(bool(a.max()),a.shape)
        if not native_frames or native_frames[-1]['key']!=repr(key):native_frames.append(dict(at=clock(),key=repr(key),nonzero=int(np.count_nonzero(a)),size=list(reversed(a.shape))))
    def on_closed():pass
    native_event(capture,on_frame_arrived);native_event(capture,on_closed)
    output_capture[0]=capture;output_control[0]=capture.start_free_threaded()
trace_timer=QTimer();trace_timer.timeout.connect(observe_output);trace_timer.start(20)
''')
code=code.replace("runtime.stop();snapshot=list(events.values())","runtime.stop();snapshot=list(events.values());trace_timer.stop()\n    if output_control[0]:output_control[0].stop()")
code=code.replace("events=[])","events=[],route_stages=stages,native_output_frames=native_frames)")
code=code.replace("QTimer.singleShot(100000,finish)","QTimer.singleShot(18000,finish)")
(Q/(label+'-method.json')).write_text(json.dumps(dict(module_root=str(Path(dragonlens.__file__).parent),real_ocr=True,real_wgc=True,normal_official_backend_parser=True,mock_transport_ms=200,obs_requests=0,deadline_sec=18),indent=2),encoding='utf-8')
sys.argv=[str(script),label]
exec(compile(code,str(script),'exec'),{'__file__':str(script),'__name__':'__main__'})
