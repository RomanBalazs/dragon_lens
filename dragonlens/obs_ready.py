"""Opt-in OBS scene setup. No output configuration or translation dependencies.

Only the requests in ALLOWED_REQUESTS may cross this module's local connection.
The worker never logs server payloads, window selectors or credentials.
"""
from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import socket
import sys
import threading
import time
import uuid

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot, Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QRadioButton, QPlainTextEdit, QMessageBox, QLineEdit, QCheckBox, QDialogButtonBox)

from .credentials import read_key, save_key
from .streamer import render_delay_parts,raster_mapping
from .i18n import I18n

_EN=I18n('en').english
def text(key,**values): return _EN['help.obs.ready.'+key]%values

def translator(owner):
    tr=getattr(owner,'tr',None)
    words=dict(tr.values if getattr(tr,'code',None)=='hu' else _EN)
    # Mapping interpolation keeps these optional templates readable by the core
    # language fallback without supplying parameters or changing shared i18n.
    return lambda key,**values:words.get('help.obs.ready.'+key,_EN.get('help.obs.ready.'+key,key))%values

PASSWORD_TARGET = 'Dragon989.DragonLens.OBS'
BUTTON_TEXT = text('title')
NOT_RUNNING = text('not_running')
SETUP_HINT = text('setup_hint')
OUTPUT_WARNING = text('output_warning')
GAME_SCENE = 'DragonLens – Game'
OVERLAY_SCENE = 'DragonLens – Overlay'
GAME_INPUT = 'DragonLens Game Window'
OUTPUT_INPUT = 'DragonLens Output Window'
TITLE_WARNING = text('title_warning')
CAPTURE_OK = text('capture_ok')
CAPTURE_MISSING = text('capture_missing')
ALLOWED_REQUESTS = frozenset({
    'GetSceneCollectionList', 'GetCurrentProgramScene', 'GetStreamStatus', 'GetRecordStatus',
    'GetVideoSettings', 'CreateSceneCollection', 'SetCurrentSceneCollection', 'CreateScene',
    'CreateInput', 'CreateSourceFilter', 'CreateSceneItem', 'SetSceneItemTransform',
    'SetSceneItemIndex', 'SetCurrentProgramScene',
    'GetInputList', 'GetInputSettings', 'GetSourceActive', 'GetSceneItemList', 'GetSceneItemTransform',
    'GetSourceScreenshot', 'GetSourceFilterList', 'GetSourceFilter',
})
log = logging.getLogger(__name__)


class ObsError(Exception):
    """Only locally generated, safe messages may be displayed or logged."""
    def __init__(self,message=None,code=None,key=None,**values):
        if code is not None: values['code']=code if isinstance(code,int) else 0
        self.key=key; self.values=values; self.code=code
        super().__init__(text(key,**values) if key else message)


_GEOMETRY_NUMBERS=frozenset(('positionX','positionY','rotation','scaleX','scaleY','alignment',
    'boundsAlignment','boundsWidth','boundsHeight','cropLeft','cropRight','cropTop','cropBottom'))
_BOUNDS_TYPES=frozenset(('OBS_BOUNDS_NONE','OBS_BOUNDS_STRETCH','OBS_BOUNDS_SCALE_INNER',
    'OBS_BOUNDS_SCALE_OUTER','OBS_BOUNDS_SCALE_TO_WIDTH','OBS_BOUNDS_SCALE_TO_HEIGHT','OBS_BOUNDS_MAX_ONLY'))


def geometry_diagnostic(data,status):
    """Extract protocol fields, never arbitrary server comments or selectors."""
    transform=data.get('sceneItemTransform',{})
    safe={key:value for key,value in transform.items() if key in _GEOMETRY_NUMBERS
          and isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)}
    if transform.get('boundsType') in _BOUNDS_TYPES:safe['boundsType']=transform['boundsType']
    comment=status.get('comment','')
    fields=sorted(key for key in _GEOMETRY_NUMBERS|{'boundsType'}
                  if isinstance(comment,str) and ('`'+key+'`' in comment or '"'+key+'"' in comment))
    code=status.get('code');return dict(code=code if isinstance(code,int) and not isinstance(code,bool) else 0,
                                      transform=safe,fields=fields)

class Cancelled(ObsError):
    def __init__(self): super().__init__(key='cancelled')


def safe_error(error,tr=text):
    if isinstance(error, ObsError): return tr(error.key,**error.values) if error.key else str(error)
    if isinstance(error, (TimeoutError, socket.timeout)): return tr('error_timeout')
    if isinstance(error, PermissionError): return tr('error_denied')
    if isinstance(error, OSError):
        code = getattr(error, 'winerror', None) or error.errno
        return tr('error_network',code=code) if isinstance(code,int) else tr('error_network_unknown')
    return tr('error_unknown',kind=type(error).__name__)


def obs_running():
    """Enumerate process names with Toolhelp; never launch a process."""
    class Entry(ctypes.Structure):
        _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD),
            ('th32ProcessID', wintypes.DWORD), ('th32DefaultHeapID', ctypes.c_size_t),
            ('th32ModuleID', wintypes.DWORD), ('cntThreads', wintypes.DWORD),
            ('th32ParentProcessID', wintypes.DWORD), ('pcPriClassBase', wintypes.LONG),
            ('dwFlags', wintypes.DWORD), ('szExeFile', wintypes.WCHAR * 260)]
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    api.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    api.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    api.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = api.CreateToolhelp32Snapshot(2, 0)
    if handle == ctypes.c_void_p(-1).value: raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = Entry(dwSize=ctypes.sizeof(Entry))
        more = api.Process32FirstW(handle, ctypes.byref(entry))
        while more:
            if entry.szExeFile.casefold() == 'obs64.exe': return True
            more = api.Process32NextW(handle, ctypes.byref(entry))
        return False
    finally: api.CloseHandle(handle)


class ObsClient:
    """Small synchronous OBS v5 client, used exclusively from the worker thread."""
    def __init__(self, password, connect=None, register=None):
        import websocket
        self.ws = None; self._closed=False; self._close_lock=threading.Lock()
        if register: register(self)
        try:
            self.ws = (connect or websocket.create_connection)(
                'ws://localhost:4455', timeout=5, http_no_proxy=['localhost', '127.0.0.1'],
                enable_multithread=True)
            if self._closed: self.close(); raise Cancelled()
            hello = self._receive()
            if hello.get('op') != 0: raise ObsError(key='error_handshake')
            auth = hello['d'].get('authentication')
            identify = dict(rpcVersion=1, eventSubscriptions=0)
            if auth:
                secret = base64.b64encode(hashlib.sha256((password + auth['salt']).encode()).digest()).decode()
                identify['authentication'] = base64.b64encode(
                    hashlib.sha256((secret + auth['challenge']).encode()).digest()).decode()
            self.ws.send(json.dumps(dict(op=1, d=identify)))
            if self._receive().get('op') != 2: raise ObsError(key='error_auth')
        except Exception as error:
            self.close()
            if isinstance(error, ObsError): raise
            if isinstance(error, websocket.WebSocketTimeoutException):
                raise ObsError(key='error_connect_timeout') from None
            raise ObsError(key='error_connect') from None

    def _receive(self):
        import websocket
        opcode, data = self.ws.recv_data()
        if opcode == websocket.ABNF.OPCODE_CLOSE:
            code = int.from_bytes(data[:2], 'big') if len(data) >= 2 else 0
            if code == 4009: raise ObsError(key='error_password')
            raise ObsError(key='error_closed',code=code)
        if opcode != websocket.ABNF.OPCODE_TEXT: raise ObsError(key='error_message')
        try: return json.loads(data)
        except (ValueError, TypeError): raise ObsError(key='error_json') from None

    def request(self, kind, **data):
        import websocket
        if kind not in ALLOWED_REQUESTS: raise ObsError(key='error_forbidden')
        rid = uuid.uuid4().hex
        try:
            self.ws.send(json.dumps(dict(op=6, d=dict(requestType=kind, requestId=rid, requestData=data))))
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                message = self._receive()
                result = message.get('d', {})
                if message.get('op') != 7 or result.get('requestId') != rid: continue
                status = result['requestStatus']
                if not status.get('result'):
                    code = status.get('code')
                    # Discard the server comment: it may contain private request data.
                    error=ObsError(key='error_rejected',kind=kind,code=code)
                    if kind=='SetSceneItemTransform':
                        error.geometry=geometry_diagnostic(data,status)
                        log.warning('OBS transform rejected %s',json.dumps(error.geometry,sort_keys=True))
                    raise error
                return result.get('responseData', {})
            raise ObsError(key='error_timeout')
        except ObsError: raise
        except websocket.WebSocketTimeoutException: raise ObsError(key='error_timeout') from None
        except websocket.WebSocketConnectionClosedException: raise ObsError(key='error_lost') from None
        except Exception as error:
            if isinstance(error,OSError):
                code=getattr(error,'winerror',None) or error.errno
                raise ObsError(key='error_network' if isinstance(code,int) else 'error_network_unknown',code=code) from None
            raise ObsError(key='error_unknown',kind=type(error).__name__) from None

    def close(self):
        with self._close_lock:
            self._closed=True; ws=self.ws; self.ws=None
        if ws is not None:
            try:
                if hasattr(ws,'abort'): ws.abort()
                ws.close(timeout=1)
            except Exception: pass


@dataclass(frozen=True)
class CaptureTarget:
    hwnd: int
    pid: int
    process: str
    selector: str = field(repr=False)
    rect: tuple
    exe_unique: bool = False


def resolve_target(record):
    """Resolve the selected HWND/PID first; never search for another game's title.

    OBS Window Capture accepts title/class/executable, not an HWND field. Reject
    ambiguous selectors, and revalidate the same HWND before the confirmed run.
    """
    from .windows import client_rect, _user32, process_name
    api = _user32()
    hwnd = record.get('hwnd', 0) if record else 0
    rect = client_rect(hwnd)
    if not rect: raise ObsError(key='error_window')
    pid = wintypes.DWORD(); api.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process = process_name(pid.value)
    if pid.value != record.get('pid') or process.casefold() != record.get('process', '').casefold():
        raise ObsError(key='error_hwnd')
    def title_of(handle):
        length = api.GetWindowTextLengthW(handle)
        buf = ctypes.create_unicode_buffer(length+1)
        api.GetWindowTextW(handle, buf, len(buf))
        return buf.value
    title = title_of(hwnd)
    if not title.strip(): raise ObsError(key='error_title')
    api.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    def class_name(hwnd):
        buf = ctypes.create_unicode_buffer(512)
        if not api.GetClassNameW(hwnd, buf, len(buf)): raise ObsError(key='error_class')
        return buf.value
    name = class_name(hwnd)
    # OBS title priority can also match another window with the same title.
    matches = []; same_executable = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(handle, _):
        if api.IsWindowVisible(handle):
            other_title = title_of(handle)
            if other_title.casefold() == title.casefold(): matches.append(handle)
            if other_title.strip():
                other_pid = wintypes.DWORD(); api.GetWindowThreadProcessId(handle, ctypes.byref(other_pid))
                if process_name(other_pid.value).casefold() == process.casefold(): same_executable.append(handle)
        return True
    callback = callback_type(visit)
    api.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    api.EnumWindows(callback, 0)
    if len(matches) != 1:
        raise ObsError(key='error_duplicate')
    def encode(s): return s.replace('#', '#22').replace(':', '#3A')
    selector = ':'.join(encode(s) for s in (title, name, process))
    return CaptureTarget(hwnd, pid.value, process, selector, rect, len(same_executable)==1)


def capture_settings(target):
    # OBS priority enum: Class=0, Title=1, Executable=2. Executable matching is
    # safe only when it cannot jump to another visible window of that program.
    return dict(window=target.selector, priority=2 if target.exe_unique else 1,
                method=2, cursor=False, client_area=True, capture_audio=False)


def check_capture(client, target):
    """Read only: active game source, current selector and nonzero captured size.

    Active/showing alone does not prove that Window Capture has an image. OBS
    exposes its current source size through the scene-item transform. This is
    not an image-content or sync test and never repairs settings automatically.
    """
    try: return _capture_state(client,target)
    except ObsError as error:
        if error.code==600: return CAPTURE_MISSING  # ResourceNotFound
        raise


def _capture_state(client,target):
    inputs=client.request('GetInputList', inputKind='window_capture')['inputs']
    if not any(i['inputName']==GAME_INPUT for i in inputs): return CAPTURE_MISSING
    stored=client.request('GetInputSettings', inputName=GAME_INPUT)
    if stored.get('inputKind')!='window_capture': return CAPTURE_MISSING
    settings=stored.get('inputSettings',{})
    # Warn even if EXE matching might survive a title change: the reviewed
    # selector is stale, and OBS cannot expose its currently bound HWND here.
    if settings.get('window')!=target.selector: return CAPTURE_MISSING
    active=client.request('GetSourceActive', sourceName=GAME_INPUT)
    if not active.get('videoActive') or not active.get('videoShowing'): return CAPTURE_MISSING
    items=client.request('GetSceneItemList', sceneName=GAME_SCENE)['sceneItems']
    item=next((i for i in items if i['sourceName']==GAME_INPUT),None)
    if not item: return CAPTURE_MISSING
    transform=client.request('GetSceneItemTransform', sceneName=GAME_SCENE, sceneItemId=item['sceneItemId'])['sceneItemTransform']
    if transform.get('sourceWidth',0)<=0 or transform.get('sourceHeight',0)<=0:return CAPTURE_MISSING
    if (transform['sourceWidth'],transform['sourceHeight'])!=tuple(target.rect[2:]):raise geometry_error('game capture/client size mismatch')
    _mapping(transform,target.rect[2:]) # Reject unsupported manual stretch/rotation; never repair it silently.
    # Metadata is insufficient: a stale/black capture can still have dimensions.
    from PIL import Image,ImageStat
    import io
    encoded=client.request('GetSourceScreenshot',sourceName=GAME_INPUT,imageFormat='png',imageWidth=160,imageHeight=90)['imageData']
    try:
        image=Image.open(io.BytesIO(base64.b64decode(encoded.split(',',1)[1]))).convert('RGB')
        stat=ImageStat.Stat(image)
        if max(stat.mean)<3 or max(stat.var)<1:return CAPTURE_MISSING
    except (ValueError,IndexError,OSError):return CAPTURE_MISSING
    return CAPTURE_OK


def applied_delay(client,source=GAME_INPUT):
    """Sum the actual enabled OBS GPU delay filters; never infer from the slider."""
    filters=client.request('GetSourceFilterList',sourceName=source)['filters'];total=0
    for item in filters:
        if item.get('filterKind')!='gpu_delay' or not item.get('filterEnabled',True):continue
        actual=client.request('GetSourceFilter',sourceName=source,filterName=item['filterName'])
        delay=actual.get('filterSettings',{}).get('delay_ms',0)
        if isinstance(delay,bool) or not isinstance(delay,(int,float)) or not 0<=delay<=500:raise ObsError(key='error_canvas')
        total+=delay
    return total


def collection_name(mode, names):
    base = 'DragonLens – ' + ('Recording' if mode == 'recording' else 'Stream')
    taken = {s.casefold() for s in names}
    candidate = base; suffix = 2
    while candidate.casefold() in taken:
        candidate = f'{base} {suffix}'; suffix += 1
    return candidate


def output_rect(config, game):
    if config['streamer']['output_size'] == '1080p': return (0, 0, game.rect[2], game.rect[3])
    record = config['window_sources'][config['selected_window']]
    regions = [r for r in record['regions'] if r['active']]
    if not regions: raise ObsError(key='error_regions')
    width, height = game.rect[2:]
    left = min(round(r['x'] * width) for r in regions)
    top = min(round(r['y'] * height) for r in regions)
    right = max(round((r['x'] + r['w']) * width) for r in regions)
    bottom = max(round((r['y'] + r['h']) * height) for r in regions)
    if right <= left or bottom <= top: raise ObsError(key='error_small')
    return left, top, right-left, bottom-top


def subtitle_rect(config,game):
    # The full output canvas and the subtitle ROI are different rectangles.
    # Work on a local view only; no persisted output-size setting is changed.
    view=dict(config,streamer=dict(config['streamer'],output_size='regions'))
    return output_rect(view,game)


def geometry_error(reason):
    return ObsError(key='error_geometry',reason=reason)

def neutral_transform(x=0.,y=0.,scale=1.):
    return dict(positionX=x,positionY=y,scaleX=scale,scaleY=scale,rotation=0.,alignment=5,
        boundsType='OBS_BOUNDS_NONE',boundsAlignment=5,boundsWidth=1.,boundsHeight=1.,
        cropLeft=0,cropTop=0,cropRight=0,cropBottom=0)

def fit_game_transform(plan,game):
    w,h=game.rect[2:]
    try:scale,x,y=raster_mapping((w,h),(plan['width'],plan['height']))
    except (ValueError,ZeroDivisionError):raise geometry_error('nonpositive game/canvas dimensions') from None
    return neutral_transform(x,y,scale)

def _mapping(transform,size):
    """Source-client pixel -> parent canvas; uniform fit/crop/alignment once."""
    w,h=size;t=transform
    def number(key,default=0):
        value=t.get(key,default)
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise geometry_error('invalid '+key)
        return value
    if min(w,h)<=0:raise geometry_error('zero source dimensions')
    if abs(number('rotation')%360)>1e-6:raise geometry_error('rotated transform requires review')
    sx,sy=number('scaleX',1),number('scaleY',1)
    if min(sx,sy)<=0 or abs(sx-sy)>max(sx,sy)*1e-6:raise geometry_error('nonuniform/flipped transform requires review')
    l,top,r,b=(number('crop'+k) for k in ('Left','Top','Right','Bottom'))
    if min(l,top,r,b)<0 or w-l-r<=0 or h-top-b<=0:raise geometry_error('invalid source crop')
    vw,vh=w-l-r,h-top-b
    def anchor(bits,low,high):
        if bits&low and bits&high:raise geometry_error('invalid alignment')
        return 0. if bits&low else 1. if bits&high else .5
    align=int(number('alignment',5));ax,ay=anchor(align,1,2),anchor(align,4,8)
    px,py=number('positionX'),number('positionY');mode=t.get('boundsType','OBS_BOUNDS_NONE')
    if mode=='OBS_BOUNDS_NONE':scale=sx;x=px-ax*vw*scale;y=py-ay*vh*scale
    elif mode in ('OBS_BOUNDS_SCALE_INNER','OBS_BOUNDS_STRETCH'):
        bw,bh=number('boundsWidth'),number('boundsHeight')
        if min(bw,bh)<=0:raise geometry_error('zero bounds')
        if mode=='OBS_BOUNDS_STRETCH' and abs(bw/vw-bh/vh)>max(bw/vw,bh/vh)*1e-6:raise geometry_error('stretched bounds require review')
        scale=min(bw/vw,bh/vh);ba=int(number('boundsAlignment',0))
        x=px-ax*bw+anchor(ba,1,2)*(bw-vw*scale);y=py-ay*bh+anchor(ba,4,8)*(bh-vh*scale)
    else:raise geometry_error('unsupported bounds mode requires review')
    return scale,x-l*scale,y-top*scale,(l,top,vw,vh)

def overlay_transform(plan,game,output):
    """Raster -> game-client -> base canvas -> inverse nested-scene transform."""
    sw,sh=game.rect[2:];ow,oh=output.rect[2:]
    full=plan.get('output_size')=='1080p';origin=(0,0,sw,sh) if full else plan['output_rect']
    expected=(1920,1080) if full else tuple(origin[2:])
    if tuple((ow,oh))!=tuple(expected):raise geometry_error('output raster size does not match reviewed ROI/canvas')
    game_transform=plan.get('game_transform') or fit_game_transform(plan,game)
    gs,gx,gy,visible=_mapping(game_transform,(sw,sh))
    nested=plan.get('nested_transform') or neutral_transform()
    if any(nested.get('crop'+k,0) for k in ('Left','Top','Right','Bottom')):raise geometry_error('nested crop requires review')
    ns,nx,ny,_=_mapping(nested,(plan['width'],plan['height']))
    x,y,w,h=plan.get('subtitle_rect',plan['output_rect']);vl,vt,vw,vh=visible
    left,top=max(x,vl),max(y,vt);right,bottom=min(x+w,vl+vw),min(y+h,vt+vh)
    if right<=left or bottom<=top:raise geometry_error('subtitle lies outside visible game crop')
    bx,by,bw,bh=origin;rs,padx,pady=raster_mapping((bw,bh),(ow,oh))
    cl=max(0,min(ow,round(padx+(left-bx)*rs)));ct=max(0,min(oh,round(pady+(top-by)*rs)))
    cr=max(0,min(ow,ow-round(padx+(right-bx)*rs)));cb=max(0,min(oh,oh-round(pady+(bottom-by)*rs)))
    if ow-cl-cr<=0 or oh-ct-cb<=0:raise geometry_error('cropped output has no pixels')
    scale=gs/ns/rs
    px=(gx+gs*(bx+(cl-padx)/rs)-nx)/ns;py=(gy+gs*(by+(ct-pady)/rs)-ny)/ns
    return (px,py,(ow-cl-cr)*scale,(oh-ct-cb)*scale),dict(cropLeft=cl,cropTop=ct,cropRight=cr,cropBottom=cb)

class SetupSession:
    def __init__(self, client, progress=lambda message: None, tr=text, cancelled=lambda:False):
        self.client = client; self.progress = progress
        self.tr=tr; self.cancelled=cancelled
        self.previous = None; self.created = []; self.changed = False

    def check_cancel(self):
        if self.cancelled(): raise Cancelled()

    def check(self):
        self.check_cancel()
        collections = self.client.request('GetSceneCollectionList')
        scene = self.client.request('GetCurrentProgramScene')['currentProgramSceneName']
        stream = self.client.request('GetStreamStatus')['outputActive']
        recording = self.client.request('GetRecordStatus')['outputActive']
        if stream or recording: raise ObsError(key='error_active')
        video = self.client.request('GetVideoSettings')
        return dict(names=collections['sceneCollections'], collection=collections['currentSceneCollectionName'],
                    scene=scene, width=video['baseWidth'], height=video['baseHeight'])

    def step(self, label, kind, created=None, **data):
        self.check_cancel()
        try: result = self.client.request(kind, **data)
        except Exception as error:
            self.check_cancel()
            self.progress(self.tr('failed',step=label,reason=safe_error(error,self.tr))); raise
        if created: self.created.append(created)
        self.check_cancel()
        self.progress(self.tr('success',step=label))
        return result

    def capture_dimensions(self,scene,item,size):
        for attempt in range(5):
            self.check_cancel()
            actual=self.client.request('GetSceneItemTransform',sceneName=scene,sceneItemId=item)['sceneItemTransform']
            got=(actual.get('sourceWidth',0),actual.get('sourceHeight',0))
            if any(isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0 for value in got):raise geometry_error('invalid capture dimensions')
            if min(got)>0:
                if got!=tuple(size):raise geometry_error('capture size '+str(got)+' != '+str(tuple(size)))
                return actual
            if attempt<4:time.sleep(.55) # bounded source initialization,worker only
        raise geometry_error('capture remained zero-sized after initialization')

    def verify_transform(self,actual,expected):
        for key in ('positionX','positionY','scaleX','scaleY','rotation','alignment','cropLeft','cropTop','cropRight','cropBottom','boundsType'):
            if key not in actual:raise geometry_error('missing readback '+key)
            value=actual[key];wanted=expected[key]
            if isinstance(wanted,(int,float)):
                tolerance=1e-5 if key.startswith('scale') else .01
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or abs(value-wanted)>tolerance:
                    raise geometry_error('stale transform '+key)
            elif value!=wanted:raise geometry_error('stale transform '+key)

    def execute(self, plan, game, output):
        self.created = []; self.changed = False
        rectangle,crop=overlay_transform(plan,game,output) # validate reviewed sizes before any mutation
        state = self.check()
        if plan['collection'].casefold() in {s.casefold() for s in state['names']}:
            raise ObsError(key='error_collision')
        if (state['width'], state['height']) != (plan['width'], plan['height']):
            raise ObsError(key='error_canvas')
        self.previous = (state['collection'], state['scene'])
        try:
            # A lost response could mean creation succeeded. Undo still restores the old selection.
            self.changed = True
            self.step(self.tr('create_collection',name=plan['collection']), 'CreateSceneCollection',
                      created=self.tr('created_collection',name=plan['collection']), sceneCollectionName=plan['collection'])
            self.step(self.tr('activate_collection'), 'SetCurrentSceneCollection', sceneCollectionName=plan['collection'])
            for scene in (GAME_SCENE, OVERLAY_SCENE):
                self.step(self.tr('create_scene',name=scene), 'CreateScene', created=self.tr('created_scene',name=scene), sceneName=scene)
            game_item = self.step(self.tr('capture_game'), 'CreateInput', created=self.tr('created_input',name=GAME_INPUT),
                sceneName=GAME_SCENE, inputName=GAME_INPUT, inputKind='window_capture',
                inputSettings=capture_settings(game),
                sceneItemEnabled=True)['sceneItemId']
            for i, delay in enumerate(render_delay_parts(plan['latency']), 1):
                self.step(self.tr('delay',index=i,delay=delay), 'CreateSourceFilter', created=self.tr('delay',index=i,delay=delay),
                    sourceName=GAME_INPUT, filterName=f'DragonLens Delay {i}', filterKind='gpu_delay', filterSettings={'delay_ms': delay})
            if not plan['latency']: self.progress(self.tr('no_delay'))
            output_item = self.step(self.tr('capture_output'), 'CreateInput', created=self.tr('created_input',name=OUTPUT_INPUT),
                sceneName=OVERLAY_SCENE, inputName=OUTPUT_INPUT, inputKind='window_capture',
                inputSettings=dict(capture_settings(output),method=2),
                sceneItemEnabled=True)['sceneItemId']
            game_transform=fit_game_transform(plan,game)
            output_scale=rectangle[2]/(output.rect[2]-crop['cropLeft']-crop['cropRight'])
            output_transform=dict(neutral_transform(rectangle[0],rectangle[1],output_scale),**crop)
            nested_transform=neutral_transform()
            def place(scene,item,transform):
                self.step(self.tr('place',name=scene),'SetSceneItemTransform',sceneName=scene,sceneItemId=item,sceneItemTransform=transform)
            place(GAME_SCENE,game_item,game_transform)
            place(OVERLAY_SCENE,output_item,output_transform)
            nested=self.step(self.tr('nest'),'CreateSceneItem',created=self.tr('created_nested'),sceneName=GAME_SCENE,sourceName=OVERLAY_SCENE,sceneItemEnabled=True)['sceneItemId']
            place(GAME_SCENE,nested,nested_transform)
            self.step(self.tr('z_order'),'SetSceneItemIndex',sceneName=GAME_SCENE,sceneItemId=nested,sceneItemIndex=1)
            self.step(self.tr('activate_game'),'SetCurrentProgramScene',sceneName=GAME_SCENE)
            # Window Capture initializes only when showing. Validate real source
            # and raster sizes/transforms after activating the NEW reviewed scene.
            observed_game=self.capture_dimensions(GAME_SCENE,game_item,game.rect[2:])
            observed_output=self.capture_dimensions(OVERLAY_SCENE,output_item,output.rect[2:])
            observed_nested=self.capture_dimensions(GAME_SCENE,nested,(plan['width'],plan['height']))
            for actual,expected in ((observed_game,game_transform),(observed_output,output_transform),(observed_nested,nested_transform)):
                self.verify_transform(actual,expected)
            actual_rect,actual_crop=overlay_transform(dict(plan,game_transform=observed_game,nested_transform=observed_nested),game,output)
            if actual_crop!=crop or any(abs(a-b)>.02 for a,b in zip(actual_rect,rectangle)):raise geometry_error('effective mapping differs from reviewed geometry')
            self.geometry=dict(source_size=game.rect[2:],raster_size=output.rect[2:],roi=plan.get('subtitle_rect',plan['output_rect']),game_transform=game_transform,output_transform=output_transform,nested_transform=nested_transform)
            log.info('OBS geometry verified: source=%s raster=%s roi=%s',self.geometry['source_size'],self.geometry['raster_size'],self.geometry['roi'])
            if applied_delay(self.client)!=plan['latency']:raise ObsError(key='error_delay_readback')
            self.progress(self.tr('skip_output'))
            return self.geometry
        except Cancelled: raise
        except Exception:
            self.progress(self.tr('partial'))
            try: self.undo()
            except Exception as error: self.progress(self.tr('failed',step=self.tr('restore_collection'),reason=safe_error(error,self.tr)))
            raise

    def undo(self):
        if not self.changed or not self.previous: return
        self.step(self.tr('restore_collection'), 'SetCurrentSceneCollection', sceneCollectionName=self.previous[0])
        self.step(self.tr('restore_scene'), 'SetCurrentProgramScene', sceneName=self.previous[1])
        self.changed = False
        self.progress(self.tr('kept',items='\n'.join(self.created or [self.tr('incomplete')])))


_workers=set()
_shutting_down=False


class Operation(QObject):
    """Lifetime independent of every dialog; contains data and connection state."""
    owner_result=Signal(str)
    def __init__(self,owner,factory,running,resolver):
        super().__init__(None)
        self.tr=translator(owner); self.factory=factory; self.running=running; self.resolver=resolver
        self.config=owner.settings.get(); self.client=None; self.session=None; self.password=''
        self.lock=threading.RLock(); self.cancel=threading.Event(); self.closing=False
        self.active=None; self.reported=False; self._report_started=False; self.restore_on_close=False
        slot=getattr(owner,'obs_setup_result',None)
        if slot is None and hasattr(owner,'status'): slot=owner.status.setText
        if slot: self.owner_result.connect(slot,Qt.ConnectionType.QueuedConnection)
    def check_cancel(self):
        if self.cancel.is_set(): raise Cancelled()
    def progress(self,message):
        with self.lock: worker=self.active
        if worker and not self.closing and not _shutting_down: worker.progress.emit(message)
    def register(self,client):
        with self.lock: self.client=client; closed=self.closing
        if closed: client.close(); raise Cancelled()
    def connect(self,recovery=False):
        if not recovery: self.check_cancel()
        if self.factory is ObsClient:
            client=self.factory(self.password,register=None if recovery else self.register)
        else: client=self.factory(self.password)
        if recovery:
            with self.lock: self.client=client
        else: self.register(client); self.check_cancel()
        return client
    @Slot()
    def request_close(self):
        with self.lock:
            if self.closing: return
            self.closing=True; self.cancel.set(); client=self.client; active=self.active
        # Socket close can block; never perform it on the UI thread.
        if client: threading.Thread(target=client.close,name='OBS-interrupt',daemon=True).start()
        if active is None:
            worker=Worker(self,lambda:None,cleanup=True); worker.start()
    def finish_closed(self):
        with self.lock:
            if self._report_started: return
            self._report_started=True
        result=self.tr('cancel_no_changes')
        try:
            if self.restore_on_close and self.session and self.session.changed:
                self.session.client=self.connect(recovery=True)
                self.session.cancelled=lambda:False
                self.session.undo(); result=self.tr('cancel_restored')
            elif self.session and self.session.changed: result=self.tr('closed')
            elif self.session and self.session.created: result=self.tr('restored')
        except Exception as error:
            result=self.tr('cancel_restore_failed',reason=safe_error(error,self.tr))
            log.warning('%s',result)
        finally:
            if self.client:
                try: self.client.close()
                except Exception: pass
            self.password=''
        self.reported=True
        if not _shutting_down: self.owner_result.emit(result)
        log.info('%s',result)


class Worker(QThread):
    """Parentless, retained until Qt reports that its native thread has ended."""
    result=Signal(object)
    progress=Signal(str)
    def __init__(self,operation,task,cleanup=False):
        super().__init__(None); self.operation=operation; self.task=task; self.cleanup=cleanup
        self.finished.connect(self.retire,Qt.ConnectionType.QueuedConnection)
    def start(self):
        _workers.add(self)
        with self.operation.lock: self.operation.active=self
        super().start()
    def requestInterruption(self):
        super().requestInterruption(); self.operation.request_close()
    @Slot()
    def retire(self):
        # Use Qt's native finished signal, never an early Python completion
        # notification, and join thread-local cleanup before deleting QThread.
        if self.isRunning(): QTimer.singleShot(10,self.retire); return
        self.wait(); _workers.discard(self); self.deleteLater()
    def run(self):
        operation=self.operation; outcome=(False,operation.tr('cancelled'))
        try:
            if not self.cleanup: operation.check_cancel()
            outcome=(True,self.task())
        except Exception as error:
            outcome=(False,safe_error(error,operation.tr))
            if not operation.closing: log.warning('%s',outcome[1])
        finally:
            self.task=None
            with operation.lock:
                closed=operation.closing
                if not closed: operation.active=None
            if closed:
                operation.finish_closed()
                with operation.lock: operation.active=None
            if not _shutting_down:
                if not operation.closing: self.result.emit(outcome)


def shutdown_workers():
    global _shutting_down
    _shutting_down=True
    workers=list(_workers)
    for worker in workers: worker.operation.request_close()
    for worker in list(_workers): worker.wait(20000)


class ObsReadyDialog(QDialog):
    def __init__(self,owner,client_factory=ObsClient,running=obs_running,resolver=resolve_target,check_only=False):
        super().__init__(owner)
        self.owner=owner; self.operation=Operation(owner,client_factory,running,resolver); self.tr=self.operation.tr
        self.client_factory=client_factory; self.running=running; self.resolver=resolver
        self.config=self.operation.config; self.client=None; self.session=None; self.state=None; self.worker=None
        self.check_only=check_only; self.plan=None; self.game=None; self.secret=''
        self._outcome=None; self._done=None; self.missing_box=None; self.help_dialog=None; self.password_dialog=None
        self.destroyed.connect(self.operation.request_close)
        self.setWindowTitle(self.tr('check_title' if check_only else 'title')); self.resize(680,580)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        layout=QVBoxLayout(self)
        self.status=QLabel(self.tr('checking')); self.status.setWordWrap(True); layout.addWidget(self.status)
        row=QHBoxLayout(); self.streaming=QRadioButton(self.tr('streaming')); self.recording=QRadioButton(self.tr('recording'))
        self.streaming.setChecked(True); row.addWidget(self.streaming); row.addWidget(self.recording); layout.addLayout(row)
        self.actions=QPlainTextEdit(); self.actions.setReadOnly(True); layout.addWidget(self.actions)
        row=QHBoxLayout(); self.run_button=QPushButton(self.tr('run')); self.undo_button=QPushButton(self.tr('undo')); self.cancel_button=QPushButton(self.tr('cancel'))
        for button in (self.run_button,self.undo_button,self.cancel_button): row.addWidget(button)
        words=getattr(owner,'tr',None); self.guide_button=QPushButton((words.values if getattr(words,'code',None)=='hu' else _EN)['help.obs.button'])
        self.guide_button.clicked.connect(self.show_help); row.addWidget(self.guide_button); layout.addLayout(row)
        self.run_button.setEnabled(False); self.undo_button.setEnabled(False)
        self.run_button.setToolTip(self.tr('plan_required')); self.undo_button.setToolTip(self.tr('no_undo'))
        if check_only:
            for widget in (self.streaming,self.recording,self.run_button,self.undo_button): widget.hide()
        self.run_button.clicked.connect(self.run_plan); self.undo_button.clicked.connect(self.undo); self.cancel_button.clicked.connect(self.reject)
        self.streaming.toggled.connect(self.show_plan)
        from PySide6.QtWidgets import QApplication
        app=QApplication.instance()
        if not getattr(app,'_obs_shutdown_hook',False):
            app.aboutToQuit.connect(shutdown_workers); app._obs_shutdown_hook=True
        QTimer.singleShot(0,self.preflight)
    def busy(self): return self.worker is not None
    def work(self,task,done):
        if self.operation.closing or self.busy(): return
        self.run_button.setEnabled(False); self.undo_button.setEnabled(False)
        self.streaming.setEnabled(False); self.recording.setEnabled(False)
        for widget in (self.run_button,self.undo_button,self.streaming,self.recording): widget.setToolTip(self.tr('wait'))
        self._done=done; self._outcome=None; self.worker=Worker(self.operation,task)
        self.worker.progress.connect(self.progress_ready,Qt.ConnectionType.QueuedConnection)
        self.worker.result.connect(self.result_ready,Qt.ConnectionType.QueuedConnection)
        self.worker.finished.connect(self.work_finished,Qt.ConnectionType.QueuedConnection)
        self.worker.start()
    @Slot(str)
    def progress_ready(self,message):
        if not self.operation.closing: self.actions.appendPlainText(message)
    @Slot(object)
    def result_ready(self,result):
        if not self.operation.closing: self._outcome=result
    @Slot()
    def work_finished(self):
        self.worker=None
        if self.operation.closing: return
        callback=self._done; self._done=None
        self.run_button.setToolTip(self.tr('plan_done')); self.undo_button.setToolTip(self.tr('no_undo'))
        if callback and self._outcome is not None: callback(*self._outcome)
    @Slot()
    def preflight(self):
        if self.operation.closing: return
        if self.config['capture_mode']!='window':
            self.failure(self.tr('error_source'));return # Manual monitor instructions; no connection/credential read.
        operation=self.operation
        def check():
            if not operation.running(): return ('not_running',None)
            operation.check_cancel(); operation.password=read_key(PASSWORD_TARGET)
            operation.check_cancel(); return ('connect' if operation.password else 'password',None)
        self.work(check,self.checked)
    def checked(self,ok,result):
        if self.operation.closing: return
        if not ok: self.failure(result); return
        stage,_=result
        if stage=='not_running': self.show_missing(); return
        if self.help_dialog: self.help_dialog.reject()
        if stage=='password':
            dialog=QDialog(self); self.password_dialog=dialog; dialog.setWindowTitle(self.tr('password_title'))
            box=QVBoxLayout(dialog); box.addWidget(QLabel(self.tr('password_label')))
            field=QLineEdit(); field.setEchoMode(QLineEdit.EchoMode.Password); box.addWidget(field)
            remember=QCheckBox(self.tr('remember')); box.addWidget(remember)
            buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
            buttons.button(QDialogButtonBox.StandardButton.Ok).setText(self.tr('ok'))
            buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(self.tr('cancel'))
            buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); box.addWidget(buttons)
            if dialog.exec()!=QDialog.DialogCode.Accepted:
                self.password_dialog=None; self.reject(); return
            if self.operation.closing: return
            self.operation.password=field.text(); field.clear(); self.password_dialog=None
            self.connect_obs(remember.isChecked())
        else: self.connect_obs(False)
    def show_missing(self):
        if self.operation.closing: return
        box=QDialog(self); box.setWindowTitle(self.tr('title')); box.setModal(True)
        layout=QVBoxLayout(box); message=QLabel(self.tr('not_running')); message.setWordWrap(True); layout.addWidget(message)
        buttons=QHBoxLayout(); box.retry_button=QPushButton(self.tr('retry')); box.cancel_button=QPushButton(self.tr('cancel')); box.help_button=QPushButton(self.guide_button.text())
        for button in (box.retry_button,box.cancel_button,box.help_button): buttons.addWidget(button)
        box.retry_button.clicked.connect(self.retry_missing); box.cancel_button.clicked.connect(box.reject)
        box.help_button.clicked.connect(self.show_help); layout.addLayout(buttons)
        self.missing_box=box; box.finished.connect(self.missing_finished)
        box.open(); QTimer.singleShot(0,self.show_missing_help)
    @Slot()
    def show_missing_help(self):
        if not self.operation.closing and self.missing_box:
            # A second failed Retry must not put a new error window above the
            # still-open modal guide and block its mirrored Retry button.
            if self.help_dialog and self.help_dialog.isVisible(): self.help_dialog.hide()
            self.show_help()
    @Slot(int)
    def missing_finished(self,result):
        if self.operation.closing: return
        self.missing_box=None
        if result==int(QMessageBox.StandardButton.Retry): self.preflight()
        elif result!=int(QMessageBox.StandardButton.Help): self.reject()
    @Slot()
    def retry_missing(self):
        if self.operation.closing or self.busy(): return
        if self.missing_box: self.missing_box.done(int(QMessageBox.StandardButton.Retry))
        else: self.preflight()
    @Slot()
    def show_help(self):
        if self.operation.closing: return
        if self.help_dialog and self.help_dialog.isVisible(): self.help_dialog.raise_(); return
        from .dialogs import HelpDialog
        language=getattr(self.owner,'tr',None)
        self.help_dialog=HelpDialog(language if hasattr(language,'code') else I18n('en'),self,retry=self.retry_missing if self.missing_box else None)
        self.help_dialog.show()
    def connect_obs(self,remember=False):
        operation=self.operation; resolver=self.resolver; check_only=self.check_only
        def connect():
            if not operation.running(): raise ObsError(key='not_running')
            client=operation.connect(); operation.check_cancel()
            operation.session=SetupSession(client,progress=operation.progress,tr=operation.tr,cancelled=operation.cancel.is_set)
            if operation.config['capture_mode']!='window': raise ObsError(key='error_source')
            record=operation.config['window_sources'].get(operation.config['selected_window'])
            try: game=resolver(record)
            except ObsError:
                if check_only: return (CAPTURE_MISSING,None)
                raise
            operation.check_cancel()
            state=check_capture(client,game) if check_only else operation.session.check()
            operation.check_cancel()
            if remember and operation.password: save_key(operation.password,PASSWORD_TARGET)
            return state,game
        self.work(connect,self.connected)
    def connected(self,ok,result):
        if self.operation.closing: return
        self.client=self.operation.client; self.session=self.operation.session; self.secret=''
        if not ok: self.failure(result+'\n\n'+self.tr('setup_hint')); return
        state,self.game=result
        if self.check_only:
            message=self.tr('capture_ok' if state==CAPTURE_OK else 'capture_missing')
            self.status.setText(message); self.actions.setPlainText(message+'\n\n'+self.tr('check_note'))
            self.cancel_button.setText(self.tr('close')); return
        self.state=state; self.streaming.setEnabled(True); self.recording.setEnabled(True); self.show_plan()
    @Slot()
    def show_plan(self):
        if not self.state or self.busy() or self.operation.closing: return
        try:
            mode='recording' if self.recording.isChecked() else 'streaming'
            self.plan=dict(collection=collection_name(mode,self.state['names']),latency=self.config['streamer']['target_latency_ms'],
                width=self.state['width'],height=self.state['height'],output_rect=output_rect(self.config,self.game),
                subtitle_rect=subtitle_rect(self.config,self.game),output_size=self.config['streamer']['output_size'])
            parts=render_delay_parts(self.plan['latency']); t=self.tr
            self.actions.setPlainText('\n'.join([
                t('plan_collection',name=self.plan['collection']),t('plan_scenes',game=GAME_SCENE,overlay=OVERLAY_SCENE),
                t('plan_game',hwnd=self.game.hwnd,process=self.game.process),t('title_warning'),
                t('plan_matching',mode=t('match_exe' if self.game.exe_unique else 'match_title')),
                t('plan_output'),t('plan_above'),t('plan_latency',latency=self.plan['latency'],count=len(parts),chain=', '.join(map(str,parts))),
                t('plan_canvas',width=self.plan['width'],height=self.plan['height']),t('plan_check',mode=t(mode),warning=t('output_warning')),
                t('plan_active',name=GAME_SCENE),t('plan_consent'),t('plan_rerun')]))
            self.status.setText(t('review')); self.run_button.setEnabled(True)
        except Exception as error: self.failure(safe_error(error,self.tr))
    @Slot()
    def run_plan(self):
        if not self.plan or self.busy() or self.operation.closing: return
        self.actions.clear(); self.status.setText(self.tr('creating')); self.owner.open_output()
        output_record=dict(hwnd=int(self.owner.output.winId()),pid=os.getpid(),process=Path(sys.executable).name)
        operation=self.operation; plan=dict(self.plan); expected=self.game; resolver=self.resolver
        operation.restore_on_close=True
        def execute():
            game=resolver(operation.config['window_sources'][operation.config['selected_window']])
            if game!=expected: raise ObsError(key='error_changed')
            output=resolver(output_record); operation.check_cancel()
            operation.session.progress=operation.progress
            return operation.session.execute(plan,game,output)
        self.work(execute,self.completed)
    def completed(self,ok,result):
        if self.operation.closing: return
        self.operation.restore_on_close=not ok
        self.status.setText(self.tr('complete') if ok else result)
        if ok and hasattr(self.owner,'obs_delay_confirmed'):self.owner.obs_delay_confirmed(self.plan['latency'])
        if ok and hasattr(self.owner,'obs_geometry_confirmed'):self.owner.obs_geometry_confirmed(result)
        if not ok: self.actions.appendPlainText(self.tr('failed',step=self.tr('run'),reason=result)+'\n'+self.tr('inspect'))
        self.undo_button.setEnabled(bool(self.session.changed)); self.cancel_button.setText(self.tr('close'))
    @Slot()
    def undo(self):
        if not self.session or self.busy() or self.operation.closing: return
        operation=self.operation
        self.work(operation.session.undo,self.restored)
    def restored(self,ok,result):
        if self.operation.closing: return
        self.status.setText(self.tr('restored') if ok else result); self.undo_button.setEnabled(bool(self.session.changed))
    def failure(self,reason):
        if self.operation.closing: return
        self.status.setText(reason); self.run_button.setEnabled(False)
        QMessageBox.warning(self,self.tr('title'),reason)
    def finish_close(self,result):
        if self.operation.closing: return
        self.operation.request_close()
        for child in (self.help_dialog,self.missing_box,self.password_dialog):
            if child: child.reject()
        self._done=None; self.secret=''
        super().done(result)
    def accept(self): self.finish_close(QDialog.DialogCode.Accepted)
    def reject(self): self.finish_close(QDialog.DialogCode.Rejected)
    def done(self,result): self.finish_close(result)
    def closeEvent(self,event):
        self.reject(); event.accept()


def open_ready(owner): ObsReadyDialog(owner).exec()
def open_capture_check(owner): ObsReadyDialog(owner,check_only=True).exec()
