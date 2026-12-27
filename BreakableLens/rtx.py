"""Isolated RTX worker. Never imports the UI or sends pixels through IPC."""
import ctypes as ct
import os, sys, json, hashlib, time
from pathlib import Path
site = Path(sys.prefix)/"Lib/site-packages"
paths = [site/"torch/lib",site/"tensorrt_libs",site/"nvidia/cuda_runtime/bin"]
os.environ["PATH"] = os.pathsep.join([*map(str,paths),os.environ["PATH"]])
handles = [os.add_dll_directory(str(p)) for p in paths if p.exists()]
import torch
import tensorrt_bindings as trt
logger = trt.Logger(trt.Logger.WARNING)


def engine_path(job):
    raw = (job/"model.onnx").read_bytes()
    tag = (trt.__version__+torch.cuda.get_device_name(0)).encode()
    path = job/("fp16-"+hashlib.sha256(raw+tag).hexdigest()[:24]+".engine")
    if path.exists():
        return path
    builder = trt.Builder(logger)
    network = builder.create_network(0)
    parser = trt.OnnxParser(network,logger)
    if not parser.parse(raw):
        raise ValueError(str([str(parser.get_error(i)) for i in range(parser.num_errors)]))
    config = builder.create_builder_config()
    config.set_flag(trt.BuilderFlag.FP16)
    config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE, 1024**3)
    plan = builder.build_serialized_network(network,config)
    if plan is None:
        raise RuntimeError("TensorRT could not compile this model")
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_bytes(bytes(plan))
    tmp.replace(path)
    return path


if __name__ == "__main__" and sys.argv[1] == "--build":
    print(engine_path(Path(sys.argv[2])))
    sys.exit(0)

import queue
import threading
from torchvision.ops import nms

ptr, num = ct.c_void_p, ct.c_uint
ref = ct.POINTER(ptr)


def bind(lib, name, result, *args):
    f = getattr(lib,name)
    f.restype, f.argtypes = result, args
    return f


def check(code):
    if code:
        raise RuntimeError(f"CUDA graphics interop failed ({code})")


def send(value):
    print("LENS "+json.dumps(value,separators=(",",":")),flush=True)


class Frames:
    """Only one pending frame. Producer never overwrites a CUDA-owned slot."""
    def __init__(self,area):
        lib = ct.WinDLL(str(Path(__file__).with_name("lens_gpu.dll")))
        rt = ct.WinDLL(str(site/"torch/lib/cudart64_12.dll"))
        self.capture = bind(lib,"neural_frame",ct.c_int,ptr,num)
        self.close = bind(lib,"close_neural",None,ptr)
        buffer = bind(lib,"neural_buffer",ptr,ptr,num)
        register = bind(rt,"cudaGraphicsD3D11RegisterResource",ct.c_int,ref,ptr,num)
        self.unregister = bind(rt,"cudaGraphicsUnregisterResource",ct.c_int,ptr)
        self.map = bind(rt,"cudaGraphicsMapResources",ct.c_int,ct.c_int,ref,ptr)
        self.unmap = bind(rt,"cudaGraphicsUnmapResources",ct.c_int,ct.c_int,ref,ptr)
        self.address = bind(rt,"cudaGraphicsResourceGetMappedPointer",ct.c_int,ref,ct.POINTER(ct.c_size_t),ptr)
        self.handle = bind(lib,"open_neural",ptr,num,num,num,num)(*area)
        if not self.handle:
            raise RuntimeError("DXGI unavailable")
        self.resources = []
        self.free = queue.Queue()
        self.ready = queue.Queue(1)
        self.stop = threading.Event()
        for i in range(3):
            r = ptr()
            check(register(ct.byref(r),buffer(self.handle,i),0))
            self.resources.append(r)
            self.free.put(i)
        self.thread = threading.Thread(target=self.produce,daemon=True)
        self.thread.start()

    def produce(self):
        while not self.stop.is_set():
            i = self.free.get()
            status = self.capture(self.handle,i)
            if not status:
                self.free.put(i)
                continue
            try:
                self.free.put(self.ready.get_nowait())
            except queue.Empty:
                pass
            self.ready.put(i if status>0 else -1)
            if status<0:
                return

    def infer(self,context,key,stream):
        i = self.ready.get()
        if i<0:
            raise RuntimeError("Desktop duplication stopped")
        start = time.perf_counter()
        r = self.resources[i]
        check(self.map(1,ct.byref(r),stream))
        try:
            p, length = ptr(),ct.c_size_t()
            check(self.address(ct.byref(p),ct.byref(length),r))
            if length.value < 640*640*12 or not context.set_tensor_address(key,p.value):
                raise RuntimeError("Invalid GPU input")
            if not context.execute_async_v3(stream):
                raise RuntimeError("TensorRT inference failed")
        finally:
            check(self.unmap(1,ct.byref(r),stream))
            self.free.put(i)
        return start

    def finish(self):
        self.stop.set()
        self.thread.join(1)
        if not self.thread.is_alive():
            torch.cuda.synchronize()
            for r in self.resources:
                self.unregister(r)
            self.close(self.handle)


@torch.inference_mode()
def run(job,area,threshold,enabled):
    torch.cuda.set_device(0)
    torch.set_num_threads(1)
    send("Preparing TensorRT FP16")
    plan = engine_path(job)
    runtime = trt.Runtime(logger)
    engine = runtime.deserialize_cuda_engine(plan.read_bytes())
    if engine is None:
        raise RuntimeError("Engine incompatible with NVIDIA runtime")
    context = engine.create_execution_context()
    inp,out = sorted([engine.get_tensor_name(i) for i in range(engine.num_io_tensors)],
                     key=lambda k:engine.get_tensor_mode(k)!=trt.TensorIOMode.INPUT)
    if tuple(engine.get_tensor_shape(inp))!=(1,3,640,640) or any(
            engine.get_tensor_dtype(k)!=trt.float32 for k in (inp,out)):
        raise ValueError("Unexpected model input or output")
    stream = torch.cuda.Stream()
    torch.cuda.set_stream(stream)
    result = torch.empty(tuple(engine.get_tensor_shape(out)),device="cuda",dtype=torch.float32)
    if result.shape[1]!=len(enabled)+4 or not context.set_tensor_address(out,result.data_ptr()):
        raise ValueError("Model labels mismatch")
    mask = torch.tensor(enabled,device="cuda",dtype=torch.bool)
    w,h = area[2:]
    scale = 640/max(w,h)
    tw,th = [max(1,int(n*scale+.5)) for n in (w,h)]
    left,top = (640-tw)//2,(640-th)//2
    send("Connecting DXGI to CUDA")
    frames = Frames(area)
    try:
        while True:
            start = frames.infer(context,inp,stream.cuda_stream)
            pred = result[0].T
            conf,classes = pred[:,4:].max(1)
            scores,idx = conf.masked_fill(~mask[classes],-1.).topk(512)
            xywh = pred.index_select(0,idx)[:,:4]
            center,rad = xywh[:,:2],xywh[:,2:]*.5
            boxes = torch.cat((center-rad,center+rad),1)
            keep = nms(boxes,scores,.45)[:100]
            rows = torch.cat((boxes,scores[:,None],classes[idx,None].float()),1).index_select(0,keep).tolist()
            found = []
            for a,b,c,d,score,k in rows:
                if score<threshold:
                    break
                x,y = max(0,round((a-left)*w/tw)),max(0,round((b-top)*h/th))
                x2,y2 = min(w,round((c-left)*w/tw)),min(h,round((d-top)*h/th))
                if x2-x>=3 and y2-y>=3:
                    found.append([x,y,x2-x,y2-y,round(score,5),int(k)])
            send([found,round((time.perf_counter()-start)*1000,2)])
    finally:
        frames.finish()


if __name__=="__main__":
    # EOF also stops a worker whose parent was closed unexpectedly.
    def watch_parent():
        os.read(0,1)
        os._exit(0)
    threading.Thread(target=watch_parent,daemon=True).start()
    run(Path(sys.argv[1]),json.loads(sys.argv[2]),float(sys.argv[3]),json.loads(sys.argv[4]))
