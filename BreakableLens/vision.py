"""Local screen matching. No captured pixels leave this worker."""
import time
import os
from contextlib import ExitStack
from pipeline import Frames, Proposals
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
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
    if not accelerated and scores.max() < threshold:
        return ()
    local = cv.dilate(scores, KERNEL)
    if accelerated:
        maxima = cv.bitwise_and(cv.compare(scores, local, cv.CMP_EQ),
                                cv.compare(scores, float(threshold), cv.CMP_GE)).get()
    else:
        maxima = (scores >= threshold) & (scores == local)
    points = cv.findNonZero(maxima if accelerated else maxima.view(np.uint8))
    if points is None:
        return ()
    xs,ys = points[:,0].T
    if accelerated:
        scores = scores.get()
    values = scores[ys,xs]
    return [(int(xs[k]),int(ys[k]),float(values[k])) for k in np.argsort(values)[-60:]]


class Search:
    """Rotate global searches. Locally re-match detections on intervening frames."""
    def __init__(self,bank,options,gpu,pool,accelerator):
        self.bank = bank
        self.gpu = gpu
        self.fast = options["fast"]
        self.color = options["color"]
        self.pool = pool
        self.accelerator = accelerator
        self.device_tiles = {}
        self.last_hits = []
        self.cursor = 0
        self.limit = 24 if accelerator else 8
        self.batch = min(12 if accelerator else 4,len(bank)) if self.fast else len(bank)
        self.used = self.batch
        self.cost = 0

    def adapt(self,elapsed):
        if not self.fast:
            return
        # Leave headroom for capture, tracking and presenting the overlay.
        self.cost = .7*self.cost+.3*elapsed if self.cost else elapsed
        if self.cost > .024 and self.batch > 1:
            self.batch = max(1,int(self.batch*.7))
            self.cost = 0
        elif self.cost < .013 and self.batch < min(self.limit,len(self.bank)):
            self.batch += 1

    def global_hits(self,idx):
        entry = self.bank[idx]
        minimum,tile = entry[2:4]
        cutoff = max(.38,minimum-.18)
        if self.gpu:
            try:
                if idx not in self.device_tiles:
                    self.device_tiles[idx] = cv.UMat(tile)
                return peaks(self.device_scene,self.device_tiles[idx],cutoff,True)
            except (cv.error,RuntimeError,AttributeError,TypeError):
                self.gpu = opencl_gpu(False)
                self.device_tiles.clear()
        return peaks(self.scene,tile,cutoff,False)

    def scan(self,bgr,stopped):
        self.scene = cv.cvtColor(bgr,cv.COLOR_BGR2GRAY)
        height,width = self.scene.shape
        if self.gpu:
            try:
                self.device_scene = cv.UMat(self.scene)
            except (cv.error,RuntimeError):
                self.gpu = opencl_gpu(False)
        count = len(self.bank)
        self.used = self.batch
        indices = [(self.cursor+i)%count for i in range(self.batch)]
        self.cursor = (self.cursor+self.batch)%count
        found = []
        owners = {}

        def add(idx,px,py,coarse):
            name,color,minimum,tile,desc,dx,dy,w,h = self.bank[idx]
            x,y = px-dx,py-dy
            if x<0 or y<0 or x+w>width or y+h>height:
                return
            score = verify(bgr[y:y+h,x:x+w],desc,coarse,self.color)
            if score >= minimum:
                box = (x,y,w,h,score,name,color)
                owners[box] = idx
                found.append(box)

        # OpenCL is thread-local. Schedule only CPU correlation on worker threads.
        results = None
        if self.accelerator:
            try:
                results = self.accelerator.search(self.scene,indices,self.bank)
            except (OSError,cv.error):
                self.accelerator.close()
                self.accelerator = None
                self.limit = 8
                self.batch = min(self.batch,4)
        if results is None and self.fast and not self.gpu:
            results = self.pool.map(self.global_hits,indices)
        elif results is None:
            results = map(self.global_hits,indices)
        for idx,hits in zip(indices,results):
            if stopped():
                return []
            for hit in hits:
                add(idx,*hit)
        if self.used < count:
            for idx,box in self.last_hits:
                if idx in indices:
                    continue
                x,y,w,h = box[:4]
                minimum,tile,_,dx,dy = self.bank[idx][2:7]
                radius = max(8,min(40,max(w,h)//2))
                x0,y0 = max(0,x+dx-radius),max(0,y+dy-radius)
                roi = self.scene[y0:y+dy+tile.shape[0]+radius,
                                 x0:x+dx+tile.shape[1]+radius]
                response = cv.matchTemplate(roi,tile,cv.TM_CCOEFF_NORMED)
                _,score,_,(a,b) = cv.minMaxLoc(response)
                if score >= max(.38,minimum-.18):
                    add(idx,x0+a,y0+b,score)
        boxes = suppress(found)
        self.last_hits = [(owners[box],box) for box in boxes]
        return boxes


class Detector(QThread):
    results = Signal(object)
    failed = Signal(str)

    def __init__(self, references, multiscale, options):
        super().__init__()
        self.references = references
        self.scales = SCALES if multiscale else (1.,)
        self.options = options

    def templates(self, size, ratio):
        by_category = {}
        source = scene = None
        self.studio_count = 0
        self.manual_missing = False
        seen_crops = set()
        for name, color, path, minimum in self.references:
            if self.isInterruptionRequested():
                break
            from_studio = isinstance(path,tuple)
            if from_studio:
                filename,x,y,width,height = path
                if filename != source:
                    source = filename
                    scene = None
                    try:
                        scene = read_image(filename)
                    except (OSError,ValueError,cv.error):
                        continue
                if scene is None:
                    continue
                sh,sw = scene.shape[:2]
                x1,y1 = round(x*sw),round(y*sh)
                x2,y2 = min(sw,round((x+width)*sw)),min(sh,round((y+height)*sh))
                if min(x2-x1,y2-y1)<6:
                    continue
                image = scene[y1:y2,x1:x2]
                key = (name,image.shape,hash(image.tobytes()))
                if key in seen_crops:
                    continue
                seen_crops.add(key)
            else:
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
            variants = []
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
                    variants.append((name,color,minimum,tile,desc,dx,dy,w,h))
            if variants:
                by_category.setdefault(name,[]).append(variants)
                if from_studio:
                    self.studio_count += 1
            elif not from_studio:
                self.manual_missing = True
        # Interleave classes and references before visiting less common scales.
        refs = [v for group in zip_longest(*by_category.values()) for v in group if v]
        return [v for group in zip_longest(*refs) for v in group if v]

    def run(self):
        try:
            with ExitStack() as stack:
                capture = stack.enter_context(mss.mss())
                pool = stack.enter_context(ThreadPoolExecutor(max_workers=min(4,max(1,(os.cpu_count() or 2)//2))))
                display = next(m for m in capture.monitors[1:] if m["left"] == m["top"] == 0)
                sw,sh = display["width"],display["height"]
                l,t,r,b = self.options["margins"]
                left,top = round(sw*l/100),round(sh*t/100)
                width,height = sw-left-round(sw*r/100),sh-top-round(sh*b/100)
                area = dict(left=left,top=top,width=width,height=height)
                fast = self.options["fast"]
                ratio = min(1.,720/width,540/height) if fast else min(1.,1080/width,900/height)
                size = (round(width*ratio),round(height*ratio))
                neural = None
                if "neural" in self.options:
                    fallback = False
                    if fast and self.options["gpu"] and self.options.get("tensorrt",True):
                        import nvidia_worker
                        if nvidia_worker.available():
                            try:
                                nvidia_worker.scan(self,area,(sw,sh))
                                return
                            except Exception as err:
                                if self.isInterruptionRequested():
                                    return
                                fallback = True
                                try:
                                    with (nvidia_worker.ROOT/"rtx.log").open("a",encoding="utf8") as log:
                                        print(str(err),file=log)
                                except OSError:
                                    pass
                    from neural import Model
                    neural = Model(*self.options["neural"],gpu=self.options["gpu"])
                    size = (width,height)
                    bank = []
                else:
                    bank = self.templates(size, ratio)
                    if fast and not self.isInterruptionRequested() and (self.manual_missing or not bank):
                        ratio = min(1.,1080/width,900/height)
                        size = (round(width*ratio),round(height*ratio))
                        bank = self.templates(size,ratio)
                if self.isInterruptionRequested():
                    return
                if not bank and neural is None:
                    raise ValueError("No templates fit. Try a larger scan area or different crops.")
                accelerator = None
                if fast and neural is None and self.options["gpu"]:
                    try:
                        accelerator = Proposals(bank,size)
                        stack.callback(accelerator.close)
                    except (OSError,AttributeError):
                        pass
                gpu = opencl_gpu(neural is None and not fast and self.options["gpu"])
                search = None if neural else Search(bank,self.options,gpu,pool,accelerator)
                frames = stack.enter_context(Frames(area,fast))
                previous = []
                sample_start = time.monotonic()
                completed = 0
                fps = 0.
                last_shot = None
                while not self.isInterruptionRequested():
                    shot = frames.get()
                    if shot is None:
                        # A static DXGI desktop may produce no new pixels. Complete
                        # rotating template sweeps without queuing old frames.
                        if neural is not None or last_shot is None:
                            continue
                        shot = last_shot
                    last_shot = shot
                    started = time.monotonic()
                    if shot.shape[:2] != (height,width):
                        raise RuntimeError("Display changed. Restart scanning.")
                    if neural:
                        boxes = suppress(neural.detect(shot))
                    else:
                        small = cv.resize(shot,size,interpolation=cv.INTER_LINEAR if fast else cv.INTER_AREA)
                        boxes = search.scan(cv.cvtColor(small,cv.COLOR_BGRA2BGR),self.isInterruptionRequested)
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
                    backend = neural.backend if neural else ("D3D11" if search.accelerator else ("OpenCL" if search.gpu else "CPU"))
                    if neural and fallback:
                        backend += " (fallback)"
                    if fast and search:
                        backend += f" {search.used}/{len(bank)}"
                    if search and self.studio_count:
                        backend += f" • Studio {self.studio_count}"
                    finished = time.monotonic()
                    elapsed = finished-started
                    if search:
                        search.adapt(elapsed)
                    completed += 1
                    if finished-sample_start >= .5 or not fps:
                        fps = completed/max(finished-sample_start,.001)
                        sample_start,completed = finished,0
                    backend = f"{frames.backend} • {backend} • {elapsed*1000:.1f} ms"
                    self.results.emit(((sw,sh),mapped,backend,fps))
                    if not fast:
                        self.msleep(max(1,int(100-elapsed*1000)))
        except Exception as exc:
            self.failed.emit(str(exc))
