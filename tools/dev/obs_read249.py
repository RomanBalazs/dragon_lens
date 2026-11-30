"""Explicitly authorized24-RPC read-only diagnosis; private images, safe metadata."""
from pathlib import Path
import sys,time,json,hashlib,base64,io,re
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
if '--authorized-readonly24' not in sys.argv:raise SystemExit('Fresh user authorization required')
from PIL import Image
import numpy as np
from dragonlens import obs_ready as obs
from dragonlens.credentials import read_key
Q=ROOT/'.tools/native-verification/2.4.9';private=Q/'private-obs';private.mkdir(exist_ok=True)
result=dict(authorized=True,limit=24,minimum_gap_ms=600,requests=[],changes=0,provider_calls=0,recording_started=False,stream_started=False)
fields=('positionX','positionY','scaleX','scaleY','rotation','alignment','boundsType','boundsAlignment','boundsWidth','boundsHeight','cropLeft','cropTop','cropRight','cropBottom','sourceWidth','sourceHeight','width','height')
wire=None;last=0.;n=0
def call(kind,**data):
    global last,n
    assert kind.startswith('Get') and kind in obs.ALLOWED_REQUESTS
    if n>=24:raise RuntimeError('Agreed request budget reached;no reconnect')
    time.sleep(max(0,.60-(time.perf_counter()-last)));last=time.perf_counter();n+=1
    result['requests'].append(dict(n=n,kind=kind,at=last))
    return wire.request(kind,**data)
def transform(item):
    t=item.get('sceneItemTransform',{})
    return {k:t[k] for k in fields if k in t}
def shot(name,role):
    data=call('GetSourceScreenshot',sourceName=name,imageFormat='png',imageWidth=640,imageHeight=360)
    image=Image.open(io.BytesIO(base64.b64decode(data['imageData'].split(',',1)[1]))).convert('RGBA');image.save(private/(role+'.png'))
    p=np.asarray(image);y,x=np.where(p[:,:,3]>0)
    return dict(size=list(image.size),alpha_nonzero=int(len(x)),alpha_bounds=[int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)]if len(x) else None,light_pixels=int(np.count_nonzero(p[:,:,:3].min(axis=2)>180)))
try:
    if not obs.obs_running():raise RuntimeError('OBS not running;not launched')
    wire=obs.ObsClient(read_key(obs.PASSWORD_TARGET));result['connections']=1
    program=call('GetCurrentProgramScene')['currentProgramSceneName']
    result['canvas']=call('GetVideoSettings')
    # Sanitize video metadata; do not retain FPS/output configuration payload.
    result['canvas']={k:result['canvas'][k] for k in ('baseWidth','baseHeight')}
    result['stream_active']=call('GetStreamStatus')['outputActive'];result['record_active']=call('GetRecordStatus')['outputActive']
    inputs=call('GetInputList')['inputs'];byname={i['inputName']:i for i in inputs}
    graph=[];locations={}
    def visit(scene,depth=0):
        items=call('GetSceneItemList',sceneName=scene)['sceneItems']
        for item in items:
            name=item['sourceName'];kind=byname.get(name,{}).get('inputKind','scene')
            role='output' if name==obs.OUTPUT_INPUT or ('dragonlens' in name.lower() and 'output' in name.lower()) else 'game' if kind in ('window_capture','monitor_capture','game_capture') else 'other'
            graph.append(dict(depth=depth,role=role,kind=kind,item_id=item['sceneItemId'],index=item.get('sceneItemIndex'),enabled=item.get('sceneItemEnabled'),transform=transform(item)))
            if role in ('output','game'):locations.setdefault(role,name)
            if depth<1 and (name==obs.OVERLAY_SCENE or item.get('sourceType')=='OBS_SOURCE_TYPE_SCENE') and not item.get('isGroup'):visit(name,depth+1)
    visit(program);result['graph']=graph
    result['program']=shot(program,'program')
    for role in ('output','game'):
        name=locations.get(role)
        if not name:result[role]=dict(missing_from_program_graph=True);continue
        settings=call('GetInputSettings',inputName=name)['inputSettings']
        selector=settings.get('window','');process=selector.rsplit(':',1)[-1] if selector else ''
        if not re.fullmatch(r'[\w .()-]{1,100}\.exe',process,re.I):process='redacted/unknown'
        row=dict(method=settings.get('method'),client_area=settings.get('client_area'),process=process,active=call('GetSourceActive',sourceName=name),pixels=shot(name,role))
        fs=call('GetSourceFilterList',sourceName=name)['filters'];row['filters']=[]
        for f in fs:
            if n>=23:row['filter_readback_incomplete']=True;break
            if f.get('filterKind')=='gpu_delay':
                value=call('GetSourceFilter',sourceName=name,filterName=f['filterName'])
                row['filters'].append(dict(kind='gpu_delay',enabled=value.get('filterEnabled'),delay_ms=value.get('filterSettings',{}).get('delay_ms')))
            else:row['filters'].append(dict(kind=f.get('filterKind'),enabled=f.get('filterEnabled')))
        result[role]=row
    result['completed']=True
except Exception as e:
    result['error']=str(e) if isinstance(e,(obs.ObsError,RuntimeError)) else type(e).__name__
finally:
    if wire:wire.close()
    result.update(closed=True,request_count=n,selection_unchanged=True)
    (Q/'obs-readonly.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))
