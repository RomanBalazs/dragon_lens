"""DeepL secrets reside in Windows Credential Manager, never in settings/logs."""
import ctypes
from ctypes import wintypes
import os

TARGET='Dragon989.DragonLens.DeepL'


class CREDENTIAL(ctypes.Structure):
    _fields_=[('Flags',wintypes.DWORD),('Type',wintypes.DWORD),('TargetName',wintypes.LPWSTR),
              ('Comment',wintypes.LPWSTR),('LastWritten',wintypes.FILETIME),
              ('CredentialBlobSize',wintypes.DWORD),('CredentialBlob',ctypes.POINTER(ctypes.c_ubyte)),
              ('Persist',wintypes.DWORD),('AttributeCount',wintypes.DWORD),('Attributes',ctypes.c_void_p),
              ('TargetAlias',wintypes.LPWSTR),('UserName',wintypes.LPWSTR)]


def _api():
    if os.name!='nt': raise OSError('Windows Credential Manager is required')
    api=ctypes.WinDLL('Advapi32',use_last_error=True)
    api.CredWriteW.argtypes=[ctypes.POINTER(CREDENTIAL),wintypes.DWORD]; api.CredWriteW.restype=wintypes.BOOL
    api.CredReadW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]; api.CredReadW.restype=wintypes.BOOL
    api.CredDeleteW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD]; api.CredDeleteW.restype=wintypes.BOOL
    api.CredFree.argtypes=[ctypes.c_void_p]
    return api


def save_key(secret, target=TARGET):
    if not secret.strip() or len(secret)>1000: raise ValueError('Invalid DeepL key')
    blob=secret.strip().encode('utf-16-le')
    buffer=(ctypes.c_ubyte*len(blob)).from_buffer_copy(blob)
    credential=CREDENTIAL(Type=1,TargetName=target,UserName='DragonLens',Persist=2,
                          CredentialBlobSize=len(blob),CredentialBlob=buffer)
    try:
        if not _api().CredWriteW(ctypes.byref(credential),0): raise ctypes.WinError(ctypes.get_last_error())
    finally:
        ctypes.memset(buffer,0,len(blob))


def read_key(target=TARGET):
    api=_api()
    pointer=ctypes.POINTER(CREDENTIAL)()
    if not api.CredReadW(target,1,0,ctypes.byref(pointer)):
        if ctypes.get_last_error()==1168: return ''
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(pointer.contents.CredentialBlob,pointer.contents.CredentialBlobSize).decode('utf-16-le')
    finally:
        api.CredFree(pointer)


def delete_key(target=TARGET):
    api=_api()
    if not api.CredDeleteW(target,1,0) and ctypes.get_last_error()!=1168:
        raise ctypes.WinError(ctypes.get_last_error())
