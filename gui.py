"""
Drag & drop window for the folder synchronizer in thecode.py.

Usage:
    .venv/bin/python gui.py
"""

import logging
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from thecode import logger, synchronize, validate_paths

FORMATTER = logging.Formatter("%(asctime)s %(levelname)s: %(message)s")


class DropZone(QFrame):
    """A box that accepts a dropped folder (or a click to browse)."""

    pathChanged = Signal(Path)

    STYLE = """
        DropZone {{
            border: 2px dashed {border};
            border-radius: 12px;
            background: {bg};
        }}
        QLabel {{ border: none; background: transparent; }}
    """

    def __init__(self, title: str):
        super().__init__()
        self.title = title
        self.path: Path | None = None
        self.setAcceptDrops(True)
        self.setMinimumSize(260, 150)
        self.setCursor(Qt.PointingHandCursor)

        self.title_label = QLabel(f"<b>{title}</b>")
        self.hint_label = QLabel("Drag a folder here\nor click to choose")
        self.path_label = QLabel("")
        self.path_label.setWordWrap(True)
        for label in (self.title_label, self.hint_label, self.path_label):
            label.setAlignment(Qt.AlignCenter)
        self.hint_label.setStyleSheet("color: gray;")

        layout = QVBoxLayout(self)
        layout.addWidget(self.title_label)
        layout.addWidget(self.hint_label)
        layout.addWidget(self.path_label)
        self._set_style(highlight=False)

    def _set_style(self, highlight: bool) -> None:
        if highlight:
            self.setStyleSheet(self.STYLE.format(border="#3b82f6", bg="rgba(59,130,246,0.12)"))
        elif self.path:
            self.setStyleSheet(self.STYLE.format(border="#22c55e", bg="rgba(34,197,94,0.08)"))
        else:
            self.setStyleSheet(self.STYLE.format(border="#9ca3af", bg="transparent"))

    @staticmethod
    def _folder_from(event) -> Path | None:
        urls = event.mimeData().urls()
        if len(urls) != 1 or not urls[0].isLocalFile():
            return None
        path = Path(urls[0].toLocalFile())
        return path if path.is_dir() else None

    def dragEnterEvent(self, event):
        if self._folder_from(event):
            event.acceptProposedAction()
            self._set_style(highlight=True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_style(highlight=False)

    def dropEvent(self, event):
        folder = self._folder_from(event)
        if folder:
            self.set_path(folder)
            event.acceptProposedAction()
        self._set_style(highlight=False)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            folder = QFileDialog.getExistingDirectory(self, f"Choose {self.title.lower()}")
            if folder:
                self.set_path(Path(folder))

    def set_path(self, path: Path) -> None:
        self.path = path
        self.hint_label.setText(f"📁 {path.name or path}")
        self.hint_label.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.path_label.setText(str(path))
        self.path_label.setStyleSheet("color: gray; font-size: 11px;")
        self._set_style(highlight=False)
        self.pathChanged.emit(path)


class LogBridge(QObject):
    message = Signal(str)


class QtLogHandler(logging.Handler):
    """Forwards log records from the worker thread to the GUI thread."""

    def __init__(self):
        super().__init__()
        self.bridge = LogBridge()
        self.setFormatter(FORMATTER)

    def emit(self, record):
        self.bridge.message.emit(self.format(record))


class SyncWorker(QThread):
    """Runs the synchronization loop; can be stopped between passes."""

    progress = Signal(int, int)  # finished pass number, total

    def __init__(self, source: Path, replica: Path, interval: int, count: int):
        super().__init__()
        self.source, self.replica = source, replica
        self.interval, self.count = interval, count
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        logger.info(f"Source: {self.source.resolve()}")
        logger.info(f"Replica: {self.replica.resolve()}")
        logger.info(f"Interval: {self.interval} s, synchronizations: {self.count}")
        for number in range(1, self.count + 1):
            if self._stop.is_set():
                break
            started = time.monotonic()
            logger.info(f"Synchronization #{number} of {self.count} started")
            try:
                synchronize(self.source, self.replica)
                logger.info(f"Synchronization #{number} finished")
            except OSError as e:
                logger.error(f"Synchronization #{number} failed: {e}")
            self.progress.emit(number, self.count)
            if number < self.count:
                remaining = max(0.0, self.interval - (time.monotonic() - started))
                if self._stop.wait(remaining):
                    break
        if self._stop.is_set():
            logger.info("Stopped by user")
        else:
            logger.info(f"All {self.count} synchronizations done")


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Folder Sync")
        self.resize(640, 560)
        self.worker: SyncWorker | None = None
        self.file_handler: logging.Handler | None = None

        self.source_zone = DropZone("Source")
        self.replica_zone = DropZone("Replica")
        self.replica_zone.pathChanged.connect(self._suggest_log_file)
        arrow = QLabel("➜")
        arrow.setStyleSheet("font-size: 28px;")

        zones = QHBoxLayout()
        zones.addWidget(self.source_zone)
        zones.addWidget(arrow)
        zones.addWidget(self.replica_zone)

        self.interval_box = QSpinBox(minimum=0, maximum=86400, value=10, suffix=" s")
        self.count_box = QSpinBox(minimum=1, maximum=1_000_000, value=3)
        self.log_edit = QLineEdit(str(Path.cwd() / "sync.log"))
        browse_log = QPushButton("…")
        browse_log.setFixedWidth(32)
        browse_log.clicked.connect(self._choose_log_file)
        log_row = QHBoxLayout()
        log_row.addWidget(self.log_edit)
        log_row.addWidget(browse_log)

        form = QFormLayout()
        form.addRow("Interval:", self.interval_box)
        form.addRow("Synchronizations:", self.count_box)
        form.addRow("Log file:", log_row)

        self.start_button = QPushButton("Start")
        self.start_button.setMinimumHeight(36)
        self.start_button.setDefault(True)
        self.start_button.clicked.connect(self._toggle)
        open_log = QPushButton("Open log")
        open_log.setMinimumHeight(36)
        open_log.clicked.connect(self._open_log)
        buttons = QHBoxLayout()
        buttons.addWidget(self.start_button, stretch=1)
        buttons.addWidget(open_log)

        self.status = QLabel("Ready")
        self.status.setStyleSheet("color: gray;")

        self.log_view = QPlainTextEdit(readOnly=True)
        self.log_view.setStyleSheet("font-family: Menlo, monospace; font-size: 12px;")

        layout = QVBoxLayout(self)
        layout.addLayout(zones)
        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self.status)
        layout.addWidget(self.log_view, stretch=1)

        self.gui_handler = QtLogHandler()
        self.gui_handler.bridge.message.connect(self.log_view.appendPlainText)
        logger.addHandler(self.gui_handler)
        logger.setLevel(logging.INFO)

        self.settings = QSettings("FolderSync", "FolderSync")
        self._load_settings()

    def _load_settings(self) -> None:
        s = self.settings
        for key, zone in (("source", self.source_zone), ("replica", self.replica_zone)):
            value = s.value(key, "")
            if value and Path(value).is_dir():
                zone.set_path(Path(value))
        self.interval_box.setValue(int(s.value("interval", 10)))
        self.count_box.setValue(int(s.value("count", 3)))
        log_file = s.value("log_file", "")
        if log_file:
            self.log_edit.setText(log_file)

    def _save_settings(self) -> None:
        s = self.settings
        s.setValue("source", str(self.source_zone.path or ""))
        s.setValue("replica", str(self.replica_zone.path or ""))
        s.setValue("interval", self.interval_box.value())
        s.setValue("count", self.count_box.value())
        s.setValue("log_file", self.log_edit.text())

    def _open_log(self) -> None:
        log_file = Path(self.log_edit.text()).expanduser()
        if log_file.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_file)))
        else:
            QMessageBox.information(self, "Folder Sync", "The log file does not exist yet.")

    def _confirm_replica(self, source: Path, replica: Path) -> bool:
        """Warn before deleting files that exist only in the replica."""
        if not replica.is_dir():
            return True
        extra = [p for p in replica.iterdir() if not (source / p.name).exists()]
        if not extra:
            return True
        names = "\n".join(f"  • {p.name}" for p in extra[:8])
        more = f"\n  … and {len(extra) - 8} more" if len(extra) > 8 else ""
        answer = QMessageBox.question(
            self, "Folder Sync",
            f"These items in the replica are not in the source and will be DELETED:\n\n"
            f"{names}{more}\n\nContinue?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        return answer == QMessageBox.Yes

    def _on_progress(self, number: int, total: int) -> None:
        self.status.setText(f"Synchronization {number} of {total} done at {time.strftime('%H:%M:%S')}")

    def _suggest_log_file(self, replica: Path) -> None:
        self.log_edit.setText(str(replica.parent / "sync.log"))

    def _choose_log_file(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Log file", self.log_edit.text())
        if path:
            self.log_edit.setText(path)

    def _toggle(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.start_button.setEnabled(False)
            self.start_button.setText("Stopping…")
        else:
            self._start()

    def _start(self) -> None:
        source, replica = self.source_zone.path, self.replica_zone.path
        if not source or not replica:
            QMessageBox.warning(self, "Folder Sync", "Drop both a source and a replica folder.")
            return
        error = validate_paths(source, replica)
        if error:
            QMessageBox.warning(self, "Folder Sync", error)
            return
        if not self._confirm_replica(source, replica):
            return
        self._save_settings()

        log_file = Path(self.log_edit.text()).expanduser()
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            self.file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, "Folder Sync", f"Cannot open log file: {e}")
            return
        self.file_handler.setFormatter(FORMATTER)
        logger.addHandler(self.file_handler)

        self.worker = SyncWorker(source, replica, self.interval_box.value(), self.count_box.value())
        self.worker.finished.connect(self._on_finished)
        self.worker.progress.connect(self._on_progress)
        self.status.setText("Running…")
        self._set_inputs_enabled(False)
        self.start_button.setText("Stop")
        self.worker.start()

    def _on_finished(self) -> None:
        if self.file_handler:
            logger.removeHandler(self.file_handler)
            self.file_handler.close()
            self.file_handler = None
        self._set_inputs_enabled(True)
        self.start_button.setEnabled(True)
        self.start_button.setText("Start")
        if not self.status.text().startswith("Synchronization"):
            self.status.setText("Stopped")

    def _set_inputs_enabled(self, enabled: bool) -> None:
        for widget in (self.source_zone, self.replica_zone, self.interval_box,
                       self.count_box, self.log_edit):
            widget.setEnabled(enabled)

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait()
        self._save_settings()
        event.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Folder Sync")
    icon = Path(__file__).parent / "Folder Sync.app" / "Contents" / "Resources" / "AppIcon.icns"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
