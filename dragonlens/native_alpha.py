"""Exact physical RGBA presentation via Win32 UpdateLayeredWindow.

Qt's fractional-DPI backing-store rounding must not resize the capture canvas.
The shared Qt renderer still owns every pixel; this adapter only presents BGRA.
"""
import ctypes
from ctypes import wintypes as W
from PySide6.QtGui import QImage

class LayeredSurface:
    def __init__(self):
        self.user=ctypes.WinDLL('user32',use_last_error=True);self.gdi=ctypes.WinDLL('gdi32',use_last_error=True)
        self.dc=None;self.bitmap=None;self.old=None;self.bits=ctypes.c_void_p();self.size=None
        self.user.GetDC.argtypes=[W.HWND];self.user.GetDC.restype=W.HDC
        self.user.ReleaseDC.argtypes=[W.HWND,W.HDC]
        self.user.GetWindowRect.argtypes=[W.HWND,ctypes.POINTER(W.RECT)]
        self.gdi.CreateCompatibleDC.argtypes=[W.HDC];self.gdi.CreateCompatibleDC.restype=W.HDC
        self.gdi.SelectObject.argtypes=[W.HDC,W.HGDIOBJ];self.gdi.SelectObject.restype=W.HGDIOBJ
        self.gdi.DeleteDC.argtypes=[W.HDC];self.gdi.DeleteObject.argtypes=[W.HGDIOBJ]
        class Header(ctypes.Structure):
            _fields_=[('size',W.DWORD),('width',W.LONG),('height',W.LONG),('planes',W.WORD),('bits',W.WORD),
                ('compression',W.DWORD),('image_size',W.DWORD),('xppm',W.LONG),('yppm',W.LONG),('used',W.DWORD),('important',W.DWORD)]
        self.Header=Header
        self.gdi.CreateDIBSection.argtypes=[W.HDC,ctypes.POINTER(Header),W.UINT,ctypes.POINTER(ctypes.c_void_p),W.HANDLE,W.DWORD]
        self.gdi.CreateDIBSection.restype=W.HBITMAP
        class Blend(ctypes.Structure):_fields_=[('op',ctypes.c_ubyte),('flags',ctypes.c_ubyte),('alpha',ctypes.c_ubyte),('format',ctypes.c_ubyte)]
        self.Blend=Blend
        self.user.UpdateLayeredWindow.argtypes=[W.HWND,W.HDC,ctypes.POINTER(W.POINT),ctypes.POINTER(W.SIZE),
            W.HDC,ctypes.POINTER(W.POINT),W.DWORD,ctypes.POINTER(Blend),W.DWORD]
        self.user.UpdateLayeredWindow.restype=W.BOOL
    def close(self):
        if self.dc:
            if self.old:self.gdi.SelectObject(self.dc,self.old)
            if self.bitmap:self.gdi.DeleteObject(self.bitmap)
            self.gdi.DeleteDC(self.dc)
        self.dc=self.bitmap=self.old=None;self.size=None
    def present(self,hwnd,image):
        image=image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        size=(image.width(),image.height());screen=self.user.GetDC(None)
        try:
            if size!=self.size:
                self.close();self.dc=self.gdi.CreateCompatibleDC(screen)
                self.bitmap=self.gdi.CreateDIBSection(screen,ctypes.byref(self.Header(40,size[0],-size[1],1,32,0,size[0]*size[1]*4)),0,ctypes.byref(self.bits),None,0)
                if not self.dc or not self.bitmap:raise ctypes.WinError(ctypes.get_last_error())
                self.old=self.gdi.SelectObject(self.dc,self.bitmap);self.size=size
            ctypes.memmove(self.bits,image.constBits().tobytes(),image.sizeInBytes())
            rectangle=W.RECT()
            if not self.user.GetWindowRect(hwnd,ctypes.byref(rectangle)):raise ctypes.WinError(ctypes.get_last_error())
            point=W.POINT(rectangle.left,rectangle.top);origin=W.POINT(0,0);dimensions=W.SIZE(*size)
            if not self.user.UpdateLayeredWindow(hwnd,screen,ctypes.byref(point),ctypes.byref(dimensions),self.dc,
                ctypes.byref(origin),0,ctypes.byref(self.Blend(0,0,255,1)),2):raise ctypes.WinError(ctypes.get_last_error())
        finally:self.user.ReleaseDC(None,screen)
    def __del__(self):self.close()
