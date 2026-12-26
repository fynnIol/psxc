"""Per-world screenshot annotation, dataset export and training controls."""
from collections import Counter
from datetime import datetime
from pathlib import Path
import hashlib
import json
import os
import random
import re
import shutil
from uuid import uuid4

from PySide6.QtCore import Qt, QRectF, Signal, QProcess, QProcessEnvironment, QSize
from PySide6.QtGui import QColor, QPen, QPainter, QImage, QPixmap, QIcon, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QVBoxLayout, QWidget,
    QPushButton, QLabel, QListWidget, QListWidgetItem, QFileDialog, QMessageBox,
    QProgressBar, QSpinBox, QPlainTextEdit, QCheckBox, QSplitter)

ROOT = Path(os.environ["LOCALAPPDATA"])/"BreakableLens"
TRAINER = ROOT/"Trainer-v1"/"Scripts"/"python.exe"


def folder(world):
    return ROOT/"Training"/world


def active_job(world):
    runs = folder(world)/"runs"
    pointer = runs/"current.txt"
    if pointer.exists():
        job = runs/pointer.read_text(encoding="utf8").strip()
        if job.parent == runs and (job/"model.onnx").is_file() and (job/"job.json").is_file():
            return job
    return None


def studio_boxes(world, groups):
    """Index saved boxes without decoding scenes or modifying the training set."""
    root = folder(world)
    index = root/"annotations.json"
    if not index.exists():
        return {}
    records = json.loads(index.read_text(encoding="utf8"))
    aliases = {uid:g["training_id"] for g in groups if "training_id" in g
               for uid in [g["training_id"], *g.get("aliases",[])]}
    result = {}
    for key, record in records.items():
        if not re.fullmatch(r"[0-9a-f]{64}",key) or record.get("negative"):
            continue
        path = root/"images"/(key+".png")
        if not path.is_file():
            continue
        for uid,x,y,w,h in record.get("boxes",[]):
            if uid in aliases and 0<=x<1 and 0<=y<1 and 0<w<=1 and 0<h<=1:
                result.setdefault(aliases[uid],[]).append((path,x,y,w,h))
    return result


def scan_boxes(boxes,fast):
    # Spread examples over sizes, always including the latest annotation.
    if not fast or len(boxes)<=12:
        return boxes
    ordered = sorted(boxes[:-1],key=lambda box:box[3]*box[4])
    return [boxes[-1]]+[ordered[round(i*(len(ordered)-1)/10)] for i in range(11)]


def write_json(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,indent=2),encoding="utf8")
    tmp.replace(path)


def dataset(root, records, names, epochs):
    labeled = {key:record for key,record in records.items() if record["boxes"]}
    if len(labeled)<2:
        raise ValueError("Label at least two different screenshots for training and validation.")
    classes = {k:{box[0] for box in v["boxes"]} for k,v in labeled.items()}
    used = set.union(*classes.values())
    if used - names.keys():
        raise ValueError("Some boxes belong to removed categories. Relabel or remove those boxes first.")
    ids = [uid for uid in names if uid in used]
    counts = Counter(uid for values in classes.values() for uid in values)
    keys = sorted(labeled)
    random.Random(24).shuffle(keys)
    holdout = set()
    for key in keys:
        if all(counts[uid]>1 for uid in classes[key]):
            holdout.add(key)
            counts.subtract(classes[key])
            if len(holdout)>=max(1,round(len(keys)*.2)):
                break
    if not holdout:
        raise ValueError("Add more labeled scenes. The validation split must leave every class in training.")
    job = root/"runs"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for split in ("train","val"):
        for kind in ("images","labels"):
            (job/kind/split).mkdir(parents=True)
    for key,record in records.items():
        if not record["boxes"] and not record.get("negative"):
            continue
        split = "val" if key in holdout else "train"
        shutil.copyfile(root/"images"/(key+".png"),job/"images"/split/(key+".png"))
        lines = [f"{ids.index(uid)} {x+w/2:.8f} {y+h/2:.8f} {w:.8f} {h:.8f}"
                 for uid,x,y,w,h in record["boxes"]]
        (job/"labels"/split/(key+".txt")).write_text("\n".join(lines),encoding="utf8")
    write_json(job/"job.json",dict(ids=ids,epochs=epochs,validation=sorted(holdout)))
    # Relative paths keep exported datasets movable.
    (job/"data.yaml").write_text("train: images/train\nval: images/val\nnames: "+
        json.dumps([names[k] for k in ids],ensure_ascii=False)+"\n",encoding="utf8")
    return job


class Canvas(QWidget):
    changed = Signal()
    def __init__(self, labels, colors):
        super().__init__()
        self.names,self.colors = labels,colors
        self.uid = next(iter(labels))
        self.setMinimumSize(360,245)
        self.setCursor(Qt.CrossCursor)
        self.load(QImage(),[])

    def load(self,image,boxes):
        self.image,self.boxes = image,boxes
        self.start = None
        self.history = []
        self.update()

    def bounds(self):
        s = min(self.width()/self.image.width(), self.height()/self.image.height())
        w,h = self.image.width()*s,self.image.height()*s
        return QRectF((self.width()-w)/2,(self.height()-h)/2,w,h)

    def point(self,e):
        r = self.bounds()
        return tuple(max(0.,min(1.,z)) for z in (
            (e.position().x()-r.x())/r.width(),(e.position().y()-r.y())/r.height()))

    def mousePressEvent(self,e):
        if self.image.isNull() or not self.bounds().contains(e.position()):
            return
        a,b = self.point(e)
        if e.button()==Qt.RightButton:
            for i in reversed(range(len(self.boxes))):
                _,x,y,w,h = self.boxes[i]
                if x<=a<=x+w and y<=b<=y+h:
                    self.history.append(self.boxes.copy())
                    self.boxes.pop(i)
                    self.changed.emit()
                    self.update()
                    return
        elif e.button()==Qt.LeftButton:
            self.start = self.end = (a,b)

    def mouseMoveEvent(self,e):
        if self.start is not None:
            self.end = self.point(e)
            self.update()

    def box(self):
        a,b = self.start
        x,y = self.end
        return [self.uid,min(a,x),min(b,y),abs(x-a),abs(y-b)]

    def mouseReleaseEvent(self,e):
        if self.start is None or e.button()!=Qt.LeftButton:
            return
        self.end = self.point(e)
        box = self.box()
        self.start = None
        if box[3]*self.image.width()>=4 and box[4]*self.image.height()>=4:
            self.history.append(self.boxes.copy())
            self.boxes.append(box)
            self.changed.emit()
        self.update()

    def undo(self):
        if self.history:
            self.boxes[:] = self.history.pop()
            self.changed.emit()
            self.update()

    def paintEvent(self,e):
        p = QPainter(self)
        p.fillRect(self.rect(),QColor("#090b13"))
        p.setPen(QColor("#b4b6d5"))
        if self.image.isNull():
            p.drawText(self.rect(),Qt.AlignCenter,"Paste a gameplay screenshot with Ctrl+V\nor choose Add screenshots")
        else:
            r = self.bounds()
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(r,self.image)
            for uid,x,y,w,h in self.boxes+([self.box()] if self.start is not None else []):
                b = QRectF(r.x()+r.width()*x,r.y()+r.height()*y,r.width()*w,r.height()*h)
                color = QColor(self.colors.get(uid,"#ff6262"))
                p.setPen(QPen(color,2))
                p.drawRect(b)
                text = self.names.get(uid,"Removed category")
                width = p.fontMetrics().horizontalAdvance(text)+10
                tag = QRectF(min(b.x(),self.width()-width),max(0,b.y()-20),width,20)
                p.fillRect(tag,color)
                p.setPen(QColor("#0c1018"))
                p.drawText(tag,Qt.AlignCenter,text)
        p.end()


class Studio(QDialog):
    def __init__(self,parent,palette):
        super().__init__(parent)
        self.world = parent.library["active"]
        for g in parent.groups:
            g.setdefault("training_id",uuid4().hex)
        parent.save()
        self.names = {g["training_id"]:g["name"] for g in parent.groups}
        colors = {k:palette[i%len(palette)] for i,k in enumerate(self.names)}
        self.root = folder(self.world)
        (self.root/"images").mkdir(parents=True,exist_ok=True)
        self.index = self.root/"annotations.json"
        self.records = json.loads(self.index.read_text(encoding="utf8")) if self.index.exists() else {}
        aliases = {uid:g["training_id"] for g in parent.groups for uid in g.get("aliases",[])}
        retired = {g["training_id"] for g in parent.data.get("archived",[]) if "training_id" in g}
        changed = False
        for record in self.records.values():
            boxes = []
            for uid,*coords in record["boxes"]:
                if uid not in retired:
                    boxes.append([aliases.get(uid,uid),*coords])
            if boxes != record["boxes"]:
                record["boxes"] = boxes
                changed = True
        if changed:
            backup = self.root/"annotations-before-category-merge.json"
            if not backup.exists():
                shutil.copyfile(self.index,backup)
            write_json(self.index,self.records)
        self.key = None
        self.process = None
        self.setWindowTitle("Training Studio   /   "+self.world)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint,True)
        self.resize(1190,770)
        root = QVBoxLayout(self)
        root.setContentsMargins(18,16,18,16)
        root.setSpacing(11)
        title = QLabel("Training Studio   /   "+self.world)
        title.setObjectName("heading")
        self.stats = QLabel()
        self.stats.setObjectName("pill")
        self.line(root,title,None,self.stats)
        self.editor = QWidget()
        area = QVBoxLayout(self.editor)
        area.setContentsMargins(0,0,0,0)
        root.addWidget(self.editor,1)
        self.canvas = Canvas(self.names,colors)
        self.canvas.changed.connect(self.change)
        self.line(area,self.btn("+ Add screenshots",self.import_files),self.btn("Paste   Ctrl+V",self.paste),
                  self.btn("Undo",self.canvas.undo),self.btn("Remove scene",self.remove),
                  None,self.btn("Export YOLO",self.export),self.btn("Open folder",lambda:os.startfile(str(self.root))))
        panes = QSplitter(Qt.Horizontal)
        area.addWidget(panes,1)
        self.scenes = QListWidget()
        self.scenes.setIconSize(QSize(86,54))
        self.scenes.setMinimumWidth(150)
        self.scenes.currentRowChanged.connect(self.choose)
        panes.addWidget(self.scenes)
        panes.addWidget(self.canvas)
        self.classes = QListWidget()
        self.classes.setMinimumWidth(150)
        self.classes.currentRowChanged.connect(self.select_class)
        for uid in self.names:
            item = QListWidgetItem(self.names[uid])
            item.setForeground(QColor(colors[uid]))
            self.classes.addItem(item)
        self.classes.setCurrentRow(max(0,parent.list.currentRow()))
        panes.addWidget(self.classes)
        panes.setSizes([190,735,215])
        self.negative = QCheckBox("Background only")
        self.negative.toggled.connect(self.mark_negative)
        self.line(area,QLabel("Select a class on the right. Drag to label each object. Right-click a box to remove it."),
                  None,self.negative)
        self.shortcuts = []
        for key,slot in [("Ctrl+V", self.paste),("Ctrl+Z",self.canvas.undo)]:
            shortcut = QShortcut(QKeySequence(key),self.editor)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(slot)
            self.shortcuts.append(shortcut)
        # Dialog-scoped keys also work when the bottom toolbar has focus.
        for shortcut in self.shortcuts:
            shortcut.setContext(Qt.WindowShortcut)
        self.epochs = QSpinBox()
        self.epochs.setRange(1,300)
        self.epochs.setValue(30)
        self.progress = QProgressBar()
        self.progress.setRange(0,100)
        self.progress.setValue(0)
        self.state = QLabel("Model available" if active_job(self.world) else "No trained model")
        self.train = self.btn("Train model",self.launch)
        self.train.setObjectName("accent")
        self.line(root,self.state,None,QLabel("Epochs"),self.epochs,self.progress,self.train,self.btn("Done",self.accept))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(88)
        self.log.setMaximumBlockCount(250)
        self.log.setPlaceholderText("CPU training • The first run downloads YOLOv8n weights. Your screenshots stay local.")
        root.addWidget(self.log)
        self.rebuild(0)

    def btn(self,text,slot):
        b = QPushButton(text)
        b.setAutoDefault(False)
        b.clicked.connect(slot)
        return b

    def line(self,parent,*items):
        line = QHBoxLayout()
        parent.addLayout(line)
        for widget in items:
            if widget is None:
                line.addStretch()
            else:
                line.addWidget(widget)

    def select_class(self,index):
        if index >= 0:
            self.canvas.uid = list(self.names)[index]

    def rebuild(self,target):
        self.scenes.blockSignals(True)
        self.scenes.clear()
        for k in self.records:
            pix = QPixmap(str(self.root/"images"/(k+".png")))
            self.scenes.addItem(QListWidgetItem(QIcon(pix.scaled(86,54,Qt.KeepAspectRatio)), ""))
        self.scenes.setCurrentRow(min(target,len(self.records)-1))
        self.scenes.blockSignals(False)
        self.choose(self.scenes.currentRow())
        self.counts()

    def choose(self,index):
        self.key = list(self.records)[index] if index>=0 else None
        if self.key:
            self.canvas.load(QImage(str(self.root/"images"/(self.key+".png"))),self.records[self.key]["boxes"])
        else:
            self.canvas.load(QImage(),[])
        self.sync_negative()

    def sync_negative(self):
        self.negative.blockSignals(True)
        self.negative.setChecked(self.records.get(self.key,{}).get("negative",False))
        self.negative.setEnabled(bool(self.key) and not self.canvas.boxes)
        self.negative.blockSignals(False)

    def mark_negative(self,value):
        if self.key:
            self.records[self.key]["negative"] = value
            self.change()

    def counts(self):
        counts = Counter()
        for i,rec in enumerate(self.records.values()):
            counts.update(box[0] for box in rec["boxes"])
            info = "BG" if rec.get("negative") else str(len(rec["boxes"]))+" boxes"
            self.scenes.item(i).setText(f"{i+1:02}\n{info}")
        for i,(uid,name) in enumerate(self.names.items()):
            self.classes.item(i).setText(f"{name}   {counts[uid]}")
        self.stats.setText(f"{len(self.records)} scenes   •   {sum(counts.values())} boxes")

    def change(self):
        if self.key and self.canvas.boxes:
            self.records[self.key]["negative"] = False
        self.sync_negative()
        self.counts()
        self.save()

    def save(self):
        try:
            write_json(self.index,self.records)
        except OSError as exc:
            QMessageBox.warning(self,"Could not save annotations",str(exc))

    def add(self,image):
        if image.isNull():
            raise ValueError("Choose or copy an image first.")
        image = image.convertToFormat(QImage.Format_RGB32)
        key = hashlib.sha256(image.constBits()).hexdigest()
        target = self.root/"images"/(key+".png")
        if not target.exists() and not image.save(str(target),"PNG"):
            raise OSError("Could not save the screenshot.")
        self.records.setdefault(key,dict(boxes=[]))
        return list(self.records).index(key)

    def paste(self):
        if self.process:
            return
        try:
            index = self.add(QApplication.clipboard().image())
            self.save()
            self.rebuild(index)
        except Exception as exc:
            QMessageBox.warning(self,"Paste",str(exc))

    def import_files(self):
        paths,_ = QFileDialog.getOpenFileNames(self,"Choose gameplay scenes","","Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not paths:
            return
        index = 0
        for path in paths:
            try:
                index = self.add(QImage(path))
            except Exception as exc:
                QMessageBox.warning(self,"Skipped "+Path(path).name,str(exc))
        self.save()
        self.rebuild(index)

    def remove(self):
        if self.key and QMessageBox.question(self,"Remove scene","Remove this scene and its labels from the dataset? Saved PNGs and previous runs stay on disk.")==QMessageBox.Yes:
            row = self.scenes.currentRow()
            self.records.pop(self.key)
            self.save()
            self.rebuild(row)

    def export(self):
        try:
            job = dataset(self.root,self.records,self.names,self.epochs.value())
            self.log.setPlainText(f"Exported dataset to {job}")
            return job
        except Exception as exc:
            QMessageBox.warning(self,"Dataset",str(exc))
            return None


    def launch(self):
        if self.process:
            self.cancelled = True
            self.train.setEnabled(False)
            self.process.kill()
            return
        if not TRAINER.is_file():
            QMessageBox.warning(self,"Trainer missing","Run setup-trainer.ps1 from the BreakableLens source folder first.")
            return
        job = self.export()
        if job is None:
            return
        self.job = job
        self.editor.setEnabled(False)
        self.epochs.setEnabled(False)
        self.train.setText("Cancel training")
        self.state.setText("Preparing CPU trainer")
        self.progress.setValue(0)
        self.cancelled = False
        self.pending = ""
        p = self.process = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUTF8","1")
        env.insert("PYTHONIOENCODING","utf-8")
        env.remove("PYTHONHOME")
        env.remove("PYTHONPATH")
        p.setProcessEnvironment(env)
        p.setProcessChannelMode(QProcess.MergedChannels)
        p.setWorkingDirectory(str(ROOT/"Trainer-v1"))
        p.readyReadStandardOutput.connect(self.output)
        p.finished.connect(self.complete)
        p.errorOccurred.connect(self.failed)
        import ctypes
        import sys
        frozen = getattr(sys,"frozen",False)
        # Keep the bundled OpenCV/Qt DLL directory out of the separate Python runtime.
        if frozen:
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        try:
            p.start(str(TRAINER),["-u",str(Path(__file__).with_name("trainer.py")),str(job)])
        finally:
            if frozen:
                ctypes.windll.kernel32.SetDllDirectoryW(ctypes.c_wchar_p(sys._MEIPASS))

    def output(self):
        if self.process is None:
            return
        text = bytes(self.process.readAllStandardOutput()).decode("utf8","replace")
        lines = (self.pending+text.replace("\r","\n")).split("\n")
        self.pending = lines.pop()
        for line in lines:
            if not line.strip():
                continue
            self.log.appendPlainText(line[-350:])
            progress = re.search(r"LENS_EPOCH (\d+) (\d+)",line)
            if progress:
                epoch,total = map(int,progress.groups())
                self.progress.setValue(round(95*epoch/total))
                self.state.setText(f"Epoch {epoch} / {total}")
            elif "Exporting best model" in line:
                self.state.setText("Exporting ONNX")

    def failed(self,code):
        if self.process and code == QProcess.FailedToStart:
            self.log.appendPlainText(self.process.errorString())
            self.complete(-1)

    def complete(self,code,*args):
        if self.process is None:
            return
        self.output()
        if self.pending:
            self.log.appendPlainText(self.pending)
        self.process.deleteLater()
        self.process = None
        self.editor.setEnabled(True)
        self.epochs.setEnabled(True)
        self.train.setEnabled(True)
        self.train.setText("Train model")
        if active_job(self.world)==self.job:
            self.progress.setValue(100)
            self.state.setText("Model ready • AI selected on exit")
        else:
            self.state.setText("Cancelled" if self.cancelled else "Training failed • See log")

    def done(self,code):
        if self.process:
            self.log.appendPlainText("Cancel training before leaving Studio.")
            return
        super().done(code)
