"""One-shot DXGI capture. Construct/grab/release on the capture worker only."""
import time
from PIL import Image


class DesktopCapture:
    def __init__(self, monitor):
        import sys
        sys.coinit_flags=0
        self.refresh_hz=getattr(monitor,'refresh_hz',60)
        # Enumerate again on every recreation, including hot-plug/access-lost recovery.
        from dxcam import DXCamera
        from dxcam.core.device import Device
        from dxcam.core.output import Output
        from dxcam.util.io import enum_dxgi_adapters
        self.camera = None
        for adapter in enum_dxgi_adapters():
            device = Device(adapter)
            for raw in device.enum_outputs():
                output = Output(raw)
                if output.devicename == monitor.device:
                    self.camera = DXCamera(output=output,device=device,region=None,output_color='BGRA',
                                           backend='dxgi',max_buffer_len=2)
                    return
        raise RuntimeError('DXGI monitor unavailable')

    def discard(self):
        self.camera.grab(new_frame_only=True)

    def grab(self, fresh=False, timeout=.025):
        frame=self.grab_raw(fresh,timeout)
        return self.to_image(frame) if frame is not None else None

    @staticmethod
    def to_image(frame):
        return Image.fromarray(frame[:,:,:3][:,:,::-1].copy())

    def grab_raw(self, fresh=False, timeout=.025):
        until = time.perf_counter()+timeout
        while True:
            frame = self.camera.grab(new_frame_only=fresh)
            if frame is not None:
                return frame
            if time.perf_counter() >= until: return None
            time.sleep(.001)

    def close(self):
        if self.camera:
            self.camera.release(); self.camera=None


def compositor_flush():
    import ctypes
    result=ctypes.windll.dwmapi.DwmFlush()
    if result: raise OSError('DwmFlush failed')
