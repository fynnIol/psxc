"""Local screen matching. Only match coordinates and scores leave this worker."""
import time
from pathlib import Path
import cv2 as cv
import mss
import numpy as np
from PySide6.QtCore import QThread, Signal

cv.setNumThreads(2)
cv.ocl.setUseOpenCL(False)


def read_image(path):
    pixels = cv.imdecode(np.frombuffer(Path(path).read_bytes(), np.uint8), cv.IMREAD_COLOR)
    if pixels is None or min(pixels.shape[:2]) < 14:
        raise ValueError("Use an image at least 14 × 14 pixels.")
    if cv.cvtColor(pixels, cv.COLOR_BGR2GRAY).std() < 5:
        raise ValueError("Choose a crop with more detail.")
    return pixels


def suppress(found):
    # Suppress competing labels across all categories, keeping the strongest first.
    keep = []
    for candidate in sorted(found, key=lambda r: -r[4]):
        x, y, w, h = candidate[:4]
        for a, b, c, d, *_ in keep:
            area = max(0, min(x+w, a+c)-max(x, a)) * max(0, min(y+h, b+d)-max(y, b))
            if area > .48 * min(w*h, c*d):
                break
        else:
            keep.append(candidate)
            if len(keep) >= 100:
                break
    return keep


class Detector(QThread):
    results = Signal(object)
    failed = Signal(str)

    def __init__(self, references, threshold, multiscale):
        super().__init__()
        self.references = references
        self.threshold = threshold
        self.scales = (1., .8, 1.25) if multiscale else (1.,)

    def run(self):
        try:
            with mss.mss() as capture:
                # Windows per-monitor DPI aware primary display starts at (0,0).
                area = next(m for m in capture.monitors[1:] if m['left'] == m['top'] == 0)
                width, height = area['width'], area['height']
                ratio = min(1., 1280 / width)
                size = (round(width * ratio), round(height * ratio))
                bank = []
                for name, color, path in self.references:
                    if self.isInterruptionRequested():
                        return
                    image = read_image(path)
                    for scale in self.scales:
                        h, w = [round(n * scale * ratio) for n in image.shape[:2]]
                        if w > size[0] or h > size[1] or min(w,h) < 8:
                            continue
                        tile = cv.resize(image, (w,h), interpolation=cv.INTER_AREA)
                        gray = cv.cvtColor(tile, cv.COLOR_BGR2GRAY)
                        if gray.std() >= 4:
                            bank.append((name, color, gray, tile.mean(axis=(0,1))))
                if not bank:
                    raise ValueError("No usable templates. Try larger, tightly cropped references.")
                while not self.isInterruptionRequested():
                    started = time.monotonic()
                    shot = np.asarray(capture.grab(area))
                    if shot.shape[:2] != (height,width):
                        raise RuntimeError("Display changed. Restart scanning.")
                    rgb = cv.cvtColor(cv.resize(shot, size, interpolation=cv.INTER_AREA), cv.COLOR_BGRA2BGR)
                    scene = cv.cvtColor(rgb, cv.COLOR_BGR2GRAY)
                    found = []
                    for name, color, tile, avg in bank:
                        if self.isInterruptionRequested():
                            return
                        h,w = tile.shape
                        scores = cv.matchTemplate(scene, tile, cv.TM_CCOEFF_NORMED)
                        peaks = (scores >= self.threshold) & (scores == cv.dilate(scores, np.ones((7,7),np.uint8)))
                        ys,xs = np.where(peaks)
                        for k in np.argsort(scores[ys,xs])[-60:]:
                            x,y = int(xs[k]),int(ys[k])
                            delta = np.abs(rgb[y:y+h,x:x+w].mean(axis=(0,1))-avg).mean()
                            score = float(scores[y,x]) - min(.3, delta/400)
                            if score >= self.threshold:
                                found.append((x,y,w,h,score,name,color))
                    self.results.emit((size,suppress(found)))
                    self.msleep(max(1, int(180 - (time.monotonic()-started)*1000)))
        except Exception as exc:
            self.failed.emit(str(exc))

