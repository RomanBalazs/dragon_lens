"""Use installed Windows debug APIs/DbgHelp on our own offline pytest child.

No symbol server/download, no heap dump. Only local module/function stacks.
"""
from pathlib import Path
import sys,os,ctypes as C,json,time,subprocess,struct
from ctypes import wintypes as W
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(Path(__file__).resolve().parent))
from diagnose248 import QA,HISTORICAL
k=C.WinDLL('kernel32',use_last_error=True);d=C.WinDLL('dbghelp',use_last_error=True)
k.WaitForDebugEvent.argtypes=[C.c_void_p,W.DWORD];k.ContinueDebugEvent.argtypes=[W.DWORD,W.DWORD,W.DWORD]
k.OpenThread.argtypes=[W.DWORD,W.BOOL,W.DWORD];k.OpenThread.restype=W.HANDLE
k.GetThreadContext.argtypes=[W.HANDLE,C.c_void_p];k.CloseHandle.argtypes=[W.HANDLE]
d.SymSetOptions.argtypes=[W.DWORD]
d.SymInitializeW.argtypes=[W.HANDLE,W.LPCWSTR,W.BOOL]
d.SymRefreshModuleList.argtypes=[W.HANDLE]
d.SymCleanup.argtypes=[W.HANDLE]
k.GetProcessId.argtypes=[W.HANDLE];k.GetProcessId.restype=W.DWORD
d.SymGetModuleBase64.argtypes=[W.HANDLE,C.c_ulonglong];d.SymGetModuleBase64.restype=C.c_ulonglong
d.SymFromAddr.argtypes=[W.HANDLE,C.c_ulonglong,C.c_void_p,C.c_void_p]
d.StackWalk64.argtypes=[W.DWORD,W.HANDLE,W.HANDLE,C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p]
ps=C.WinDLL('psapi');ps.GetModuleFileNameExW.argtypes=[W.HANDLE,W.HMODULE,W.LPWSTR,W.DWORD]
k.ReadProcessMemory.argtypes=[W.HANDLE,C.c_void_p,C.c_void_p,C.c_size_t,C.c_void_p]

def frames(process,tid):
    thread=k.OpenThread(0x48,False,tid)
    if not thread:return [{'error':'OpenThread','code':C.get_last_error()}]
    try:
        raw=C.create_string_buffer(1232+16);address=(C.addressof(raw)+15)&~15
        context=(C.c_ubyte*1232).from_address(address)
        C.c_uint32.from_address(address+48).value=0x10000b
        if not k.GetThreadContext(thread,address):return [{'error':'GetThreadContext','code':C.get_last_error()}]
        rip=C.c_ulonglong.from_address(address+248).value;rsp=C.c_ulonglong.from_address(address+152).value;rbp=C.c_ulonglong.from_address(address+160).value
        stack=C.create_string_buffer(4096)
        for offset,value in [(0,rip),(32,rbp),(48,rsp)]:
            C.c_ulonglong.from_buffer(stack,offset).value=value;C.c_uint32.from_buffer(stack,offset+12).value=3
        d.SymRefreshModuleList(process);out=[{'own_process_registers':{n:hex(C.c_ulonglong.from_address(address+off).value) for n,off in [('rax',120),('rcx',128),('rdx',136),('r8',184),('r9',192)]}}];seen=set()
        for _ in range(64):
            pc=C.c_ulonglong.from_buffer(stack,0).value
            if not pc:break
            if pc in seen:
                if not d.StackWalk64(0x8664,process,thread,stack,address,None,C.cast(d.SymFunctionTableAccess64,C.c_void_p),C.cast(d.SymGetModuleBase64,C.c_void_p),None):break
                continue
            seen.add(pc);base=d.SymGetModuleBase64(process,pc)
            name=C.create_unicode_buffer(1024);ps.GetModuleFileNameExW(process,W.HMODULE(base),name,1024)
            symbol=C.create_string_buffer(1024);C.c_uint32.from_buffer(symbol,0).value=88;C.c_uint32.from_buffer(symbol,80).value=900
            displacement=C.c_ulonglong();ok=d.SymFromAddr(process,pc,C.byref(displacement),symbol)
            function=C.string_at(C.addressof(symbol)+84).decode(errors='replace') if ok else ''
            out.append(dict(module=Path(name.value).name if name.value else '?',function=function,offset=hex(pc-base) if base else hex(pc)))
            if not d.StackWalk64(0x8664,process,thread,stack,address,None,C.cast(d.SymFunctionTableAccess64,C.c_void_p),C.cast(d.SymGetModuleBase64,C.c_void_p),None):
                out.append({'unwind_error':C.get_last_error()});break
        # Sanitized fallback: potential return PCs, NOT a proven unwind. Never
        # persist stack bytes/arguments/absolute pointers or process memory.
        memory=C.create_string_buffer(8192);read=C.c_size_t()
        if k.ReadProcessMemory(process,rsp,memory,len(memory),C.byref(read)):
            candidates=[]
            for off in range(0,read.value-7,8):
                pc=struct.unpack_from('<Q',memory.raw,off)[0];base=d.SymGetModuleBase64(process,pc)
                if not base or pc in seen:continue
                seen.add(pc);name=C.create_unicode_buffer(1024);ps.GetModuleFileNameExW(process,W.HMODULE(base),name,1024)
                symbol=C.create_string_buffer(1024);C.c_uint32.from_buffer(symbol,0).value=88;C.c_uint32.from_buffer(symbol,80).value=900
                displacement=C.c_ulonglong();ok=d.SymFromAddr(process,pc,C.byref(displacement),symbol)
                candidates.append(dict(module=Path(name.value).name,function=C.string_at(C.addressof(symbol)+84).decode(errors='replace') if ok else '',offset=hex(pc-base)))
                if len(candidates)>=48:break
            out.append({'heuristic_stack_candidates_not_unwound':candidates})
        return out
    finally:k.CloseHandle(thread)

def main():
    label=sys.argv[1];args=sys.argv[2:];plain='--plain' in args
    if plain:args.remove('--plain')
    args=args or HISTORICAL+['-q']
    ledger_path=QA/'C-runs.json';ledger=json.loads(ledger_path.read_text()) if ledger_path.exists() else []
    verification=(os.environ.get('DRAGONLENS_QA_VERIFICATION')=='owner-lifetime-correction'
                  and label=='C18-final-minimal-debug')
    assert len(ledger)<12 or verification,'Initial diagnostic cap reached'
    symbols=QA/'symbols';symbols.mkdir(exist_ok=True)
    env=dict(os.environ,_NT_SYMBOL_PATH=str(symbols),_NT_ALT_SYMBOL_PATH='')
    script='--script' in args
    if script:args.remove('--script')
    command=([sys.executable,'-X','faulthandler',*args] if script else [sys.executable,'-X','faulthandler','-m','pytest',*args] if plain else
             [sys.executable,str(Path(__file__).with_name('diagnose248.py')),'--child',label,*args])
    events=[];began=time.perf_counter();handles={};initial_breaks=set();exit_code=None;process_events=[]
    with (QA/(label+'-stdout.txt')).open('w',encoding='utf-8') as stdout,(QA/(label+'-stderr.txt')).open('w',encoding='utf-8') as stderr:
        # Windows venv python.exe is a redirector. Debug its OWN child tree too,
        # otherwise the actual interpreter would not be debugged at all.
        process=subprocess.Popen(command,cwd=ROOT,env=env,creationflags=1,stdout=stdout,stderr=stderr)
        d.SymSetOptions(0x80000|0x200|0x4|0x2|0x1000|0x20000|0x80|0x2000000)
        while time.perf_counter()-began<300:
            event=C.create_string_buffer(176)
            if not k.WaitForDebugEvent(event,1000):continue
            kind,pid,tid=struct.unpack_from('<III',event.raw);data=C.addressof(event)+16;status=0x10002
            if kind==3:
                handle=W.HANDLE(C.c_void_p.from_address(data+8).value)
                initialized=bool(d.SymInitializeW(handle,str(symbols),False))
                handles[pid]=(handle,initialized)
                process_events.append(dict(pid=pid,handle_pid=k.GetProcessId(handle),symbol_init=initialized,symbol_error=C.get_last_error() if not initialized else 0))
                (QA/(label+'-processes.json')).write_text(json.dumps(process_events,indent=2),encoding='utf-8')
                file=C.c_void_p.from_address(data).value
                if file:k.CloseHandle(file)
            elif kind==6:
                file=C.c_void_p.from_address(data).value
                if file:k.CloseHandle(file)
            elif kind==1:
                code=C.c_uint32.from_address(data).value;first=C.c_uint32.from_address(data+152).value
                first_break=code==0x80000003 and pid not in initial_breaks
                if code==0x80000003:initial_breaks.add(pid)
                interesting=code in (0x40000015,0xc0000005,0xc0000409,0xc0000374) or (code==0x80000003 and not first_break)
                if interesting:
                    handle,initialized=handles.get(pid,(None,False))
                    if handle and not initialized:
                        d.SymCleanup(handle);initialized=bool(d.SymInitializeW(handle,str(symbols),False))
                    entry=dict(at=time.perf_counter()-began,code=f'0x{code:08X}',first_chance=first,process_id=pid,thread_id=tid,symbol_init=initialized,symbol_error=C.get_last_error() if not initialized else 0,frames=frames(handle,tid) if initialized else [])
                    events.append(entry);(QA/(label+'-native.json')).write_text(json.dumps(events,indent=2),encoding='utf-8')
                status=0x10002 if code==0x80000003 and not interesting else 0x80010001
            elif kind==5:
                if pid==process.pid:exit_code=C.c_uint32.from_address(data).value
                if pid in handles:d.SymCleanup(handles[pid][0])
            k.ContinueDebugEvent(pid,tid,status)
            if kind==5 and pid==process.pid:break
        if exit_code is None:process.terminate()
        observed=process.wait(timeout=10)
    row=dict(label=label,command=command,debugger='Windows DEBUG_PROCESS own child tree + installed DbgHelp; local symbols only',exit_code=observed,exit_hex=f'0x{observed&0xffffffff:08X}',timeout=exit_code is None,wall_sec=time.perf_counter()-began,native_events=len(events),specific_hypothesis=os.environ.get('DRAGONLENS_QA_HYPOTHESIS',''))
    ledger.append(row);ledger_path.write_text(json.dumps(ledger,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
if __name__=='__main__':main()
