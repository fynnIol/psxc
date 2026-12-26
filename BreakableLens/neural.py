"""Run a fixed-size YOLOv8 detection export on a captured BGR image."""
import json
import os
from pathlib import Path
import cv2 as cv
import numpy as np


class Model:
    def __init__(self, job, categories, threshold,gpu=True):
        import importlib.util
        spec = importlib.util.find_spec("onnxruntime")
        capi = Path(spec.origin).parent / "capi"
        self.dlls = os.add_dll_directory(str(capi))
        import onnxruntime as ort
        self.path = str(job/"model.onnx")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 3
        self.session = None
        self.backend = "YOLO CPU"
        if gpu and "DmlExecutionProvider" in ort.get_available_providers():
            options.enable_mem_pattern = False
            options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            try:
                self.session = ort.InferenceSession(self.path,options,
                    providers=["DmlExecutionProvider","CPUExecutionProvider"])
                if "DmlExecutionProvider" in self.session.get_providers():
                    self.backend = "YOLO DirectML"
            except Exception:
                self.session = None
        if self.session is None:
            self.cpu()
        self.key = self.session.get_inputs()[0].name
        ids = json.loads((job/"job.json").read_text(encoding="utf8"))["ids"]
        self.labels = [categories.get(uid) for uid in ids]
        self.input = np.empty((640,640,3),np.uint8)
        self.threshold = threshold
        if not any(self.labels):
            raise ValueError("Enable at least one category included in the trained model.")

    def cpu(self):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = ort.InferenceSession(self.path,options,providers=["CPUExecutionProvider"])
        self.backend = "YOLO CPU"

    def detect(self, frame):
        h,w = frame.shape[:2]
        scale = min(640/w,640/h)
        tw,th = max(1,round(w*scale)),max(1,round(h*scale))
        left, top = (640-tw)//2, (640-th)//2
        image = self.input
        image.fill(114)
        # Drop alpha after scaling instead of converting the entire screen.
        small = cv.resize(frame,(tw,th))
        image[top:top+th,left:left+tw] = cv.cvtColor(small,cv.COLOR_BGRA2BGR)
        tensor = cv.dnn.blobFromImage(image,1/255.,swapRB=True)
        try:
            pred = self.session.run(None,{self.key:tensor})[0][0].T
        except Exception:
            if self.backend=="YOLO CPU":
                raise
            self.cpu()
            pred = self.session.run(None,{self.key:tensor})[0][0].T
        scores = pred[:,4:]
        if scores.shape[1] != len(self.labels):
            raise ValueError("Model and category list disagree. Select another model.")
        conf = scores.max(axis=1)
        indices = np.flatnonzero(conf >= self.threshold)
        result = []
        for i in indices[np.argsort(conf[indices])[::-1][:1000]]:
            label = self.labels[scores[i].argmax()]
            if label is None:
                continue
            cx,cy,bw,bh = pred[i,:4]
            x1 = max(0,round((cx-bw/2-left)*w/tw))
            y1 = max(0,round((cy-bh/2-top)*h/th))
            x2 = min(w,round((cx+bw/2-left)*w/tw))
            y2 = min(h,round((cy+bh/2-top)*h/th))
            if x2-x1 >= 3 and y2-y1 >= 3:
                result.append((x1,y1,x2-x1,y2-y1,float(conf[i]),*label))
        return result

