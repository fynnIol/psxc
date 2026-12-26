"""Bounded latest-frame capture and native D3D11 search."""
import ctypes as ct
import threading
import time
from pathlib import Path

import cv2 as cv
import mss
import numpy as np


def load_native():
    lib = ct.WinDLL(str(Path(__file__).with_name("lens_gpu.dll")))
    ptr, u = ct.c_void_p, ct.c_uint
    for name, result, args in (
        ("open_screen",ptr,[u,u,u,u]), ("next_frame",ct.c_int,[ptr,ptr]),
        ("close_screen",None,[ptr]), ("open_matcher",ptr,[u,u]),
        ("match_frame",ct.c_int,[ptr,ptr,ptr,u,ptr]), ("close_matcher",None,[ptr]),
    ):
        function = getattr(lib,name)
        function.argtypes, function.restype = args, result
    return lib


class Frames:
    def __init__(self, area, fast):
        self.area = area
        self.period = 1/(120 if fast else 30)
        self.wake = threading.Condition()
        self.stop = threading.Event()
        self.error = self.latest = None
        self.backend = "DXGI"
        self.thread = threading.Thread(target=self.capture,daemon=True,name="Lens capture")

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self,*args):
        self.stop.set()
        self.thread.join()

    def get(self):
        with self.wake:
            self.wake.wait_for(lambda:self.latest is not None or self.error is not None,.055)
            if self.error:
                raise self.error
            frame,self.latest = self.latest,None
            return frame

    def publish(self,frame,stamp):
        with self.wake:
            self.latest = frame
            self.wake.notify()
        self.stop.wait(max(0,self.period-(time.perf_counter()-stamp)))

    def capture(self):
        a = self.area
        try:
            lib = load_native()
            screen = lib.open_screen(a["left"],a["top"],a["width"],a["height"])
            if screen:
                try:
                    while not self.stop.is_set():
                        start = time.perf_counter()
                        image = np.empty((a["height"],a["width"],4),np.uint8)
                        status = lib.next_frame(screen,image.ctypes.data)
                        if status<0:
                            break
                        if status:
                            self.publish(image,start)
                finally:
                    lib.close_screen(screen)
        except (OSError,AttributeError):
            pass
        if self.stop.is_set():
            return
        self.backend = "MSS"
        try:
            with mss.mss() as cap:
                while not self.stop.is_set():
                    start = time.perf_counter()
                    self.publish(np.asarray(cap.grab(a)),start)
        except Exception as exc:
            with self.wake:
                self.error = exc
                self.wake.notify()


class Proposals:
    def __init__(self,bank,size):
        self.lib = load_native()
        width,height = size
        self.cells = np.empty((24,(height+15)//16,(width+15)//16),np.uint32)
        self.params = np.zeros((len(bank),65,4),np.float32)
        # Stratified samples and zero-centered, unit-length weights for NCC.
        rng = np.random.default_rng(19)
        for k,entry in enumerate(bank):
            tile = entry[3]
            h,w = tile.shape
            ys,xs = np.indices((8,8))
            y = ((ys.ravel()+rng.random(64))*h/8).astype(np.int32)
            x = ((xs.ravel()+rng.random(64))*w/8).astype(np.int32)
            weights = tile[y,x].astype(np.float32)
            weights -= weights.mean()
            if np.linalg.norm(weights)<1e-3:
                y[0],x[0] = np.unravel_index(int(tile.argmax()),tile.shape)
                y[1],x[1] = np.unravel_index(int(tile.argmin()),tile.shape)
                weights = tile[y,x].astype(np.float32)
                weights -= weights.mean()
            self.params[k,0,:3] = w,h,max(.36,entry[2]-.25)
            self.params[k,1:,0] = y*width+x
            self.params[k,1:,1] = weights/max(1e-6,float(np.linalg.norm(weights)))
        self.handle = self.lib.open_matcher(width,height)
        if not self.handle:
            raise OSError("No Direct3D 11 compute device")

    def close(self):
        if self.handle:
            self.lib.close_matcher(self.handle)
            self.handle = None

    def search(self,scene,indices,bank):
        batch = self.params[indices]
        n = len(indices)
        if not self.lib.match_frame(self.handle,scene.ctypes.data,batch.ctypes.data,n,self.cells.ctypes.data):
            raise OSError("D3D dispatch failed")
        rows = []
        for idx,cells in zip(indices,self.cells[:n]):
            ys,xs = np.nonzero(cells)
            hits = []
            if len(xs):
                values = cells[ys,xs]
                tile = bank[idx][3]
                h,w = tile.shape
                low = max(.38,bank[idx][2]-.18)
                for i in np.argsort(values)[-60:]:
                    tid = int(values[i]) & 255
                    x = int(xs[i])*16 + tid%16
                    y = int(ys[i])*16 + tid//16
                    # Confirm sampled proposals against all pixels, including nearby offsets.
                    x0,y0 = max(0,x-1),max(0,y-1)
                    roi = scene[y0:y+h+1,x0:x+w+1]
                    _,score,_,(dx,dy) = cv.minMaxLoc(cv.matchTemplate(roi,tile,cv.TM_CCOEFF_NORMED))
                    if score >= low:
                        hits.append((x0+dx,y0+dy,score))
            rows.append(hits)
        return rows

