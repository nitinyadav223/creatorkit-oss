"""CreatorKit desktop editor."""

import sys
from pathlib import Path
from threading import Event
from PySide6.QtCore import Qt, QUrl, Signal, QThread, QTimer, QPropertyAnimation
from PySide6.QtGui import QColor, QPainter, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QListWidget,
    QDoubleSpinBox,
    QComboBox,
    QCheckBox,
    QFileDialog,
    QProgressBar,
    QScrollArea,
    QMessageBox,
    QStackedWidget,
    QSplitter,
    QGraphicsOpacityEffect,
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from engine import RATIOS, Edit, Cancelled, export, probe

STYLE = """
QWidget {background:#101116;color:#ebeef5;font:13px 'Helvetica Neue';}
QWidget#panel,QScrollArea {background:#191b22;border-radius:12px;}
#panel QLabel,#panel QCheckBox {background:transparent}
QLabel#brand {font-size:22px;font-weight:bold;letter-spacing:-1px}
QLabel#muted {color:#969eaf;font-size:12px}
QLabel#section {color:#a2acc0;font-size:11px;font-weight:600;letter-spacing:1px}
QPushButton,QComboBox,QDoubleSpinBox {background:#292c37;border-radius:7px;padding:9px;border:1px solid #353947}
QPushButton:hover {background:#383d4c}
QPushButton#primary {background:#a4f1ce;color:#0b2922;border:0;font-weight:bold;padding:11px 18px}
QPushButton#primary:hover {background:#c1ffe0}
QPushButton:disabled,QPushButton#primary:disabled {background:#23262d;color:#747b89}
QListWidget {border:none;background:transparent;outline:none}
QListWidget::item {padding:12px 6px;border-radius:6px}
QListWidget::item:selected {background:#24443d;color:#a4f1ce}
QProgressBar {background:#303542;border:none;border-radius:3px;max-height:6px}
QProgressBar::chunk {background:#a4f1ce;border-radius:3px}
QCheckBox {spacing:8px;padding:5px 0}
QSplitter::handle {background:#101116}
"""


def clock(t):
    m, s = divmod(max(0, t), 60)
    return f"{int(m):02}:{s:06.3f}"


def label(text, name="muted"):
    w = QLabel(text)
    w.setObjectName(name)
    w.setTextFormat(Qt.PlainText)
    return w


def button(text, action, primary=False):
    w = QPushButton(text)
    w.clicked.connect(action)
    if primary:
        w.setObjectName("primary")
    return w


def combo(items):
    w = QComboBox()
    w.addItems(list(items))
    return w


def spin(low, high, value, suffix):
    w = QDoubleSpinBox()
    w.setDecimals(3 if suffix == " s" else 0)
    w.setRange(low, high)
    w.setSingleStep(0.1 if suffix == " s" else 1)
    w.setValue(value)
    w.setSuffix(suffix)
    return w


def panel():
    w = QWidget()
    w.setObjectName("panel")
    box = QVBoxLayout(w)
    box.setContentsMargins(14, 16, 14, 16)
    box.setSpacing(10)
    return w, box


class Timeline(QWidget):
    changed = Signal(str, float)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(82)
        self.duration = 1
        self.start = self.position = 0
        self.end = 1
        self.cut = False
        self.setCursor(Qt.CrossCursor)
        self.setToolTip("Click to seek • Drag the mint handles to set In and Out")

    def x(self, t):
        return 10 + round((self.width() - 20) * t / self.duration)

    def paintEvent(self, event):
        p = QPainter(self)
        a, b = self.x(self.start), self.x(self.end)
        mint = QColor("#a4f1ce")
        rest = QColor("#303542")
        keep = QColor("#316857")
        p.fillRect(10, 29, self.width() - 20, 40, keep if self.cut else rest)
        p.fillRect(a, 29, b - a, 40, QColor("#874651") if self.cut else keep)
        p.setPen(QColor("#818a9f"))
        for i in range(41):
            x = self.x(i * self.duration / 40)
            p.drawLine(x, 24, x, 20 if i % 10 else 16)
            if not i % 10 and i < 40:
                p.drawText(x, 13, f"{self.duration * i / 40:.1f}s")
        for x in (a, b):
            p.fillRect(x - 4, 26, 8, 46, mint)
        p.fillRect(self.x(self.position) - 1, 14, 2, 63, QColor("white"))
        p.end()

    def mousePressEvent(self, e):
        x = e.position().x()
        self.drag = "seek"
        if e.position().y() > 24:
            for key in ("start", "end"):
                if abs(x - self.x(getattr(self, key))) < 9:
                    self.drag = key
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        t = (e.position().x() - 10) * self.duration / (self.width() - 20)
        self.changed.emit(self.drag, max(0, min(t, self.duration)))


class Batch(QThread):
    update = Signal(int, str)

    def __init__(self, jobs, folder):
        super().__init__()
        self.jobs, self.folder = jobs, folder
        self.stop = Event()
        self.errors = []
        self.done = 0

    def run(self):
        for i, job in enumerate(self.jobs):

            def report(n):
                stage = "Transcribing" if n >= 92 else "Rendering" if n else "Preparing"
                self.update.emit(
                    int((100 * i + n) / len(self.jobs)),
                    f"{stage}   {i + 1} / {len(self.jobs)}   ·   {job.clip.path.name}",
                )

            report(0)
            try:
                export(job, self.folder, self.stop, report)
                self.done += 1
            except Cancelled:
                break
            except Exception as exc:
                self.errors.append(f"{job.clip.path.name} — {exc}")


class Studio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CreatorKit  /  Local video editor")
        self.resize(1220, 780)
        self.setAcceptDrops(True)
        self.clips = {}
        self.job = None
        self.model = Path(sys.prefix) / "ggml-tiny.bin"
        self.folder = None
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)
        header = QHBoxLayout()
        layout.addLayout(header)
        header.addWidget(label("CreatorKit", "brand"))
        header.addSpacing(16)
        header.addWidget(label("LOCAL  /  VIDEO EDITOR", "section"))
        header.addStretch()
        header.addWidget(button("+   Import videos", self.pick, True))
        split = QSplitter()
        split.setHandleWidth(12)
        split.setChildrenCollapsible(False)
        layout.addWidget(split, 1)
        left, library = panel()
        left.setMinimumWidth(150)
        split.addWidget(left)
        self.count = label("MEDIA   /   0", "section")
        library.addWidget(self.count)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.select)
        library.addWidget(self.list, 1)
        self.remove = button("Remove from list", self.discard)
        library.addWidget(self.remove)
        center = QWidget()
        center.setMinimumWidth(350)
        split.addWidget(center)
        stage = QVBoxLayout(center)
        stage.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        empty, box = panel()
        box.addStretch()
        for text, style in [
            ("Drop videos here", "brand"),
            ("MP4   ·   MOV   ·   MKV   ·   WebM   ·   AVI   ·   M4V", "muted"),
            ("Your files stay on this Mac.", "muted"),
        ]:
            title_label = label(text, style)
            title_label.setAlignment(Qt.AlignCenter)
            box.addWidget(title_label)
        box.addStretch()
        self.video = QVideoWidget()
        self.video.setMinimumSize(100, 90)
        self.stack.addWidget(empty)
        self.stack.addWidget(self.video)
        self.player.setVideoOutput(self.video)
        stage.addWidget(self.stack, 1)
        self.controls, ctl = panel()
        stage.addWidget(self.controls)
        bar = QHBoxLayout()
        ctl.addLayout(bar)
        self.play = button("Play", self.toggle)
        bar.addWidget(self.play)
        self.time = label("00:00.000")
        bar.addWidget(self.time)
        bar.addStretch()
        bar.addWidget(label("SOURCE", "section"))
        self.line = Timeline()
        ctl.addWidget(self.line)
        self.line.changed.connect(self.seek)
        marks = QHBoxLayout()
        ctl.addLayout(marks)
        self.start, self.end = [spin(0, 1, i, " s") for i in (0, 1)]
        for title, field in [("In", self.start), ("Out", self.end)]:
            marks.addWidget(
                button(
                    title,
                    lambda checked=False, f=field: f.setValue(
                        self.player.position() / 1000
                    ),
                )
            )
            marks.addWidget(field)
            field.valueChanged.connect(self.save)
        self.mode = combo(["Keep selection", "Cut selection"])
        self.mode.currentIndexChanged.connect(self.save)
        ctl.addWidget(self.mode)
        right, settings = panel()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setMinimumWidth(245)
        scroll.setWidget(right)
        split.addWidget(scroll)
        split.setSizes([200, 660, 280])
        self.ratio = combo(RATIOS)
        self.quality = combo(
            [
                "High quality   ·   CRF 18",
                "Balanced   ·   CRF 23",
                "Small file   ·   CRF 29",
            ]
        )
        self.quality.setCurrentIndex(1)
        self.silence = QCheckBox("Remove silence")
        self.db = spin(-80, -5, -35, " dB")
        self.gap = spin(0.2, 10, 0.5, " s")
        self.lang = combo(["Off", "English", "Hindi", "Hinglish · auto"])
        self.choose = button("Select model…", self.pick_model)
        self.model_label = label(
            self.model.name if self.model.exists() else "No model selected"
        )
        for title, widgets in [
            ("FRAME   /   FIT WITH BARS", [self.ratio]),
            ("MP4   /   H.264 + AAC", [self.quality]),
            ("AUDIO", [self.silence, label("Threshold  /  Minimum pause")]),
            ("CAPTIONS   /   SRT + VTT", [self.lang, self.choose, self.model_label]),
        ]:
            settings.addWidget(label(title, "section"))
            for w in widgets:
                settings.addWidget(w)
            if title == "AUDIO":
                row = QHBoxLayout()
                settings.addLayout(row)
                for w in [self.db, self.gap]:
                    row.addWidget(w)
                    w.setEnabled(False)
                    self.silence.toggled.connect(w.setEnabled)
            settings.addSpacing(6)
        settings.addStretch()
        self.all = QCheckBox("Process entire list")
        settings.addWidget(self.all)
        self.render = button("Export…", self.begin, True)
        settings.addWidget(self.render)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        self.status = label("Ready   ·   Local processing")
        self.status.setMinimumWidth(0)
        footer.addWidget(self.status, 1)
        self.open = button(
            "Show exports",
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.folder)),
        )
        self.open.hide()
        footer.addWidget(self.open)
        self.cancel = button("Cancel export", self.abort)
        self.cancel.hide()
        footer.addWidget(self.cancel)
        self.player.positionChanged.connect(self.tick)
        self.player.playbackStateChanged.connect(
            lambda state: self.play.setText(
                "Pause" if state == QMediaPlayer.PlayingState else "Play"
            )
        )
        self.player.errorOccurred.connect(
            lambda err, msg: self.status.setText("Preview unavailable · " + msg)
        )
        self.select(-1)
        effect = QGraphicsOpacityEffect(header.itemAt(0).widget())
        header.itemAt(0).widget().setGraphicsEffect(effect)
        self.fade = QPropertyAnimation(effect, b"opacity")
        self.fade.setDuration(450)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.start()

    def pick_model(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Multilingual model", "", "Models (*.bin)"
        )
        if path:
            self.model = Path(path)
            self.model_label.setText(self.model.name)

    def dragEnterEvent(self, event):
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.load(
            [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        )
        event.acceptProposedAction()

    def pick(self):
        self.load(
            QFileDialog.getOpenFileNames(
                self,
                "Import videos",
                "",
                "Videos (*.mp4 *.mov *.mkv *.avi *.webm *.m4v)",
            )[0]
        )

    def load(self, paths):
        errors = []
        for path in paths:
            try:
                clip = probe(path)
                if clip.path in self.clips:
                    continue
                self.clips[clip.path] = (clip, 0, clip.duration, False)
                self.list.addItem(clip.path.name)
                self.list.item(self.list.count() - 1).setToolTip(str(clip.path))
            except Exception as exc:
                errors.append(f"{Path(path).name} — {exc}")
        if self.clips and self.list.currentRow() < 0:
            self.list.setCurrentRow(0)
        self.refresh()
        if errors:
            QMessageBox.warning(self, "Import errors", "\n".join(errors))

    def discard(self):
        index = self.list.currentRow()
        if index < 0:
            return
        self.list.blockSignals(True)
        del self.clips[list(self.clips)[index]]
        self.list.takeItem(index)
        self.list.setCurrentRow(min(index, len(self.clips) - 1))
        self.list.blockSignals(False)
        self.select(self.list.currentRow())

    def refresh(self):
        self.count.setText(f"MEDIA   /   {len(self.clips)}")
        active = self.list.currentRow() >= 0
        self.controls.setEnabled(active)
        self.render.setEnabled(active and self.job is None)
        self.remove.setEnabled(active)
        self.stack.setCurrentIndex(int(active))

    def select(self, index):
        self.player.stop()
        self.refresh()
        if index < 0:
            self.player.setSource(QUrl())
            return
        clip, a, b, cut = list(self.clips.values())[index]
        self.line.duration = clip.duration
        for field, t in [(self.start, a), (self.end, b)]:
            field.blockSignals(True)
            field.setMaximum(clip.duration)
            field.setValue(t)
            field.blockSignals(False)
        self.mode.setCurrentIndex(int(cut))
        self.save()
        self.tick(0)
        self.player.setSource(QUrl.fromLocalFile(str(clip.path)))
        self.player.pause()

    def save(self):
        index = self.list.currentRow()
        if index < 0:
            return
        clip = list(self.clips.values())[index][0]
        self.line.start = self.start.value()
        self.line.end = min(clip.duration, self.end.value())
        self.line.cut = bool(self.mode.currentIndex())
        self.clips[clip.path] = (clip, self.line.start, self.line.end, self.line.cut)
        self.line.update()

    def tick(self, ms):
        self.line.position = ms / 1000
        self.line.update()
        self.time.setText(clock(ms / 1000) + "  /  " + clock(self.line.duration))

    def toggle(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def seek(self, key, t):
        if key != "seek":
            t = (
                min(t, self.end.value() - 0.01)
                if key == "start"
                else max(t, self.start.value() + 0.01)
            )
            getattr(self, key).setValue(t)
        self.player.setPosition(round(1000 * t))

    def begin(self):
        items = list(self.clips.values())
        if not self.all.isChecked():
            items = [items[self.list.currentRow()]]
        jobs = []
        for clip, a, b, cut in items:
            if b - a <= 0.01 or (cut and a <= 0.01 and b >= clip.duration - 0.01):
                QMessageBox.warning(
                    self, "Invalid selection", f"Adjust In and Out for {clip.path.name}"
                )
                return
            language = ["", "en", "hi", "auto"][self.lang.currentIndex()]
            if language and (not self.model.is_file() or not clip.audio):
                QMessageBox.warning(
                    self,
                    "Captions",
                    "Choose a multilingual model and clips with audio.",
                )
                return
            jobs.append(
                Edit(
                    clip,
                    a,
                    b,
                    self.ratio.currentText(),
                    [18, 23, 29][self.quality.currentIndex()],
                    cut,
                    self.silence.isChecked(),
                    int(self.db.value()),
                    self.gap.value(),
                    language,
                    str(self.model),
                )
            )
        folder = QFileDialog.getExistingDirectory(
            self, "Export MP4 files to…", self.folder or str(Path.home() / "Movies")
        )
        if not folder:
            return
        self.folder = folder
        self.open.hide()
        self.player.pause()
        self.job = Batch(jobs, folder)
        self.job.update.connect(self.report)
        self.job.finished.connect(self.finish)
        self.refresh()
        self.cancel.show()
        self.cancel.setEnabled(True)
        self.job.start()

    def abort(self):
        self.job.stop.set()
        self.cancel.setEnabled(False)
        self.status.setText("Cancelling…")

    def report(self, n, text):
        self.progress.setValue(n)
        self.status.setText(text)

    def finish(self):
        job = self.job
        self.job = None
        self.cancel.hide()
        self.open.setVisible(job.done > 0)
        self.refresh()
        state = "Cancelled" if job.stop.is_set() else "Finished"
        self.report(
            round(100 * job.done / len(job.jobs)),
            f"{state}   ·   {job.done} of {len(job.jobs)} exported",
        )
        if job.errors:
            QMessageBox.warning(self, "Export errors", "\n".join(job.errors))
        job.deleteLater()

    def closeEvent(self, event):
        if self.job:
            self.abort()
            event.ignore()
            QTimer.singleShot(250, self.close)
        else:
            self.player.stop()
            event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = Studio()
    window.show()
    window.load(sys.argv[1:])
    sys.exit(app.exec())
