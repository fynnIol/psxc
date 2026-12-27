import ctypes
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QTimer, QRect, QLockFile
from PySide6.QtGui import QRegion, QColor, QPainter, QPen, QIcon, QPixmap, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QListView, QHBoxLayout, QVBoxLayout, QMessageBox, QInputDialog,
    QFileDialog, QSlider, QCheckBox, QFrame, QButtonGroup, QDialog, QSpinBox)
from vision import Detector, read_image, cv
from studio import Studio, active_job, studio_boxes, scan_boxes

HOME = Path(os.environ["LOCALAPPDATA"]) / "BreakableLens"
DB = HOME / "library.json"
SNIPS = HOME / "Snips"
COLORS = ["#ffd773", "#ffaf68", "#60e5ff", "#ff97db", "#9aaeff", "#7cf3bc", "#c3a0ff", "#fb928f"]
NAMES = ["Coins", "Presents", "Cubes", "Vaults", "Diamonds", "Crates"]
WORLDS = ("General", "Tech World", "Fantasy World")
DEFAULT_OPTIONS = dict(fast=True, tensorrt=True, studio=True, mask=True, color=True, tracking=True, gpu=True, margins=(0,0,0,0))


def new_world(world):
    names = [n for n in NAMES if n != "Cubes" or world == "Tech World"]
    return {"groups": [{"name": name, "enabled": True, "images": []} for name in names],
            "threshold": 82, "scales": True}


def category_key(name):
    key = re.sub(r"[^a-z]", "", name.casefold())
    key = re.sub(r"^(tech|fantasy|general)(world)?", "", key)
    return re.sub(r"^coins?stacks?$","coin",key.rstrip("s"))


def migrate_categories(saved):
    if saved.get("categories_v2"):
        return
    for world,data in saved["worlds"].items():
        if world not in WORLDS:
            continue
        old = list(data["groups"])
        groups = new_world(world)["groups"]
        for g in groups:
            matches = [v for v in old if category_key(v["name"]) == category_key(g["name"])]
            if not matches:
                continue
            old = [v for v in old if v not in matches]
            matches.sort(key=lambda v: "stack" in v["name"].casefold())
            g["images"] = list(dict.fromkeys(path for v in matches for path in v["images"]))
            g["enabled"] = any(v["enabled"] for v in matches)
            limits = [v["minimum"] for v in matches if "minimum" in v]
            if limits:
                g["minimum"] = limits[0]
            ids = [v["training_id"] for v in matches if "training_id" in v]
            if ids:
                g["training_id"] = ids[0]
                g["aliases"] = ids[1:]
        data.setdefault("archived",[]).extend(old)
        data["groups"] = groups
    saved["categories_v2"] = True


def load_library():
    saved = json.loads(DB.read_text(encoding="utf8")) if DB.exists() else {}
    backup = HOME / "library-before-detection-settings.json"
    if saved and not backup.exists():
        backup.write_bytes(DB.read_bytes())
    if "worlds" not in saved:
        worlds = {name: new_world(name) for name in WORLDS}
        if "groups" in saved:
            backup = HOME / "library-before-worlds.json"
            if not backup.exists():
                backup.write_bytes(DB.read_bytes())
            worlds["General"] = saved
        saved = {"active": "General", "worlds": worlds}
    if not saved.get("categories_v2") and DB.exists():
        before = HOME / "library-before-category-merge.json"
        if not before.exists():
            before.write_bytes(DB.read_bytes())
    migrate_categories(saved)
    return saved
USER = ctypes.WinDLL("user32", use_last_error=True)
USER.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint]
USER.GetAsyncKeyState.restype = ctypes.c_short
Flag = Qt.WindowType


class Overlay(QWidget):
    def __init__(self, world):
        super().__init__(None, Flag.FramelessWindowHint | Flag.Tool | Flag.WindowStaysOnTopHint |
                        Flag.WindowTransparentForInput | Flag.WindowDoesNotAcceptFocus)
        self.world = world
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setGeometry(QApplication.primaryScreen().geometry())
        self.frame = None
        self.pending = None
        self.dirty = QRegion(self.rect())
        self.render_timer = QTimer(self)
        self.render_timer.setTimerType(Qt.PreciseTimer)
        self.render_timer.timeout.connect(self.present)
        self.render_timer.start(8)

    def present(self):
        if self.pending is not None:
            self.frame,self.pending = self.pending,None
            # Invalidate both generations so disappearing labels are cleared.
            dirty = QRegion(0,0,self.width(),52)
            (w,h), boxes = self.frame[:2]
            sx,sy = self.width()/w,self.height()/h
            for x,y,a,b,*_ in boxes:
                dirty = dirty.united(QRegion(round(x*sx)-4,round(y*sy)-4,
                                             round(a*sx)+9,round(b*sy)+9))
                dirty = dirty.united(QRegion(max(0,min(round(x*sx),self.width()-240))-3,
                                             max(0,round(y*sy)-27),246,55))
            self.update(self.dirty.united(dirty))
            self.dirty = dirty

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(QFont("Segoe UI", 10, QFont.DemiBold))
        fm = p.fontMetrics()
        count = len(self.frame[1]) if self.frame else 0
        info = (f"{count} matches   /   {self.frame[2]}   /   {self.frame[3]:.1f} FPS"
                if self.frame else "Scanning")
        status = f"  LENS   •   {self.world}   /   {info}   /   F8  Stop  "
        rect = QRect(15, 14, fm.horizontalAdvance(status)+12, 30)
        p.fillRect(rect, QColor("#171529"))
        p.setPen(QColor("#d6caff"))
        p.drawText(rect, Qt.AlignCenter, status)
        if self.frame:
            (w,h), boxes = self.frame[:2]
            for x,y,a,b,score,name,tint in reversed(boxes):
                bounds = QRect(round(x*self.width()/w),round(y*self.height()/h),
                               round(a*self.width()/w),round(b*self.height()/h))
                p.setPen(QPen(QColor(tint),2))
                p.drawRoundedRect(bounds,5,5)
                text = f"{name}   {score:.0%}"
                width = fm.horizontalAdvance(text)+16
                label = QRect(max(0,min(bounds.left(),self.width()-width)),
                              max(0,bounds.top()-24),width,24)
                p.fillRect(label,QColor(tint))
                p.setPen(QColor("#10111b"))
                p.drawText(label, Qt.AlignCenter, text)
        p.end()


def button(title, action, style=""):
    b = QPushButton(title)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(action)
    return b


def label(text, style=""):
    l = QLabel(text)
    l.setTextFormat(Qt.PlainText)
    l.setObjectName(style)
    return l


def row(parent, *widgets):
    line = QHBoxLayout()
    parent.addLayout(line)
    for w in widgets:
        if w is None:
            line.addStretch()
        else:
            line.addWidget(w)


class AreaPreview(QWidget):
    """Diagram only. No display capture while editing options."""
    def __init__(self, margins):
        super().__init__()
        self.margins = margins
        self.setFixedSize(320,150)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#292b40"))
        l,t,r,b = self.margins
        box = QRect(round(l*3.2),round(t*1.5),round((100-l-r)*3.2),round((100-t-b)*1.5))
        p.fillRect(box,QColor("#493575"))
        p.setPen(QPen(QColor("#b5a1ff"),2))
        p.drawRect(box.adjusted(1,1,-1,-1))
        if box.width() > 90 and box.height() > 24:
            p.drawText(box,Qt.AlignCenter,"Scan area")
        p.end()


class ScanSettings(QDialog):
    def __init__(self, parent, options):
        super().__init__(parent)
        self.setWindowTitle("Detection settings")
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22,18,22,18)
        layout.setSpacing(12)
        layout.addWidget(label(parent.library["active"]+" detection","heading"))
        self.checks = {}
        for key, title in (
            ("fast","Fast scan  •  adaptive search and uncapped detection"),
            ("studio","Include Training Studio boxes in Classic scans"),
            ("mask","Mask likely background pixels"),
            ("color","Check foreground colors"),
            ("tracking","Smooth boxes and bridge short gaps"),
            ("gpu","GPU acceleration  •  Direct3D / DirectML / OpenCL"),
            ("tensorrt","Prefer TensorRT FP16  •  NVIDIA GPU + Fast scan + AI"),
        ):
            field = QCheckBox(title)
            field.setChecked(options[key])
            layout.addWidget(field)
            self.checks[key] = field
        layout.addWidget(label("Exclude from each edge of the primary display","muted"))
        self.preview = AreaPreview(options["margins"])
        row(layout,None,self.preview,None)
        self.edges = []
        for value in options["margins"]:
            spin = QSpinBox()
            spin.setRange(0,45)
            spin.setSuffix("%")
            spin.setValue(value)
            self.edges.append(spin)
            spin.valueChanged.connect(self.redraw)
        left,top,right,bottom = self.edges
        row(layout,label("Left"),left,None,label("Top"),top,None,
            label("Right"),right,None,label("Bottom"),bottom)
        row(layout,button("Full display",lambda:self.set_edges((0,0,0,0))),
            button("Center",lambda:self.set_edges((15,10,15,15))),None,
            button("Cancel",self.reject),button("Save",self.accept,"accent"))

    def set_edges(self, values):
        for spin, value in zip(self.edges,values):
            spin.setValue(value)

    def redraw(self):
        self.preview.margins = [s.value() for s in self.edges]
        self.preview.update()

    def options(self):
        return dict(margins=[s.value() for s in self.edges],
                    **{k:v.isChecked() for k,v in self.checks.items()})


class Library(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Breakable Lens   /   Nexus")
        self.resize(1020,690)
        self.setMinimumSize(880,615)
        self.worker = None
        self.overlay = None
        self.library = load_library()
        self.data = self.library["worlds"][self.library["active"]]
        self.groups = self.data["groups"]
        self.box_index = {}
        self.box_error = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(26,22,26,22)
        root.setSpacing(16)
        self.status = label("●   IDLE", "pill")
        self.studio = button("Training Studio", self.open_studio, "accent")
        self.ai = QCheckBox("AI mode")
        self.ai.setToolTip("On: trained YOLO model. Off: reference images and saved Studio boxes.")
        self.conf = QSpinBox()
        self.conf.setRange(1,99)
        self.conf.setSuffix("%")
        self.conf.setToolTip("Minimum AI confidence for the current world")
        self.ai.toggled.connect(self.mode_changed)
        row(root,label("Breakable Lens","brand"),None,self.studio,self.ai,self.conf,self.status)
        self.world_bar = QWidget()
        tabs = QHBoxLayout(self.world_bar)
        tabs.setContentsMargins(0,0,0,0)
        tabs.addWidget(label("WORLD   ","muted"))
        self.world_buttons = QButtonGroup(self)
        for name in WORLDS:
            tab = QPushButton(name)
            tab.setCheckable(True)
            tab.setCursor(Qt.PointingHandCursor)
            self.world_buttons.addButton(tab)
            tab.setChecked(name == self.library["active"])
            tabs.addWidget(tab)
        self.world_buttons.buttonClicked.connect(self.change_world)
        tabs.addStretch()
        self.copy_button = button("Copy references to…",self.copy_refs)
        tabs.addWidget(self.copy_button)
        root.addWidget(self.world_bar)
        self.body = QWidget()
        root.addWidget(self.body,1)
        body = QHBoxLayout(self.body)
        body.setContentsMargins(0,0,0,0)
        body.setSpacing(16)
        left,right = QFrame(),QFrame()
        left.setObjectName("panel")
        right.setObjectName("panel")
        left.setFixedWidth(253)
        body.addWidget(left)
        body.addWidget(right,1)
        sidebar,content = QVBoxLayout(left),QVBoxLayout(right)
        for layout in (sidebar,content):
            layout.setContentsMargins(16,16,16,16)
            layout.setSpacing(12)
        sidebar.addWidget(label("BREAKABLES","muted"))
        self.list = QListWidget()
        sidebar.addWidget(self.list)
        sidebar.addWidget(button("+   New breakable",self.add_group))
        self.title = label("","heading")
        row(content,self.title,None,button("Rename",self.rename),button("Delete",self.delete_group))
        self.enabled = QCheckBox("Include in scan")
        self.enabled.toggled.connect(self.set_enabled)
        self.total = label("","muted")
        self.minimum = QSpinBox()
        self.minimum.setRange(49,99)
        self.minimum.setSpecialValueText("World")
        self.minimum.setSuffix("%")
        self.minimum.setToolTip("Set a category minimum or choose World to use the slider below.")
        self.minimum.setKeyboardTracking(False)
        self.minimum.valueChanged.connect(self.set_minimum)
        row(content,self.enabled,None,label("Category minimum","muted"),self.minimum,
            button("Use world",lambda:self.minimum.setValue(49)))
        self.gallery = QListWidget()
        self.gallery.setViewMode(QListView.IconMode)
        self.gallery.setResizeMode(QListView.Adjust)
        self.gallery.setMovement(QListView.Static)
        self.gallery.setIconSize(QSize(116,94))
        self.gallery.setGridSize(QSize(146,142))
        self.gallery.setSelectionMode(QListWidget.ExtendedSelection)
        self.empty = label("Add your first reference\n\nUse a tight PNG or JPG crop of one breakable.\nAdd different angles and distances for better coverage.","empty")
        self.empty.setAlignment(Qt.AlignCenter)
        content.addWidget(self.gallery,1)
        content.addWidget(self.empty,1)
        self.remove = button("Remove selected",self.remove_images)
        self.gallery.itemSelectionChanged.connect(lambda: self.remove.setEnabled(bool(self.gallery.selectedItems())))
        self.paste_key = QShortcut(QKeySequence("Ctrl+V"), self)
        self.paste_key.activated.connect(self.paste_snip)
        row(content,button("+ Add images",self.import_images),
            button("Paste  Ctrl+V",self.paste_snip,"accent"),
            button("Open folder",self.open_snips),None,self.remove)
        self.snip_note = label("", "muted")
        content.addWidget(self.snip_note)
        self.options = QWidget()
        controls = QVBoxLayout(self.options)
        controls.setContentsMargins(0,0,0,0)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(50,99)
        self.slider.setValue(self.data["threshold"])
        self.slider.setFixedWidth(165)
        self.percent = label(str(self.slider.value())+"%","score")
        self.slider.valueChanged.connect(lambda v:self.percent.setText(f"{v}%"))
        self.slider.sliderReleased.connect(self.save)
        self.multi = QCheckBox("Multiple sizes")
        self.multi.setChecked(self.data["scales"])
        self.multi.toggled.connect(self.save)
        self.multi.setToolTip("Compare 65%, 80%, 90%, 100%, 110%, 125% and 150% of each reference.")
        row(controls,label("Classic minimum"),self.slider,self.percent,None,self.multi,
            button("Detection settings",self.edit_detection))
        controls.addWidget(self.total)
        self.action = button("START",self.toggle,"start")
        self.action.setFixedSize(152,50)
        row(root,self.options,None,self.action)
        root.addWidget(label("Primary display only    •    F8 stops scanning    •    Classic similarity or AI confidence    •    Local processing","muted"))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_stop)
        self.list.currentRowChanged.connect(self.refresh)
        self.restore_mode()
        self.rebuild(0)

    def open_studio(self):
        if self.worker:
            return
        self.paste_key.setEnabled(False)
        try:
            studio = Studio(self,COLORS)
            studio.exec()
            studio.deleteLater()
        except Exception as exc:
            QMessageBox.warning(self,"Training Studio",str(exc))
        finally:
            self.paste_key.setEnabled(True)
            self.save()
            self.restore_mode()
            self.refresh()

    def restore_mode(self):
        world = self.library["active"]
        self.box_error = ""
        try:
            self.box_index = studio_boxes(world,self.groups)
        except (OSError,ValueError,TypeError,AttributeError) as exc:
            self.box_index = {}
            self.box_error = str(exc)
        # Select each successful export once. Preserve a later manual switch
        # back to Classic across launches and world changes.
        job = active_job(world)
        if job and self.data.get("selected_export") != job.name:
            self.data.update(selected_export=job.name,ai_mode=True)
        elif not job:
            self.data["ai_mode"] = False
        self.conf.setValue(self.data.get("ai_threshold",35))
        self.ai.setChecked(bool(self.data.get("ai_mode",False)))
        self.mode_changed()

    def mode_changed(self):
        use_ai = self.ai.isChecked()
        self.conf.setEnabled(use_ai and self.worker is None)
        for control in (self.slider,self.multi,self.minimum):
            control.setEnabled(not use_ai)
        self.summary()

    def linked_boxes(self,g):
        prefs = self.data.get("detection",{})
        if not prefs.get("studio",True):
            return []
        return scan_boxes(self.box_index.get(g.get("training_id"),[]),prefs.get("fast",True))

    def edit_detection(self):
        dialog = ScanSettings(self,{**DEFAULT_OPTIONS, **self.data.get("detection",{})})
        if dialog.exec() == QDialog.Accepted:
            self.data["detection"] = dialog.options()
            self.save()
            self.refresh()

    def set_minimum(self,value):
        if value == 49:
            self.group.pop("minimum",None)
        else:
            self.group["minimum"] = value
        self.save()

    def summary(self):
        n = sum(len(v["images"]) for v in self.groups if v["enabled"])
        l,t,r,b = self.data.get("detection",{}).get("margins",(0,0,0,0))
        area = f"{100-l-r}% wide × {100-t-b}% high" if l+t+r+b else "Full display"
        linked = sum(len(self.linked_boxes(g)) for g in self.groups if g["enabled"])
        info = f"{n} images + {linked} Studio crops"
        if self.box_error:
            info = f"{n} images • Studio index unavailable"
        self.total.setToolTip(self.box_error or "Fast mode selects up to 12 Studio boxes per category. Full mode uses all.")
        if self.ai.isChecked():
            info = "YOLO • ready" if active_job(self.library["active"]) else "Train a model in Training Studio"
        mode = "Fast" if self.data.get("detection",{}).get("fast",True) else "Full"
        self.total.setText(f"{info}    •    {area}    •    {mode}")

    def change_world(self, tab):
        name = tab.text()
        if self.worker or name == self.library["active"]:
            return
        self.save()
        self.library["active"] = name
        self.data = self.library["worlds"][name]
        self.groups = self.data["groups"]
        self.slider.setValue(self.data["threshold"])
        self.multi.blockSignals(True)
        self.multi.setChecked(self.data["scales"])
        self.multi.blockSignals(False)
        self.restore_mode()
        self.rebuild(0)
        self.save()

    def copy_refs(self):
        selected = self.gallery.selectedItems()
        images = [self.group["images"][self.gallery.row(it)] for it in selected] if selected else self.group["images"]
        options = [w for w in WORLDS if w != self.library["active"]]
        world, ok = QInputDialog.getItem(self, "Copy references", f"Copy {len(images)} images to which world?", options, 0, False)
        if not ok:
            return
        targets = self.library["worlds"][world]["groups"]
        names = [g["name"] for g in targets]
        index = min(self.list.currentRow(), len(names)-1)
        category, ok = QInputDialog.getItem(self, world, "Destination category", names, index, False)
        if ok:
            dest = targets[names.index(category)]["images"]
            before = len(dest)
            dest.extend(path for path in images if path not in dest)
            self.save()
            QMessageBox.information(self, "References", f"Added {len(dest)-before} images to {world} / {category}. Duplicates skipped.")

    @property
    def group(self):
        return self.groups[self.list.currentRow()]

    def rebuild(self,index):
        self.list.blockSignals(True)
        self.list.clear()
        for i,g in enumerate(self.groups):
            item = QListWidgetItem(("●   " if g["enabled"] else "○   ")+g["name"]+"   "+str(len(g["images"])))
            item.setForeground(QColor(COLORS[i%len(COLORS)] if g["enabled"] else "#83859b"))
            self.list.addItem(item)
        self.list.setCurrentRow(index)
        self.list.blockSignals(False)
        self.refresh()

    def refresh(self):
        g = self.group
        count = len(self.box_index.get(g.get("training_id"),[]))
        self.snip_note.setText(f"{count} saved Studio boxes  •  Ctrl+V adds a separate reference.")
        self.empty.setText("Studio boxes linked\n\nManage boxes in Training Studio or paste extra crops here."
                           if self.linked_boxes(g) else
                           "Add your first reference\n\nPaste a crop here or draw boxes in Training Studio.")
        self.title.setText(g["name"])
        self.enabled.blockSignals(True)
        self.enabled.setChecked(g["enabled"])
        self.enabled.blockSignals(False)
        self.gallery.clear()
        for i,path in enumerate(g["images"]):
            pix = QPixmap(str(HOME/path))
            self.gallery.addItem(QListWidgetItem(QIcon(pix), f"Reference {i+1:02}" if not pix.isNull() else "Missing image"))
        self.empty.setVisible(not g["images"])
        self.gallery.setVisible(bool(g["images"]))
        self.remove.setEnabled(False)
        self.minimum.blockSignals(True)
        self.minimum.setValue(g.get("minimum",49))
        self.minimum.blockSignals(False)
        self.summary()
        self.copy_button.setEnabled(bool(g["images"]))
        self.copy_button.setToolTip("Copy selected images, or all images in this category if none are selected.")

    def save(self):
        self.data.update(threshold=self.slider.value(),scales=self.multi.isChecked(),
                         ai_threshold=self.conf.value(),ai_mode=self.ai.isChecked())
        temp = DB.with_suffix(".tmp")
        temp.write_text(json.dumps(self.library, indent=2),encoding="utf8")
        temp.replace(DB)

    def update_list(self):
        self.save()
        self.rebuild(self.list.currentRow())

    def set_enabled(self,value):
        self.group["enabled"] = value
        self.update_list()

    def ask_name(self,initial=""):
        text,ok = QInputDialog.getText(self,"Breakable","Name (up to 24 characters)",text=initial)
        text = text.strip()
        if not ok:
            return
        if not 1 <= len(text) <= 24 or any(g["name"].casefold()==text.casefold() and g["name"]!=initial for g in self.groups):
            QMessageBox.warning(self,"Name","Use a unique name of 1 to 24 characters.")
            return
        return text

    def add_group(self):
        name = self.ask_name()
        if name:
            self.groups.append(dict(name=name,enabled=True,images=[]))
            self.save()
            self.rebuild(len(self.groups)-1)

    def rename(self):
        name = self.ask_name(self.group["name"])
        if name:
            self.group["name"] = name
            self.update_list()

    def delete_group(self):
        if len(self.groups)==1:
            QMessageBox.information(self,"Library","Keep at least one category.")
            return
        if QMessageBox.question(self,"Remove category","Remove this category and its references from Lens? Original images are kept.") == QMessageBox.Yes:
            self.groups.pop(self.list.currentRow())
            self.save()
            self.rebuild(0)
            self.cleanup()

    def cleanup(self):
        used = {path for world in self.library["worlds"].values()
                for g in world["groups"] + world.get("archived",[]) for path in g["images"]}
        for path in HOME.glob("ref-*.png"):
            if len(path.stem)==68 and path.name not in used:
                try:
                    path.unlink()
                except OSError:
                    pass

    def remove_images(self):
        indexes = [self.gallery.row(it) for it in self.gallery.selectedItems()]
        if indexes and QMessageBox.question(self,"References",f"Remove {len(indexes)} references from Lens? Original images are kept.")==QMessageBox.Yes:
            for i in sorted(indexes,reverse=True):
                self.group["images"].pop(i)
            self.update_list()
            self.cleanup()

    def open_snips(self):
        try:
            SNIPS.mkdir(parents=True, exist_ok=True)
            os.startfile(str(SNIPS))
        except OSError as exc:
            QMessageBox.warning(self, "Cannot open folder", str(exc))

    def paste_snip(self):
        if self.worker or QApplication.activeWindow() != self:
            return
        image = QApplication.clipboard().image()
        if image.isNull():
            self.snip_note.setText("No image on the clipboard. Use Win+Shift+S, then paste here.")
            return
        world = self.library["active"]
        category = re.sub(r"[^\w .-]", "_", self.group["name"]).strip(" .") or "Reference"
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S-%f")
        path = SNIPS / world / f"{category} - {stamp}.png"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not image.save(str(path), "PNG"):
                raise OSError(f"Could not write {path}")
        except OSError as exc:
            QMessageBox.warning(self, "Cannot save snip", str(exc))
            return
        try:
            name = self.store_reference(path)
            added = name not in self.group["images"]
            if added:
                self.group["images"].append(name)
                try:
                    self.update_list()
                except OSError:
                    self.group["images"].remove(name)
                    raise
            self.gallery.setCurrentRow(self.group["images"].index(name))
            self.gallery.scrollToItem(self.gallery.currentItem())
            result = "Reference added" if added else "Already in this category"
            self.snip_note.setText(f"{result}  •  PNG saved in Snips / {world}")
        except Exception as exc:
            QMessageBox.warning(self, "Snip saved, reference skipped",
                                f"Saved the original to {path}\n\n{exc}")

    @staticmethod
    def store_reference(path):
        image = read_image(path)
        if max(image.shape[:2]) > 1200:
            raise ValueError("Crop to one object, up to 1200 px per side.")
        data = cv.imencode(".png",image)[1].tobytes()
        name = "ref-"+hashlib.sha256(data).hexdigest()+".png"
        (HOME/name).write_bytes(data)
        return name

    def import_images(self):
        paths,_ = QFileDialog.getOpenFileNames(self,"Choose cropped references","","Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        errors = []
        for path in paths:
            try:
                name = self.store_reference(path)
                if name not in self.group["images"]:
                    self.group["images"].append(name)
            except Exception as exc:
                errors.append(Path(path).name+" — "+str(exc))
        self.update_list()
        if errors:
            QMessageBox.warning(self,"Skipped images","\n".join(errors[:6]))


    def check_stop(self):
        if USER.GetAsyncKeyState(0x77) & 0x8000:
            self.stop()

    def toggle(self):
        if self.worker:
            self.stop()
            return
        refs = [(g["name"],COLORS[i%len(COLORS)],HOME/path,g.get("minimum",self.slider.value())/100)
                for i,g in enumerate(self.groups) if g["enabled"] for path in g["images"]]
        options = {**DEFAULT_OPTIONS, **self.data.get("detection",{})}
        if self.ai.isChecked():
            job = active_job(self.library["active"])
            if not job:
                QMessageBox.information(self,"AI mode","Train a model for this world in Training Studio first.")
                return
            categories = {uid:(g["name"],COLORS[i%len(COLORS)])
                          for i,g in enumerate(self.groups) if g["enabled"] and "training_id" in g
                          for uid in [g["training_id"],*g.get("aliases",[])]}
            options["neural"] = (job,categories,self.conf.value()/100)
        else:
            crops = [(g["name"],COLORS[i%len(COLORS)],box,g.get("minimum",self.slider.value())/100)
                     for i,g in enumerate(self.groups) if g["enabled"] for box in self.linked_boxes(g)]
            refs.extend(sorted(crops,key=lambda ref:ref[2][0]))
            if not refs:
                QMessageBox.information(self,"References needed", self.box_error or
                    "Add an image or draw a Studio box for an enabled category in this world.")
                return
        self.save()
        self.overlay = Overlay(self.library["active"])
        self.overlay.show()
        if sys.getwindowsversion().build < 19041 or not USER.SetWindowDisplayAffinity(int(self.overlay.winId()),0x11):
            self.overlay.close()
            self.overlay = None
            QMessageBox.warning(self,"Display unavailable","Windows could not exclude the overlay from capture. Use Windows 10 version 2004 or newer with desktop composition enabled.")
            return
        self.body.setEnabled(False)
        self.studio.setEnabled(False)
        self.ai.setEnabled(False)
        self.conf.setEnabled(False)
        self.world_bar.setEnabled(False)
        self.options.setEnabled(False)
        self.action.setText("STOP   /   F8")
        self.status.setText("●   SCANNING")
        self.error = ""
        self.worker = Detector(refs,self.multi.isChecked(),options)
        self.worker.results.connect(self.draw)
        self.worker.failed.connect(self.record_error)
        self.worker.finished.connect(self.finished)
        self.showMinimized()
        self.timer.start(35)
        self.worker.start()

    def draw(self,frame):
        if self.overlay and self.worker and not self.worker.isInterruptionRequested():
            self.overlay.pending = frame

    def record_error(self,message):
        self.error = message

    def stop(self):
        self.timer.stop()
        if self.worker:
            self.worker.requestInterruption()
            self.overlay.hide()

    def finished(self):
        self.timer.stop()
        self.overlay.close()
        self.overlay.deleteLater()
        self.overlay = None
        self.worker.deleteLater()
        self.worker = None
        self.status.setText("●   IDLE")
        self.body.setEnabled(True)
        self.studio.setEnabled(True)
        self.ai.setEnabled(True)
        self.mode_changed()
        self.world_bar.setEnabled(True)
        self.options.setEnabled(True)
        self.action.setText("START")
        self.showNormal()
        self.raise_()
        if self.error:
            QMessageBox.warning(self,"Scanning stopped",self.error)

    def closeEvent(self,event):
        if self.worker:
            self.stop()
            self.worker.wait()
            self.overlay.close()
        self.save()
        event.accept()


STYLE = """
QWidget { background:#0e1019;color:#f5f4ff;font: 10pt 'Segoe UI'; }
QFrame#panel { background:#171925;border:1px solid #2a2c3f;border-radius:16px; }
QLabel,QCheckBox {background:transparent;}
QLabel#brand {font: bold 21pt 'Segoe UI';}
QLabel#heading {font:bold 14pt 'Segoe UI';}
QLabel#muted {color:#a4a7bf;font: 9pt 'Segoe UI';}
QLabel#pill,QLabel#score {color:#bca8ff;font-weight:bold;background:#282042;border-radius:9px;padding:7px 12px;}
QLabel#empty {color:#aaaec8;border:1px dashed #474064;border-radius:14px;background:#131521;}
QPushButton {background:#292b40;color:#e5e4f6;padding:9px 15px;border:0;border-radius:9px;font-weight:600;}
QPushButton:hover {background:#3b3b55;}
QPushButton:checked {background:#7046d6;color:white;}
QPushButton:disabled {color:#77798e;background:#222437;}
QPushButton#accent,QPushButton#start {background:#7952ec;color:white;}
QPushButton#start {font:bold 12pt 'Segoe UI';}
QPushButton#accent:hover,QPushButton#start:hover {background:#916cff;}
QListWidget {border:0;background:transparent;outline:none;}
QListWidget::item {padding:9px 6px;margin:2px;border-radius:7px;}
QListWidget::item:hover {background:#222639;}
QListWidget::item:selected {background:#382e5a;color:white;}
QCheckBox {spacing:8px;}
QCheckBox::indicator {width:16px;height:16px;background:#24263a;border:1px solid #515574;border-radius:5px;}
QCheckBox::indicator:checked {background:#a18aff;border:3px solid #6046b9;width:12px;height:12px;}
QSlider::groove:horizontal {height:5px;background:#34364d;border-radius:2px;}
QSlider::sub-page:horizontal {background:#8965ff;}
QSlider::handle:horizontal {width:16px;margin:-6px 0;background:#c0abff;border-radius:8px;}
QLineEdit {padding:8px;background:#25273a;}
QSpinBox {background:#232538;border:1px solid #464563;border-radius:6px;padding:5px;min-width:54px;}
"""

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    try:
        HOME.mkdir(parents=True,exist_ok=True)
        lock = QLockFile(str(HOME / "lens.lock"))
        if not lock.tryLock(0):
            QMessageBox.information(None,"Breakable Lens","The library is already open or unavailable.")
            sys.exit(1)
        library = Library()
        library.show()
    except Exception as exc:
        QMessageBox.critical(None,"Cannot open library",str(exc))
        sys.exit(1)
    sys.exit(app.exec())

