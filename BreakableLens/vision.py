"""Local screen matching. No captured pixels leave this worker."""
import time
from pathlib import Path
import cv2 as cv
import mss
import numpy as np
from PySide6.QtCore import QThread, Signal

cv.setNumThreads(2)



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



SCALES = (1., .8, 1.25, .65, .9, 1.1, 1.5)
KERNEL = np.ones((7,7), np.uint8)


def foreground(image):
    """Reject border-connected pixels similar to the dominant border color."""
    lab = cv.cvtColor(image, cv.COLOR_BGR2LAB).astype(np.int16)
    rim = np.concatenate((lab[0], lab[-1], lab[:, 0], lab[:, -1]))
    delta = np.abs(lab - np.median(rim, axis=0))
    floor = ((delta[:,:,0] < 36) & (delta[:,:,1] + delta[:,:,2] < 23)).astype(np.uint8)
    _, components = cv.connectedComponents(floor)
    edge = np.unique(np.concatenate((components[0], components[-1],
                                     components[:,0], components[:,-1])))
    mask = (~np.isin(components, edge[edge != 0])).astype(np.uint8)
    mask = cv.morphologyEx(mask, cv.MORPH_CLOSE, np.ones((3,3), np.uint8))
    if .20 <= mask.mean() <= .96 and image[mask != 0].std() > 5:
        return mask
    return np.ones(image.shape[:2], np.uint8)


def descriptor(image, mask):
    # Use a bounded patch for color and masked shape verification at every scale.
    h,w = mask.shape
    factor = min(1., 48/max(h,w))
    dims = (max(4,round(w*factor)),max(4,round(h*factor)))
    valid = cv.resize(mask, dims, interpolation=cv.INTER_NEAREST) != 0
    tile = cv.resize(image, dims, interpolation=cv.INTER_AREA)
    gray = cv.cvtColor(tile, cv.COLOR_BGR2GRAY)
    if valid.sum() < 12 or gray[valid].std() < 4:
        valid[:] = True
    values = gray[valid].astype(np.float32)
    values -= values.mean()
    unit = values / max(float(np.linalg.norm(values)), 1e-6)
    return dims, valid, unit, cv.cvtColor(tile, cv.COLOR_BGR2LAB)[valid]


def verify(patch, desc, coarse, color_check):
    dims, valid, unit, colors = desc
    tile = cv.resize(patch, dims, interpolation=cv.INTER_AREA)
    gray = cv.cvtColor(tile, cv.COLOR_BGR2GRAY)[valid].astype(np.float32)
    gray -= gray.mean()
    norm = float(np.linalg.norm(gray))
    if norm < 1:
        return 0.
    detail = float(np.dot(unit, gray)) / norm
    similarity = .25 * coarse + .75 * detail
    if color_check:
        # Lab distinguishes hue from luminance. Allow small lighting changes.
        actual = cv.cvtColor(tile, cv.COLOR_BGR2LAB)[valid]
        light, a, b = cv.absdiff(actual, colors).mean(axis=0)
        penalty = max(0., a+b-9) / 130 + max(0., light-28) / 480
        similarity -= min(.40, penalty)
    return min(1., similarity)


def track(previous, detections, now):
    """Pair by class and overlap. Keep a stable box through one brief miss."""
    updated = []
    available = set(range(len(previous)))
    for box in detections:
        x,y,w,h,score,name,tint = box
        best, overlap = None, .22
        for i in available:
            old, seen, _ = previous[i]
            if old[5] != name or now-seen > 1.5:
                continue
            a,b,c,d = old[:4]
            area = max(0,min(a+c,x+w)-max(a,x))*max(0,min(b+d,y+h)-max(b,y))
            iou = area / (w*h+c*d-area)
            if iou > overlap:
                best, overlap = i, iou
        if best is not None:
            available.remove(best)
            old = previous[best][0]
            weight = .32 if overlap > .65 else .10
            coords = tuple(round(new + weight*(prior-new)) for prior,new in zip(old[:4],box[:4]))
            box = (*coords, .75*score+.25*old[4], name,tint)
        updated.append((box,now,False))
    for i in available:
        old,seen,missed = previous[i]
        if not missed and now-seen <= .4:
            updated.append((old,seen,True))
    return updated[:100]


def opencl_gpu(requested):
    try:
        cv.ocl.setUseOpenCL(bool(requested))
        if requested and cv.ocl.useOpenCL():
            device = cv.ocl.Device.getDefault()
            if device.type() & cv.ocl.Device_TYPE_GPU:
                return True
        cv.ocl.setUseOpenCL(False)
    except (cv.error, AttributeError, RuntimeError):
        pass
    return False


def peaks(scene, tile, threshold, accelerated):
    # Keep the correlation and local-maximum filtering on the same backend.
    scores = cv.matchTemplate(scene, tile, cv.TM_CCOEFF_NORMED)
    local = cv.dilate(scores, KERNEL)
    if accelerated:
        maxima = cv.bitwise_and(cv.compare(scores, local, cv.CMP_EQ),
                                cv.compare(scores, float(threshold), cv.CMP_GE)).get()
    else:
        maxima = (scores >= threshold) & (scores == local)
    ys,xs = np.nonzero(maxima)
    if not len(xs):
        return ()
    if accelerated:
        scores = scores.get()
    values = scores[ys,xs]
    return [(int(xs[k]),int(ys[k]),float(values[k])) for k in np.argsort(values)[-60:]]


class Detector(QThread):
    results = Signal(object)
    failed = Signal(str)

    def __init__(self, references, multiscale, options):
        super().__init__()
        self.references = references
        self.scales = SCALES if multiscale else (1.,)
        self.options = options

    def templates(self, size, ratio):
        bank = []
        for name, color, path, minimum in self.references:
            if self.isInterruptionRequested():
                break
            image = read_image(path)
            mask = foreground(image) if self.options["mask"] else np.ones(image.shape[:2],np.uint8)
            gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
            desc = descriptor(image, mask)
            # Restrict the proposal step to the foreground bounding rectangle.
            left,top,bw,bh = cv.boundingRect(mask)
            if min(bw,bh)<8 or gray[top:top+bh,left:left+bw].std()<4:
                left,top,bw,bh = 0,0,gray.shape[1],gray.shape[0]
            shape = gray[top:top+bh,left:left+bw]
            seen = set()
            for scale in self.scales:
                h,w = [round(n*scale*ratio) for n in gray.shape]
                if w>size[0] or h>size[1] or min(w,h)<8 or (w,h) in seen:
                    continue
                seen.add((w,h))
                dx,dy = round(left*w/gray.shape[1]),round(top*h/gray.shape[0])
                tw = min(w-dx,round(bw*w/gray.shape[1]))
                th = min(h-dy,round(bh*h/gray.shape[0]))
                if min(tw,th)<6:
                    continue
                tile = cv.resize(shape, (tw,th), interpolation=cv.INTER_AREA)
                if tile.std() >= 4:
                    bank.append((name,color,minimum,tile,desc,dx,dy,w,h))
        return bank

    def run(self):
        try:
            with mss.mss() as capture:
                display = next(m for m in capture.monitors[1:] if m["left"] == m["top"] == 0)
                sw,sh = display["width"],display["height"]
                l,t,r,b = self.options["margins"]
                left,top = round(sw*l/100),round(sh*t/100)
                width,height = sw-left-round(sw*r/100),sh-top-round(sh*b/100)
                area = dict(left=left,top=top,width=width,height=height)
                ratio = min(1., 1080/width, 900/height)
                size = (round(width*ratio),round(height*ratio))
                neural = None
                if "neural" in self.options:
                    from neural import Model
                    neural = Model(*self.options["neural"])
                    size = (width,height)
                    bank = []
                else:
                    bank = self.templates(size, ratio)
                if self.isInterruptionRequested():
                    return
                if not bank and neural is None:
                    raise ValueError("No templates fit. Try a larger scan area or different crops.")
                gpu = opencl_gpu(neural is None and self.options["gpu"])
                previous = []
                last = time.monotonic()
                while not self.isInterruptionRequested():
                    started = time.monotonic()
                    shot = np.asarray(capture.grab(area))
                    if shot.shape[:2] != (height,width):
                        raise RuntimeError("Display changed. Restart scanning.")
                    if neural:
                        found = neural.detect(cv.cvtColor(shot,cv.COLOR_BGRA2BGR))
                    else:
                        bgr = cv.cvtColor(cv.resize(shot,size,interpolation=cv.INTER_AREA),cv.COLOR_BGRA2BGR)
                        scene = cv.cvtColor(bgr,cv.COLOR_BGR2GRAY)
                        if gpu:
                            try:
                                device_scene = cv.UMat(scene)
                            except (cv.error,RuntimeError):
                                gpu = opencl_gpu(False)
                        found = []
                        for name,color,minimum,tile,desc,dx,dy,w,h in bank:
                            if self.isInterruptionRequested():
                                return
                            cutoff = max(.38,minimum-.18)
                            if gpu:
                                try:
                                    hits = peaks(device_scene,cv.UMat(tile),cutoff,True)
                                except (cv.error,RuntimeError,AttributeError,TypeError):
                                    gpu = opencl_gpu(False)
                            if not gpu:
                                hits = peaks(scene,tile,cutoff,False)
                            for px,py,coarse in hits:
                                x,y = px-dx,py-dy
                                if x<0 or y<0 or x+w>size[0] or y+h>size[1]:
                                    continue
                                score = verify(bgr[y:y+h,x:x+w],desc,coarse,self.options["color"])
                                if score >= minimum:
                                    found.append((x,y,w,h,score,name,color))
                    boxes = suppress(found)
                    now = time.monotonic()
                    if self.options["tracking"]:
                        previous = track(previous,boxes,now)
                        # A carried box must never displace a current observation.
                        boxes = [box for box,_,missed in previous if not missed]
                        for old,_,missed in previous:
                            if missed and len(boxes)<100:
                                x,y,w,h = old[:4]
                                if not any(x < a+c and a < x+w and y < b+d and b < y+h
                                           for a,b,c,d,*_ in boxes):
                                    boxes.append(old)
                    sx,sy = width/size[0],height/size[1]
                    mapped = [(left+x*sx,top+y*sy,w*sx,h*sy,*rest)
                              for x,y,w,h,*rest in boxes]
                    backend = "YOLO CPU" if neural else ("OpenCL" if gpu else "CPU")
                    fps = 1/max(now-last,.001)
                    last = now
                    self.results.emit(((sw,sh),mapped,backend,fps))
                    self.msleep(max(1,int(100-(now-started)*1000)))
        except Exception as exc:
            self.failed.emit(str(exc))
