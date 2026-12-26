"""Run with the isolated training Python, never in the GUI process."""
import json
import os
from pathlib import Path
import sys
import shutil


def train(job):
    os.environ.update(YOLO_VERBOSE="False", YOLO_AUTOINSTALL="false",
                      YOLO_CONFIG_DIR=str(job.parent.parent / "config"),
                      MPLBACKEND="Agg", WANDB_MODE="disabled")
    from ultralytics import YOLO, settings
    settings.update({"sync": False, "hub": False, "wandb": False, "mlflow": False,
                     "clearml": False, "comet": False})
    import torch
    torch.set_num_threads(max(1, min(6, (os.cpu_count() or 2)//2)))
    config = json.loads((job/"job.json").read_text(encoding="utf8"))
    print("Preparing YOLOv8n weights…", flush=True)
    model = YOLO("yolov8n.pt")

    def report(runner):
        print(f"\nLENS_EPOCH {runner.epoch+1} {runner.epochs}", flush=True)

    model.add_callback("on_fit_epoch_end", report)
    model.train(data=str(job/"data.yaml"), epochs=config["epochs"], imgsz=640,
                device="cpu", batch=4, workers=0, amp=False, plots=False,
                project=str(job), name="fit", exist_ok=True, cache=False,
                close_mosaic=0, patience=12, seed=24, verbose=False)
    best = Path(model.trainer.best)
    if not best.is_file():
        raise RuntimeError("Training ended without a best checkpoint.")
    print("Exporting best model for Lens…", flush=True)
    export = YOLO(str(best)).export(format="onnx", imgsz=640, opset=17,
                                    dynamic=False, simplify=False, device="cpu")
    shutil.copyfile(export, job/"model.onnx")
    # Publish a pointer only after a complete export. Prior runs remain usable.
    marker = job.parent/"current.tmp"
    marker.write_text(job.name,encoding="utf8")
    marker.replace(job.parent/"current.txt")
    print("Model ready", flush=True)


if __name__ == "__main__":
    train(Path(sys.argv[1]).resolve())

