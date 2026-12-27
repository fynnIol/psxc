"""TensorRT process boundary. Keep CUDA separate from Qt and DirectML."""
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time

ROOT = Path(os.environ["LOCALAPPDATA"])/"BreakableLens"
PYTHON = ROOT/"Trainer-RTX/Scripts/python.exe"


def available():
    return PYTHON.is_file() and (PYTHON.parents[1]/"Lib/site-packages/tensorrt_bindings").is_dir()


def scan(worker, area, size):
    job, categories, threshold = worker.options["neural"]
    ids = json.loads((job/"job.json").read_text(encoding="utf8"))["ids"]
    labels = [categories.get(uid) for uid in ids]
    if not any(labels):
        raise ValueError("Enable at least one category included in the trained model.")
    region = [area[k] for k in ("left","top","width","height")]
    args = [str(PYTHON),"-u",str(Path(__file__).with_name("rtx.py")),str(job),
            json.dumps(region),str(threshold),json.dumps([bool(v) for v in labels])]
    latest = queue.Queue(1)
    worker.results.emit((size,[],"Loading NVIDIA runtime",0.))
    with (ROOT/"rtx.log").open("w",encoding="utf8") as log:
        child = subprocess.Popen(args,stdout=subprocess.PIPE,stderr=log,stdin=subprocess.PIPE,
                                 cwd=PYTHON.parents[1],creationflags=subprocess.CREATE_NO_WINDOW)
        def receive():
            for line in child.stdout:
                if not line.startswith(b"LENS "):
                    continue
                try:
                    latest.get_nowait()
                except queue.Empty:
                    pass
                latest.put(line[5:])
        reader = threading.Thread(target=receive,daemon=True)
        reader.start()
        try:
            fps = 0.
            began = None
            count = 0
            previous = []
            while not worker.isInterruptionRequested():
                try:
                    data = json.loads(latest.get(timeout=.04))
                except queue.Empty:
                    if child.poll() is not None:
                        raise RuntimeError("NVIDIA worker stopped")
                    continue
                if isinstance(data,str):
                    worker.results.emit((size,[],data,0.))
                    continue
                rows,ms = data
                now = time.monotonic()
                boxes = [(x+region[0],y+region[1],w,h,score,*labels[k])
                         for x,y,w,h,score,k in rows if labels[k]]
                if worker.options["tracking"]:
                    from vision import track
                    previous = track(previous,boxes,now)
                    boxes = [b for b,_,miss in previous if not miss]
                    for old,_,miss in previous:
                        if not miss or len(boxes)>=100:
                            continue
                        x,y,w,h = old[:4]
                        if not any(x<a+c and a<x+w and y<b+d and b<y+h for a,b,c,d,*_ in boxes):
                            boxes.append(old)
                if began is None:
                    began = now
                else:
                    count += 1
                    if now-began>=.5:
                        fps = count/(now-began)
                        began,count = now,0
                worker.results.emit((size,boxes,f"DXGI • TensorRT FP16 • {ms:.1f} ms",fps))
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()
            reader.join()
            child.stdout.close()
            child.stdin.close()
