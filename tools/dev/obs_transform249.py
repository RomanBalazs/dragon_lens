"""Fresh explicit consent required: <=14 RPC, one connection, no capture/provider."""
import sys,time,json,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
if '--authorized-transform14' not in sys.argv:raise SystemExit('Fresh explicit permission required')
from dragonlens import obs_ready as obs
from dragonlens.credentials import read_key
QA=ROOT/'.tools/native-verification/2.4.9';result=dict(limit=14,connections=0,requests=[],recording_started=False,stream_started=False,provider_calls=0)
wire=None;last=0.;previous=None;changed=False
def call(kind,**data):
    global last
    assert len(result['requests'])<14
    time.sleep(max(0.,.60-(time.perf_counter()-last)));last=time.perf_counter()
    row=dict(n=len(result['requests'])+1,kind=kind,at=last);result['requests'].append(row)
    try:reply=wire.request(kind,**data);row['code']=100;return reply
    except obs.ObsError as e:
        row['code']=e.code;row['geometry']=getattr(e,'geometry',None);raise
try:
    if not obs.obs_running():raise RuntimeError('OBS not running')
    wire=obs.ObsClient(read_key(obs.PASSWORD_TARGET));result['connections']=1
    collection=call('GetSceneCollectionList')['currentSceneCollectionName'];scene=call('GetCurrentProgramScene')['currentProgramSceneName'];previous=(collection,scene)
    suffix=uuid.uuid4().hex[:8];test='DragonLens 249 Transform '+suffix;host='Probe Host '+suffix;child='Probe Child '+suffix
    changed=True;call('CreateSceneCollection',sceneCollectionName=test)
    call('CreateScene',sceneName=host);call('CreateScene',sceneName=child)
    item=call('CreateSceneItem',sceneName=host,sourceName=child,sceneItemEnabled=True)['sceneItemId']
    transform=obs.neutral_transform();old=dict(transform,boundsWidth=0.,boundsHeight=0.)
    try:
        call('SetSceneItemTransform',sceneName=host,sceneItemId=item,sceneItemTransform=old)
        result['old_zero_accepted']=True
    except obs.ObsError as e:
        if e.code!=402:raise
        result['old_zero_402']=e.geometry
    call('SetSceneItemTransform',sceneName=host,sceneItemId=item,sceneItemTransform=transform)
    readback=call('GetSceneItemTransform',sceneName=host,sceneItemId=item)['sceneItemTransform']
    result['readback']=obs.geometry_diagnostic(dict(sceneItemTransform=readback),dict(code=100))
    assert all(readback[k]==v for k,v in transform.items()),'Transform readback mismatch'
    result['transform_verified']=True
except Exception as e:
    result['error']=dict(kind=type(e).__name__,code=getattr(e,'code',None),key=getattr(e,'key',None))
finally:
    if wire:
        try:
            if changed and previous:
                call('SetCurrentSceneCollection',sceneCollectionName=previous[0]);call('SetCurrentProgramScene',sceneName=previous[1])
                restored=call('GetSceneCollectionList')['currentSceneCollectionName']==previous[0]
                restored=call('GetCurrentProgramScene')['currentProgramSceneName']==previous[1] and restored
                result['selection_restored']=restored
        except Exception as e:result['restore_error']=dict(kind=type(e).__name__,code=getattr(e,'code',None))
        wire.close();result['closed']=True
    (QA/'obs-transform-protocol.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
