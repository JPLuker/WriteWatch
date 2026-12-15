from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sys
import os

from PySide6.QtCore import Qt, QTimer, QStandardPaths, QLockFile, QSettings, QUrl, QSize, QBuffer, QIODevice, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap, QIcon, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFileDialog, QComboBox, QSpinBox, QFrame, QProgressBar,
    QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QDialog, QPlainTextEdit, QAbstractItemView, QScrollArea, QCheckBox, QToolButton, QMenu, QToolBox, QDoubleSpinBox, QGridLayout,
)
from . import __version__
from .core import ScriptError, Session, Store, Tracker
from .formats import file_filter, format_name
from .controls import SegmentedChoice, GoalChoice

from .theme import AmbientCanvas, apply_theme, stylesheet, DARK, FloatingTabs, nav_icon
STYLE = stylesheet(True)
ISSUES_URL = "https://github.com/JPLuker/WriteWatch/issues/new/choose"



def label(text, name=None):
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        item.setObjectName(name)
    return item


def button(text, callback, primary=False):
    item = QPushButton(text)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        item.setObjectName("primary")
    item.clicked.connect(callback)
    return item


def icon():
    pix = QPixmap(128, 128)
    pix.fill(QColor(DARK["canvas"]))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(DARK["accent"]))
    p.drawRoundedRect(12, 12, 104, 104, 26, 26)
    p.setPen(QColor(DARK["onaccent"]))
    p.setFont(QFont(QApplication.font().family(), 49, QFont.Weight.DemiBold))
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "W")
    p.end()
    return QIcon(pix)


def card(session: Session, enabled=None) -> QPixmap:
    """Render only explicit public metrics. No filename or content input exists."""
    pix = QPixmap(1200, 720)
    pix.fill(QColor(DARK["canvas"]))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QColor(DARK["accent"]))
    p.setFont(QFont(QApplication.font().family(), 20, QFont.Weight.DemiBold))
    p.drawText(64, 75, "WriteWatch")
    p.setPen(QColor(DARK["text"]))
    p.setFont(QFont(QApplication.font().family(), 38, QFont.Weight.DemiBold))
    p.drawText(64, 165, "Session complete" if session.status == "done" else "Session interrupted")
    p.setFont(QFont(QApplication.font().family(), 18))
    date = datetime.fromisoformat(session.started).strftime("%B %d, %Y")
    status = "Complete" if session.status == "done" else "Interrupted"
    p.drawText(64, 215, f"{session.mode} session  /  {date}  /  {status}")
    from .metrics import rows, defaults
    selected = rows(session, defaults(session.mode) if enabled is None else enabled)
    for index, (_, title, value) in enumerate(selected):
        x, y = 64 + (index % 2) * 560, 280 + (index // 2) * 66
        p.setPen(QColor(DARK['text']))
        p.setFont(QFont(QApplication.font().family(), 21, QFont.Weight.DemiBold))
        p.drawText(x, y, value)
        p.setPen(QColor(DARK['secondary']))
        p.setFont(QFont(QApplication.font().family(), 13))
        p.drawText(x, y + 24, title)
    p.end()
    return pix


class ShareDialog(QDialog):
    def __init__(self, session, parent=None, review=False):
        super().__init__(parent)
        from .metrics import defaults, rows, summary
        self.enabled = parent.enabled_metrics(session.mode) if parent is not None and hasattr(parent, 'enabled_metrics') else defaults(session.mode)
        self.setWindowTitle("Your session · WriteWatch")
        self.resize(620, 410)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        layout.addWidget(label("Session review" if review else "Session complete", "title"))
        if review:
            date = datetime.fromisoformat(session.started).astimezone().strftime("%A, %B %d, %Y · %I:%M %p")
            layout.addWidget(label(date, "muted"))
            panel = QFrame()
            panel.setObjectName("panel")
            details = QVBoxLayout(panel)
            details.setContentsMargins(20, 16, 20, 16)
            minutes, seconds = divmod(int(session.seconds), 60)
            state = "Completed" if session.status == "done" else "Interrupted — last saved checkpoint"
            for text in [f"{session.mode} · {state}"] + [f"{title}: {value}" for _, title, value in rows(session, self.enabled)]:
                item = label(text)
                item.setWordWrap(True)
                details.addWidget(item)
            details_toggle = QCheckBox("Session details")
            details_toggle.toggled.connect(panel.setVisible)
            panel.hide()
            layout.addWidget(details_toggle)
            layout.addWidget(panel)
        self.text = QPlainTextEdit(summary(session, self.enabled))
        self.text.setReadOnly(True)
        self.text.setMinimumHeight(180)
        layout.addWidget(self.text)
        row = QHBoxLayout()
        self.copy = button("Copy", self.copy_summary, True)
        row.addWidget(self.copy)
        row.addWidget(button("Save image…", lambda: self.save_image(session)))
        row.addWidget(button("Close", self.accept))
        layout.addLayout(row)

    def copy_summary(self):
        QApplication.clipboard().setText(self.text.toPlainText())
        self.copy.setText("Copied")

    def save_image(self, session):
        path, _ = QFileDialog.getSaveFileName(self, "Save share card", "WriteWatch-session.png", "PNG image (*.png)")
        if path:
            save_png(self, card(session, self.enabled), path)


def draw_week_bars(p, recap, x, y, width, height, palette, label_size=12):
    """Seven bars, oldest day first. Shared by the dialog chart and the share image."""
    values = [max(0, recap.day_value(day)) for day in recap.days]
    peak = max(values) or 1
    slot = width / 7
    bar = min(56, slot * 0.56)
    label_height = label_size * 2 + 6
    area = height - label_height
    p.setFont(QFont(QApplication.font().family(), label_size))
    for index, (day, value) in enumerate(zip(recap.days, values)):
        left = x + index * slot + (slot - bar) / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(palette['surface3']))
        p.drawRoundedRect(QRectF(left, y, bar, area), 8, 8)
        if value > 0:
            filled = max(8, area * value / peak)
            p.setBrush(QColor(palette['accent']))
            p.drawRoundedRect(QRectF(left, y + area - filled, bar, filled), 8, 8)
        p.setPen(QColor(palette['text'] if day.day == recap.end else palette['secondary']))
        p.drawText(QRectF(x + index * slot, y + area + 4, slot, label_height),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, day.day.strftime('%a'))


class WeekChart(QWidget):
    def __init__(self, recap, parent=None):
        super().__init__(parent)
        self.recap = recap
        self.setMinimumHeight(170)
        unit = {'time': 'minutes', 'net': 'net words', 'sessions': 'sessions'}[recap.chart_key]
        self.setAccessibleName(f'{unit.capitalize()} per day')
        self.setAccessibleDescription('; '.join(f'{d.day.strftime("%A")}: {recap.day_label(d)}' for d in recap.days))
        self.setToolTip('\n'.join(f'{d.day.strftime("%a %b %d")}: {recap.day_label(d)}' for d in recap.days))

    def paintEvent(self, event):
        from .theme import colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_week_bars(p, self.recap, 0, 8, self.width(), self.height() - 8, colors())
        p.end()


def recap_card(recap) -> QPixmap:
    """Share image for the weekly recap. Aggregates only; no file names exist here."""
    pix = QPixmap(1200, 720)
    pix.fill(QColor(DARK["canvas"]))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QColor(DARK["accent"]))
    p.setFont(QFont(QApplication.font().family(), 20, QFont.Weight.DemiBold))
    p.drawText(64, 75, "WriteWatch")
    p.setPen(QColor(DARK["text"]))
    p.setFont(QFont(QApplication.font().family(), 38, QFont.Weight.DemiBold))
    p.drawText(64, 160, "My week")
    p.setPen(QColor(DARK["secondary"]))
    p.setFont(QFont(QApplication.font().family(), 18))
    p.drawText(64, 205, recap.date_range)
    shown = [row for row in recap.rows() if row[0] != 'Vs. previous 7 days'][:6]
    for index, (title, value) in enumerate(shown):
        x, y = 64 + (index % 2) * 330, 280 + (index // 2) * 96
        p.setPen(QColor(DARK['text']))
        p.setFont(QFont(QApplication.font().family(), 22, QFont.Weight.DemiBold))
        p.drawText(QRectF(x, y - 34, 310, 44), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, value)
        p.setPen(QColor(DARK['secondary']))
        p.setFont(QFont(QApplication.font().family(), 13))
        p.drawText(x, y + 26, title)
    if recap.sessions:
        draw_week_bars(p, recap, 740, 250, 400, 380, DARK, 14)
    else:
        p.drawText(64, 290, "No sessions in these 7 days")
    p.end()
    return pix


class RecapDialog(QDialog):
    def __init__(self, recap, parent=None):
        super().__init__(parent)
        self.recap = recap
        self.setWindowTitle("Weekly recap · WriteWatch")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        layout.addWidget(label("My week", "title"))
        layout.addWidget(label(recap.date_range, "muted"))
        rows = recap.rows()
        if rows:
            self.chart = WeekChart(recap)
            layout.addWidget(self.chart)
            panel = QFrame()
            panel.setObjectName("panel")
            grid = QGridLayout(panel)
            grid.setContentsMargins(20, 16, 20, 16)
            grid.setHorizontalSpacing(24)
            grid.setVerticalSpacing(12)
            for index, (title, value) in enumerate(rows):
                cell = QVBoxLayout()
                cell.setSpacing(2)
                number = label(value)
                number.setWordWrap(True)
                number.setStyleSheet("font-size: 18px; font-weight: 600;")
                caption = label(title, "muted")
                cell.addWidget(number)
                cell.addWidget(caption)
                grid.addLayout(cell, index // 2, index % 2, Qt.AlignmentFlag.AlignTop)
            layout.addWidget(panel)
        else:
            self.chart = None
            layout.addWidget(label("No sessions in these 7 days", "muted"))
        layout.addStretch()
        row = QHBoxLayout()
        self.copy = button("Copy", self.copy_summary, True)
        self.save = button("Save image…", self.save_image)
        for control in (self.copy, self.save):
            control.setEnabled(bool(rows))
            row.addWidget(control)
        row.addStretch()
        row.addWidget(button("Close", self.accept))
        layout.addLayout(row)
        # Fit the content: an empty week should not open as a tall blank window.
        self.resize(620, self.sizeHint().height())

    def copy_summary(self):
        QApplication.clipboard().setText(self.recap.summary())
        self.copy.setText("Copied")

    def save_image(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save weekly recap", f"WriteWatch-week-{self.recap.end.isoformat()}.png", "PNG image (*.png)")
        if path:
            save_png(self, recap_card(self.recap), path)


def save_png(parent, pixmap, path):
    """Write a new PNG; never overwrite an existing file or follow a link."""
    if not path.lower().endswith(".png"):
        path += ".png"
    from .protection import write_new
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    try:
        if not pixmap.save(buffer, "PNG"):
            raise OSError('Image encoding failed')
        write_new(path, bytes(buffer.data()))
        return True
    except FileExistsError:
        QMessageBox.warning(parent, "Choose a new filename", "That file already exists. Choose a new filename; WriteWatch will not overwrite it.")
    except OSError:
        QMessageBox.warning(parent, "Image not saved", "Choose a writable folder and try again.")
    finally:
        buffer.close()
    return False


class Window(QMainWindow):
    def __init__(self, store, update_folder=None, storage=None):
        super().__init__()
        self.store = store
        from .protection import writable_app_file
        for name in ('appearance.ini', 'updates.ini', 'recents.ini', 'metrics.ini'):
            writable_app_file(store.path.parent / name)
        self.watched_paths = set()
        from .storage import Storage
        self.storage = storage or Storage.local(store.path.parent)
        self.metric_settings = QSettings(str(store.path.parent / "metrics.ini"), QSettings.Format.IniFormat)
        self.recent_settings = QSettings(str(store.path.parent / "recents.ini"), QSettings.Format.IniFormat)
        self.recent_settings.setValue("format_version", 1)
        self.path = None
        self.tracker = None
        self.setWindowTitle("WriteWatch")
        self.setWindowIcon(icon())
        self.resize(1000, 850)
        self.setMinimumSize(720, 540)
        base = AmbientCanvas()
        self.setCentralWidget(base)
        layout = QVBoxLayout(base)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        top = QHBoxLayout()
        top.addWidget(label("WriteWatch", "brand"))
        top.addStretch()
        self.menu_button = QToolButton()
        self.menu_button.setObjectName("navigationButton")
        self.menu_button.setMinimumSize(44, 44)
        self.menu_button.setIconSize(QSize(24, 24))
        self.menu_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.menu_button.setIcon(nav_icon(5))
        self.menu_button.setAccessibleName("Navigation menu")
        self.menu_button.setToolTip("Menu")
        self.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.navigation = QMenu(self.menu_button)
        self.navigation.setObjectName("navigationMenu")
        self.navigation.setMinimumWidth(220)
        self.menu_button.setMenu(self.navigation)
        top.addWidget(self.menu_button)
        layout.addLayout(top)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        layout.addWidget(self.tabs)
        self.build_session()
        self.build_history()
        self.build_formats()
        self.build_privacy()
        self.about_pages = [self.tabs.widget(2), self.tabs.widget(3)]
        self.tabs.removeTab(3)
        self.tabs.removeTab(2)
        self.build_settings(update_folder)
        self.history_dialog = self.make_page_dialog(self.tabs.widget(1), "History", 860, 640)
        self.settings_dialog = self.make_page_dialog(self.settings_tab, "Settings", 720, 640)
        self.history_action = self.navigation.addAction(nav_icon(1), "History", self.show_history)
        self.settings_action = self.navigation.addAction(nav_icon(4), "Settings", self.show_settings)
        self.settings_action.setShortcut(QKeySequence.StandardKey.Preferences)
        self.addAction(self.settings_action)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(2000)
        self.refresh_history()
        self.update_view()

    def make_page_dialog(self, page, title, width, height):
        self.tabs.removeTab(self.tabs.indexOf(page))
        dialog = QDialog(self)
        dialog.setWindowTitle(f"{title} · WriteWatch")
        dialog.resize(width, height)
        dialog.setMinimumSize(480, 360)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        layout.addWidget(label(title, "section"))
        layout.addWidget(page)
        page.show()
        close = button("Close", dialog.close)
        close.setAutoDefault(False)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        dialog.finished.connect(lambda _: self.menu_button.setFocus())
        return dialog

    def show_history(self):
        self.refresh_history()
        self.show_page_dialog(self.history_dialog)

    def show_settings(self):
        self.show_page_dialog(self.settings_dialog)

    def show_page_dialog(self, dialog):
        dialog.showNormal() if dialog.isMinimized() else dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def set_update_notice(self, text=""):
        self.settings_action.setText(f"Settings — {text}" if text else "Settings")
        self.menu_button.setToolTip(f"Menu — {text.lower()}" if text else "Menu")
        self.menu_button.setAccessibleName(f"Navigation menu, {text.lower()}" if text else "Navigation menu")

    def add_scroll_tab(self, page, title):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        if title in ('Session', 'Settings', 'Privacy'):
            page.setMaximumWidth(720)
            scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.tabs.addTab(scroll, title)

    def build_settings(self, folder):
        # FOCAL: available update action. Appearance stays neutral.
        self.preferences = QSettings(str(Path(folder) / "appearance.ini"), QSettings.Format.IniFormat) if folder else None
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 24, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(label("Appearance", "section"))
        row = QHBoxLayout()
        row.addWidget(label("Theme"))
        self.theme_choice = QComboBox()
        self.theme_choice.addItems(["System", "Light", "Dark"])
        self.theme_choice.setAccessibleName("Theme")
        self.theme_choice.setCurrentText(self.preferences.value("theme", "System") if self.preferences else "System")
        row.addWidget(self.theme_choice)
        row.addStretch()
        layout.addLayout(row)
        self.ambient_choice = QCheckBox("Ambient background")
        self.ambient_choice.setChecked(self.preferences.value("ambient", True, type=bool) if self.preferences else True)
        layout.addWidget(self.ambient_choice)
        self.theme_choice.currentTextChanged.connect(self.change_appearance)
        self.ambient_choice.toggled.connect(self.change_appearance)
        QApplication.instance().styleHints().colorSchemeChanged.connect(self.change_appearance)
        self.updates = None
        from .updates import updates_disabled
        if folder is not None and not updates_disabled():
            from .update_ui import UpdatesPanel
            self.updates = UpdatesPanel(self, folder)
            layout.addWidget(self.updates)
        layout.addWidget(button("Metrics…", self.edit_metrics))
        layout.addWidget(label("Files", "section"))
        self.remember_files = QCheckBox("Remember recent files")
        self.remember_files.setChecked(self.recent_settings.value("remember", True, type=bool))
        self.remember_files.toggled.connect(self.set_remember_files)
        layout.addWidget(self.remember_files)
        layout.addWidget(button("Clear recent files", self.clear_recents))
        layout.addWidget(label("Data & storage", "section"))
        layout.addWidget(button("Export everything…", self.export_data))
        layout.addWidget(button("Import backup…", self.import_data))
        layout.addWidget(button("Open data folder", self.open_data_folder))
        layout.addWidget(button("Clear update downloads and logs", self.clear_update_cache))
        delete_data = button("Delete all app data…", self.delete_all_data)
        delete_data.setObjectName("destructive")
        layout.addWidget(delete_data)
        layout.addStretch()
        layout.addWidget(button("About WriteWatch", self.show_about))
        self.add_scroll_tab(page, "Settings")
        self.settings_tab = self.tabs.widget(self.tabs.count() - 1)
        if folder is not None:
            self.change_appearance()

    def enabled_metrics(self, mode):
        from .metrics import CATALOG, defaults
        value = self.metric_settings.value(mode, None)
        return defaults(mode) if value is None else [key for key in str(value).split(',') if key in CATALOG]

    def metric_preferences(self):
        return {mode: self.enabled_metrics(mode) for mode in ('Writing', 'Revision')}

    def edit_metrics(self):
        from .metrics import CATALOG, defaults
        dialog = QDialog(self)
        dialog.setWindowTitle('Session metrics')
        dialog.resize(560, 650)
        body = QVBoxLayout(dialog)
        mode = QComboBox()
        mode.addItems(['Writing', 'Revision'])
        mode.setCurrentText(self.mode.currentText())
        body.addWidget(mode)
        note = label('Choose what appears during sessions, in reviews and in shared text/images. Saved-file measurements are not keystroke tracking.')
        note.setWordWrap(True)
        body.addWidget(note)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        choices = QVBoxLayout(content)
        checks = {}
        pending = self.metric_preferences()
        for key, (title, help_text) in CATALOG.items():
            control = QCheckBox(title)
            control.setToolTip(help_text)
            checks[key] = control
            choices.addWidget(control)
            control.toggled.connect(lambda checked, key=key: pending.__setitem__(mode.currentText(), [k for k, c in checks.items() if c.isChecked()]))
        scroll.setWidget(content)
        body.addWidget(scroll)
        def load_mode():
            for key, control in checks.items():
                control.blockSignals(True)
                control.setChecked(key in pending[mode.currentText()])
                control.blockSignals(False)
        mode.currentTextChanged.connect(load_mode)
        def reset():
            pending[mode.currentText()] = defaults(mode.currentText())
            load_mode()
        body.addWidget(button('Reset this mode to defaults', reset))
        actions = QHBoxLayout()
        actions.addWidget(button('Cancel', dialog.reject))
        actions.addWidget(button('Save', dialog.accept, True))
        body.addLayout(actions)
        load_mode()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for name, enabled in pending.items():
                self.metric_settings.setValue(name, ','.join(enabled))
            self.metric_settings.sync()
            self.update_view()
            self.refresh_history()

    def data_ready(self):
        from .protection import writable_app_file
        try:
            for name in ('appearance.ini', 'updates.ini', 'recents.ini', 'metrics.ini', 'history.sqlite3'):
                writable_app_file(self.store.path.parent / name)
        except ValueError as error:
            QMessageBox.warning(self, "Storage protection", str(error))
            return False
        if self.tracker:
            QMessageBox.information(self, "Finish your session first", "Finish your session before managing app data.")
            return False
        if self.updates and self.updates.worker and self.updates.worker.isRunning():
            QMessageBox.information(self, "Update in progress", "Wait for the update check or cancel it before managing app data.")
            return False
        return True

    def export_preferences(self):
        updates = QSettings(str(self.store.path.parent / "updates.ini"), QSettings.Format.IniFormat)
        return dict(theme=self.theme_choice.currentText(), ambient=self.ambient_choice.isChecked(),
                    remember=self.remember_files.isChecked(), recents=self.recent_files(),
                    automatic_updates=updates.value("automatic", True, type=bool),
                    update_channel=updates.value("channel", "Stable"), metrics=self.metric_preferences())

    def export_data(self):
        if not self.data_ready():
            return
        from .data import backup_payload, write_backup
        destination = str(Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)) / "WriteWatch-backup.json")
        path, _ = QFileDialog.getSaveFileName(self, "Export history, settings and recent-file paths", destination, "JSON backup (*.json)")
        if not path:
            return
        if not path.lower().endswith('.json'):
            path += '.json'
        try:
            write_backup(path, backup_payload(self.store, self.export_preferences()))
        except FileExistsError:
            QMessageBox.warning(self, "Choose a new filename", "That file already exists. Choose a new filename; WriteWatch will not overwrite it.")
            return
        except (OSError, ValueError, TypeError):
            QMessageBox.warning(self, "Export failed", "Could not save the backup. Check the destination and free space.")
            return
        QMessageBox.information(self, "Backup saved", "History, settings and recent-file paths were exported. Document contents are not included.")

    def import_data(self):
        if not self.data_ready():
            return
        from .data import read_backup, merge_sessions
        path, _ = QFileDialog.getOpenFileName(self, "Import WriteWatch backup", "", "JSON backup (*.json)")
        if not path:
            return
        try:
            payload = read_backup(path)
        except (OSError, ValueError):
            QMessageBox.warning(self, "Invalid backup", "This backup could not be read or validated. Existing data is unchanged.")
            return
        choice = QMessageBox.question(self, "Import backup?", f"Import {len(payload['sessions'])} sessions and replace settings and recent files? Existing session IDs will be kept.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if choice != QMessageBox.StandardButton.Yes:
            return
        try:
            added = merge_sessions(self.store, payload)
        except Exception:
            QMessageBox.warning(self, "Import failed", "History could not be imported. Existing data is unchanged.")
            return
        prefs = payload['settings']
        from .metrics import default_preferences
        for mode, enabled in prefs.get('metrics', default_preferences()).items():
            self.metric_settings.setValue(mode, ','.join(enabled))
        self.theme_choice.setCurrentText(prefs['theme'])
        self.ambient_choice.setChecked(prefs['ambient'])
        self.remember_files.setChecked(prefs['remember'])
        self.recent_settings.setValue("files", prefs['recents'] if prefs['remember'] else [])
        settings = QSettings(str(self.store.path.parent / "updates.ini"), QSettings.Format.IniFormat)
        settings.setValue("automatic", prefs['automatic_updates'])
        settings.setValue("channel", prefs.get("update_channel", "Stable"))
        if self.updates:
            self.updates.automatic.setChecked(prefs['automatic_updates'])
            self.updates.channel.setCurrentText(prefs.get('update_channel', 'Stable'))
        self.change_appearance()
        saved = True
        for item in (self.preferences, self.recent_settings, self.metric_settings, settings):
            if item is not None:
                item.sync()
                saved = saved and item.status() == QSettings.Status.NoError
        self.refresh_history()
        if saved:
            QMessageBox.information(self, "Backup imported", f"Imported {added} new sessions. Existing sessions were kept.")
        else:
            QMessageBox.warning(self, "Settings could not be saved", "History was imported, but some settings could not be saved. Check folder permissions and free space.")

    def open_data_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.path.parent)))

    def clear_update_cache(self):
        if not self.data_ready():
            return
        from .data import clear_cache
        from .storage import clear_artifacts
        protected = self.protected_documents()
        try:
            clear_cache(self.store.path.parent, protected)
            clear_artifacts(self.storage.cache, protected=protected)
            clear_artifacts(self.storage.logs, logs=True, protected=protected)
            if self.storage.legacy:
                clear_cache(self.storage.legacy, protected)
        except OSError:
            QMessageBox.warning(self, "Could not clear downloads", "Some update files could not be removed. Check folder permissions.")
            return
        if self.updates:
            self.updates.pending = None
            self.updates.restart.setEnabled(False)
            self.updates.restart.setObjectName("")
            self.updates.restart.style().unpolish(self.updates.restart)
            self.updates.restart.style().polish(self.updates.restart)
            self.updates.check.setEnabled(bool(self.updates.installation))
            self.updates.status.setText("Update downloads and logs cleared.")
            self.set_update_notice()
        QMessageBox.information(self, "Downloads cleared", "Recognized update files were cleared. Documents, links and subfolders were kept.")

    def protected_documents(self):
        paths = self.watched_paths | {Path(p) for p in self.recent_files()}
        if self.path:
            paths.add(self.path)
        return paths

    def copy_diagnostics(self):
        import platform
        text = (f"WriteWatch {__version__}\nOS: {platform.system()} {platform.release()}\n"
                f"Architecture: {platform.machine()}\nHistory schema: 2\n"
                f"Data folder: {self.store.path.parent}\nCache folder: {self.storage.cache}\nUpdate logs: {self.storage.logs}")
        QApplication.clipboard().setText(text)

    def delete_all_data(self):
        if not self.data_ready():
            return
        choice = QMessageBox.question(self, "Delete all app data?", "Permanently delete history, settings, recent files, migration backups, update downloads and logs, then quit? Documents and exported backups are kept. This cannot be undone.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if choice != QMessageBox.StandardButton.Yes:
            return
        from .data import delete_owned_data
        self.timer.stop()
        if self.updates:
            self.updates.timer.stop()
            self.updates.automatic.setChecked(False)
        protected = self.protected_documents()
        # Flush pending settings before unlinking. Do not clear through a file
        # that may have been redirected since startup.
        for item in (self.preferences, self.recent_settings, self.metric_settings, self.updates.settings if self.updates else None):
            if item is not None:
                item.sync()
        self.store.close()
        try:
            if self.storage.legacy:
                delete_owned_data(self.storage.legacy, protected)
            delete_owned_data(self.store.path.parent, protected)
            from .storage import clear_artifacts
            clear_artifacts(self.storage.cache, protected=protected)
            clear_artifacts(self.storage.logs, logs=True, protected=protected)
        except OSError:
            QMessageBox.warning(self, "Some app data remains", "Some files could not be deleted. WriteWatch will quit. Remove remaining app files from the data folder manually.")
        self.close()
        QApplication.instance().quit()

    def show_about(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("About WriteWatch")
        dialog.resize(640, 540)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(label(f"WriteWatch {__version__}", "section"))
        layout.addWidget(label("Made by Joseph Luker", "muted"))
        sections = QToolBox()
        for page, title in zip(self.about_pages, ("Formats", "Privacy")):
            sections.addItem(page, title)
        layout.addWidget(sections)
        layout.addWidget(button("Copy diagnostic info", self.copy_diagnostics))
        layout.addWidget(button("Report an issue", self.report_issue))
        layout.addWidget(button("Close", dialog.accept))
        dialog.exec()
        for page in self.about_pages:
            page.setParent(self)
            page.hide()
        dialog.deleteLater()

    def report_issue(self):
        """Opens the public issue chooser in the browser; WriteWatch sends nothing itself."""
        QDesktopServices.openUrl(QUrl(ISSUES_URL))

    def change_appearance(self, *_):
        choice, ambient = self.theme_choice.currentText(), self.ambient_choice.isChecked()
        if self.preferences:
            self.preferences.setValue("theme", choice)
            self.preferences.setValue("ambient", ambient)
        apply_theme(choice, ambient)
        self.centralWidget().update()
        self.menu_button.setIcon(nav_icon(5))
        if hasattr(self, "history_action"):
            self.history_action.setIcon(nav_icon(1))
            self.settings_action.setIcon(nav_icon(4))

    def build_session(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 20, 0, 0)
        layout.setSpacing(16)
        # FOCAL: Open file before a session; timer during an active session.
        self.setup_panel = QFrame()
        self.setup_panel.setObjectName("panel")
        setup = QVBoxLayout(self.setup_panel)
        setup.setContentsMargins(24, 24, 24, 24)
        setup.setSpacing(16)
        setup.addWidget(label("New session", "title"))
        setup.addWidget(label("Writing file", "eyebrow"))
        row = QHBoxLayout()
        self.choose = button("Open file…", self.pick, True)
        row.addWidget(self.choose)
        self.file_status = label("No document selected", "muted")
        self.file_status.setWordWrap(True)
        row.addWidget(self.file_status, 1)
        setup.addLayout(row)
        self.goal_mode = "Writing"
        self.mode_goals = {}
        self.mode = SegmentedChoice(["Writing", "Revision"])
        self.mode.setAccessibleName("Session type")
        self.mode.currentTextChanged.connect(self.mode_changed)
        layout.addWidget(self.mode)
        self.goal_dialog = QDialog(self)
        self.goal_dialog.setWindowTitle("Goal settings")
        self.goal_dialog.resize(440, 240)
        goal_settings = QVBoxLayout(self.goal_dialog)
        goal_settings.setContentsMargins(24, 24, 24, 24)
        goal_settings.setSpacing(16)
        goal_settings.addWidget(label("Session goal", "section"))
        self.goal = QSpinBox()
        self.goal.setRange(1, 100000)
        self.goal.setValue(500)
        self.goal.setSuffix(" net words")
        self.goal.setAccessibleName("Session goal")
        self.goal.setMaximumWidth(200)
        self.skip_goal = GoalChoice()
        self.skip_goal.toggled.connect(lambda _: self.update_view())
        goal_settings.addWidget(self.skip_goal)
        self.goal_unit = SegmentedChoice(["Words", "Pages", "Minutes"])
        self.goal_unit.setAccessibleName("Goal unit")
        goal_settings.addWidget(self.goal_unit)
        self.page_method = SegmentedChoice(["Enter pages", "Estimate"])
        self.page_method.setAccessibleName("Page measurement")
        goal_settings.addWidget(self.page_method)
        self.page_rate = QSpinBox()
        self.page_rate.setRange(1, 2000)
        self.page_rate.setValue(250)
        self.page_rate.setSuffix(" words per page")
        self.page_rate.setAccessibleName("Words per estimated page")
        goal_settings.addWidget(self.page_rate)
        self.page_hint = label("Estimates use word count, not editor pagination.", "muted")
        self.page_hint.setWordWrap(True)
        goal_settings.addWidget(self.page_hint)
        self.goal_row = QWidget()
        goal_layout = QHBoxLayout(self.goal_row)
        goal_layout.setContentsMargins(0, 0, 0, 0)
        goal_layout.addWidget(label("Target", "muted"))
        goal_layout.addWidget(self.goal)
        goal_layout.addStretch()
        goal_settings.addWidget(self.goal_row)
        dialog_actions = QHBoxLayout()
        dialog_actions.addStretch()
        dialog_actions.addWidget(button("Cancel", self.goal_dialog.reject))
        dialog_actions.addWidget(button("Save goal", self.goal_dialog.accept, True))
        goal_settings.addLayout(dialog_actions)
        setup.addSpacing(8)
        actions = QHBoxLayout()
        self.goal_settings_button = button("Goal settings", self.edit_goal)
        # Goal settings has one home, below the session panel.
        actions.addStretch()
        self.start = button("Start session", self.begin, True)
        self.start.hide()  # Kept as an internal entry point; selecting a file starts tracking.
        setup.addLayout(actions)
        layout.addWidget(self.setup_panel)
        panel = QFrame()
        self.active_panel = panel
        panel.setObjectName("panel")
        body = QVBoxLayout(panel)
        body.setContentsMargins(24, 24, 24, 24)
        self.state_label = label("Ready", "eyebrow")
        body.addWidget(self.state_label)
        self.time_label = label("00:00", "timer")
        body.addWidget(self.time_label)
        row = QHBoxLayout()
        self.words = label("+0", "number")
        self.percent = label("0%", "number")
        self.goal_caption = label("Goal", "muted")
        self.words_caption = label("Net words", "muted")
        for number, title in [(self.words, "Net words"), (self.percent, "Goal")]:
            col = QVBoxLayout()
            col.addWidget(number)
            col.addWidget(self.goal_caption if number is self.percent else self.words_caption)
            row.addLayout(col)
        body.addLayout(row)
        body.addSpacing(16)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        body.addWidget(self.progress)
        self.pages_row = QWidget()
        pages_layout = QHBoxLayout(self.pages_row)
        pages_layout.setContentsMargins(0, 0, 0, 0)
        pages_layout.addWidget(label("Pages completed"))
        self.pages_done = QDoubleSpinBox()
        self.pages_done.setRange(0, 100000)
        self.pages_done.setDecimals(1)
        self.pages_done.setSingleStep(0.5)
        self.pages_done.setAccessibleName("Pages completed, self-reported")
        self.pages_done.valueChanged.connect(self.record_pages)
        pages_layout.addWidget(self.pages_done)
        body.addWidget(self.pages_row)
        self.revision_counts = label("", "muted")
        self.revision_counts.setWordWrap(True)
        self.revision_counts.setToolTip("Cumulative word additions and removals between observed saves. Moving words and punctuation-only edits are not counted.")
        body.addWidget(self.revision_counts)
        self.extra_metrics = label("", "muted")
        self.extra_metrics.setWordWrap(True)
        body.addWidget(self.extra_metrics)
        layout.addWidget(panel)
        self.message = label("Save in your editor to update progress.", "muted")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        row = QHBoxLayout()
        self.pause_button = button("Pause", self.pause_resume)
        self.done = button("Finish session", self.finish)
        row.addWidget(self.goal_settings_button)
        row.addStretch()
        row.addWidget(self.pause_button)
        row.addWidget(self.done)
        layout.addLayout(row)
        layout.addStretch()
        self.goal_unit.currentTextChanged.connect(self.goal_unit_changed)
        self.page_method.currentTextChanged.connect(lambda _: self.update_view())
        self.add_scroll_tab(page, "Session")

    def selected_goal_unit(self):
        if self.goal_unit.currentText() == "Pages":
            return "estimated_pages" if self.page_method.currentText() == "Estimate" else "pages"
        return self.goal_unit.currentText().lower()

    def goal_unit_changed(self, unit):
        self.goal.setMaximum(1440 if unit == "Minutes" else 100000)
        self.goal.setSuffix({"Words": " net words", "Pages": " pages", "Minutes": " minutes"}[unit])
        self.goal.setValue({"Words": 500, "Pages": 5, "Minutes": 30}[unit])
        self.update_view()

    def apply_goal(self):
        if self.tracker:
            session = self.tracker.session
            session.goal = 0 if self.skip_goal.isChecked() else self.goal.value()
            session.goal_unit = self.selected_goal_unit()
            session.words_per_page = self.page_rate.value()
            self.persist()

    def record_pages(self, value):
        if self.tracker:
            self.tracker.session.pages = value
            self.persist()
            self.update_view()

    def edit_goal(self):
        previous = (self.skip_goal.isChecked(), self.goal.value(), self.goal_unit.currentText(),
                    self.page_method.currentText(), self.page_rate.value())
        if self.goal_dialog.exec() != QDialog.DialogCode.Accepted:
            self.skip_goal.setChecked(previous[0])
            self.goal_unit.setCurrentText(previous[2])
            self.goal.setValue(previous[1])
            self.page_method.setCurrentText(previous[3])
            self.page_rate.setValue(previous[4])
        else:
            self.apply_goal()
        self.update_view()

    def build_history(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 20, 0, 0)
        layout.setSpacing(16)
         # FOCAL: session history; goal details live in the review dialog.
        summary_row = QHBoxLayout()
        self.totals = label("", "muted")
        self.totals.setWordWrap(True)
        summary_row.addWidget(self.totals, 1)
        self.recap_button = button("Weekly recap", self.show_recap)
        summary_row.addWidget(self.recap_button)
        layout.addLayout(summary_row)
        filters = QHBoxLayout()
        self.history_period = QComboBox()
        self.history_period.addItems(["All time", "Last 7 days", "Last 30 days"])
        self.history_period.setAccessibleName("History date range")
        self.history_mode = QComboBox()
        self.history_mode.addItems(["All sessions", "Writing", "Revision"])
        self.history_mode.setAccessibleName("History session type")
        for control in (self.history_period, self.history_mode):
            control.currentTextChanged.connect(self.refresh_history)
            filters.addWidget(control)
        filters.addStretch()
        layout.addLayout(filters)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Started", "Session", "Time", "Net words", "Goal", "Result"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setShowGrid(False)
        self.table.setColumnHidden(4, True)
        self.table.setColumnHidden(5, True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self.share_selected)
        layout.addWidget(self.table)
        self.empty = label("No sessions yet", "muted")
        layout.addWidget(self.empty)
        row = QHBoxLayout()
        self.review_button = button("Review session", self.share_selected, True)
        row.addWidget(self.review_button)
        self.delete_session_button = button("Delete session…", self.delete_selected_session)
        self.delete_session_button.setObjectName("destructive")
        row.addWidget(self.delete_session_button)
        self.table.itemSelectionChanged.connect(self.history_selection_changed)
        row.addStretch()
        delete = button("Delete all history…", self.clear_history)
        delete.setObjectName("destructive")
        row.addWidget(delete)
        layout.addLayout(row)
        self.tabs.addTab(page, "History")

    def help_section(self, layout, title, detail):
        heading = QToolButton()
        heading.setText(title)
        heading.setCheckable(True)
        heading.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        heading.setArrowType(Qt.ArrowType.RightArrow)
        text = label(detail, "muted")
        text.setWordWrap(True)
        text.hide()
        def expand(checked):
            text.setVisible(checked)
            heading.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
        heading.toggled.connect(expand)
        layout.addWidget(heading)
        layout.addWidget(text)

    def build_formats(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 20, 12, 12)
        layout.setSpacing(16)
        layout.addWidget(label("Supported formats", "title"))
        for title, detail in [
            ("Screenplays", "Fade In (.fadein, .osf), Final Draft (.fdx), and Fountain (.fountain). WriterDuet, WriterSolo and other screenplay apps can supply a local FDX or Fountain export."),
            ("Documents", "Word, LibreOffice, OpenOffice, ONLYOFFICE and WPS through .docx, .odt, .fodt or .rtf. AbiWord through .abw and .zabw. Track the format your editor actually saves."),
            ("Notes & prose", "Obsidian, Typora, MarkText, Zettlr, iA Writer and other Markdown editors through .md, .markdown or .mdown. Plain-text editors through .txt or .text. UTF-8 and BOM-marked UTF-16 are supported."),
            ("Exports & publishing", "HTML (.html, .htm, .xhtml), EPUB (.epub) and selectable-text PDF (.pdf). EPUB editors can be watched directly. PDFs include extracted headers, footers and page numbers; scanned PDFs need OCR elsewhere."),
            ("Cloud apps and project formats", "Google Docs, Notion, Scrivener, Ulysses, Pages and browser-based editors need an export to a supported local format. WriteWatch cannot see cloud-only edits, .gdoc shortcuts or proprietary project contents. Re-export to the same selected path to update progress."),
            ("What gets counted", "DOCX body text (including tables and inserted revisions), excluding deleted revisions and separate comments/headers/footers. ODT excludes annotations, tracked-change history and footnotes. Markdown excludes front matter, comments and link destinations; code text counts. Fountain excludes title metadata, notes, boneyards, section headings and synopses. EPUB counts linear text chapters. RTF counts extracted text. HTML strips markup, scripts and styles but does not interpret CSS visibility."),
        ]:
            self.help_section(layout, title, detail)
        layout.addStretch()
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Formats")

    def build_privacy(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 20, 0, 0)
        layout.setSpacing(20)
        layout.addWidget(label("Privacy", "section"))
        for title, text in [
            ("Private by design", "No accounts, analytics, uploads, keyboard recording or automatic posts. The selected document is opened read-only on this computer."),
            ("Optional updates", "Automatic updates contact GitHub for release metadata and app downloads. GitHub receives normal connection information such as your IP address. No document or session data is sent. Turn automatic checks off in Updates."),
            ("Numbers, not drafts", "History stores session statistics, goal units and page measurements, never document text or file paths. Recent file paths are stored separately on this device; turn them off or clear them in Settings."),
            ("Revision metrics", "Added and removed words compare word occurrences between observed saves. Equal-length replacements count; word moves and punctuation-only edits do not. Repeated edits and saved undos count again. Paused edits are excluded. These totals describe changes, not editing quality."),
            ("An honest measure", "Net words compare saved word counts. Equal-length rewrites do not increase the number. Counting rules vary by format; see Formats & apps. Counts can differ from your editor. Cloud-only documents need a refreshed local export."),
            ("You control the clock", "Opening a file starts session time; Pause and Finish control it. It does not detect typing or focus. Edits saved while paused are excluded when you resume. A long system suspension pauses the timer. Save before pausing or finishing."),
            ("Share on your terms", "Copy sends only the displayed summary to your system clipboard. Save image exports the metrics shown on the card. Your clipboard manager or clipboard sync may retain copied summaries."),
        ]:
            self.help_section(layout, title, text)
        layout.addStretch()
        self.add_scroll_tab(page, "Privacy")

    def mode_changed(self, mode):
        # Keep each mode's choices when switching, including during tracking.
        self.mode_goals[self.goal_mode] = (
            self.skip_goal.isChecked(), self.goal_unit.currentText(), self.goal.value(),
            self.page_method.currentText(), self.page_rate.value())
        skipped, unit, target, method, rate = self.mode_goals.get(mode, (
            self.skip_goal.isChecked(), "Minutes" if mode == "Revision" else "Words",
            30 if mode == "Revision" else 500, "Enter pages", 250))
        self.goal_mode = mode
        self.skip_goal.setChecked(skipped)
        self.goal_unit.setCurrentText(unit)
        self.goal.setValue(target)
        self.page_method.setCurrentText(method)
        self.page_rate.setValue(rate)
        if self.tracker:
            self.tracker.session.mode = mode
            self.apply_goal()
        self.update_view()

    def clear_recents(self):
        self.recent_settings.remove("files")
        self.recent_settings.sync()

    def set_remember_files(self, enabled):
        self.recent_settings.setValue("remember", enabled)
        if not enabled:
            self.clear_recents()

    def recent_files(self):
        files = self.recent_settings.value("files", [])
        if isinstance(files, str):
            files = [files]
        return [str(p) for p in files][:10] if isinstance(files, list) else []

    def open_path(self, path):
        if self.tracker:
            return
        self.path = Path(path)
        self.watched_paths.add(self.path)
        self.begin()
        if self.tracker:
            self.file_status.setText(format_name(self.path) + " selected")
            if self.recent_settings.value("remember", True, type=bool):
                selected = str(self.path.absolute())
                self.recent_settings.setValue("files", [selected] + [p for p in self.recent_files() if p != selected][:9])
                self.recent_settings.sync()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open writing file", "", file_filter())
        if path:
            self.open_path(path)

    def pick(self):
        files = self.recent_files()
        if not files:
            self.browse()
            return
        menu = QMenu(self)
        for path in files:
            action = menu.addAction(Path(path).name.replace("&", "&&"))
            action.setToolTip(path)
            action.triggered.connect(lambda checked=False, p=path: self.open_path(p))
        menu.addSeparator()
        menu.addAction("Browse…", self.browse)
        menu.addAction("Clear recent files", self.clear_recents)
        menu.exec(self.choose.mapToGlobal(self.choose.rect().bottomLeft()))
        menu.deleteLater()

    def persist(self):
        if not self.tracker:
            return True
        try:
            self.store.save(self.tracker.session)
            return True
        except Exception:
            self.tracker.session.status = "paused"
            self.message.setText("History could not be saved. Session paused. Free disk space, then retry.")
            return False

    def begin(self):
        if not self.path or self.tracker:
            return
        try:
            self.tracker = Tracker(self.path, self.mode.currentText(), 0 if self.skip_goal.isChecked() else self.goal.value())
            self.tracker.session.goal_unit = self.selected_goal_unit()
            self.tracker.session.words_per_page = self.page_rate.value()
            self.pages_done.blockSignals(True)
            self.pages_done.setValue(0)
            self.pages_done.blockSignals(False)
            if self.persist():
                self.message.setText("Save in your editor to update progress.")
        except ScriptError as error:
            QMessageBox.warning(self, "Document unavailable", str(error))
        self.update_view()

    def poll(self):
        if not self.tracker:
            return
        self.tracker.tick()
        try:
            self.tracker.observe()
            if self.tracker.session.status == "running":
                self.message.setText("Save in your editor before finishing.")
            else:
                self.message.setText("Edits saved while paused are excluded.")
        except ScriptError as error:
            self.message.setText(str(error) + " Timer continues; last good count retained.")
        self.persist()
        self.update_view()

    def pause_resume(self):
        if not self.tracker:
            return
        try:
            if self.tracker.session.status == "paused":
                self.tracker.resume()
            else:
                self.tracker.pause()
            self.persist()
        except ScriptError as error:
            QMessageBox.warning(self, "Save and retry", str(error))
        self.update_view()

    def finish(self):
        if not self.tracker:
            return
        try:
            session = self.tracker.finish()
            if not self.persist():
                self.update_view()
                return
        except ScriptError:
            choice = QMessageBox.question(
                self, "Final save unavailable",
                "Could not read the final save. Finish using the last recorded counts?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if choice != QMessageBox.StandardButton.Yes:
                return
            session = self.tracker.session
            session.status = "done"
            if not self.persist():
                self.update_view()
                return
        self.tracker.discard_snapshot()
        self.tracker = None
        self.refresh_history()
        self.update_view()
        self.message.setText("Session saved")
        ShareDialog(session, self).exec()

    def update_view(self):
        active = self.tracker is not None
        self.setup_panel.setVisible(not active)
        self.active_panel.setVisible(active)
        self.goal_row.setVisible(not self.skip_goal.isChecked())
        self.goal_unit.setVisible(not self.skip_goal.isChecked())
        page_goal = not self.skip_goal.isChecked() and self.goal_unit.currentText() == "Pages"
        estimate = page_goal and self.page_method.currentText() == "Estimate"
        self.page_method.setVisible(page_goal)
        self.page_rate.setVisible(estimate)
        self.page_hint.setVisible(estimate)
        target = f"{self.goal.value():,} {self.goal_unit.currentText().lower()}"
        self.goal_settings_button.setText("Goal settings" if active or self.skip_goal.isChecked() else f"Goal settings · {target}")
        self.goal_settings_button.setToolTip("No goal" if self.skip_goal.isChecked() else target)
        for widget in (self.choose,):
            widget.setEnabled(not active)
        self.goal.setEnabled(not self.skip_goal.isChecked())
        self.start.setEnabled(not active and self.path is not None)
        self.start.setVisible(False)
        self.done.setVisible(active)
        self.done.setObjectName("primary")
        self.done.style().unpolish(self.done)
        self.done.style().polish(self.done)
        self.pause_button.setVisible(active)
        self.pause_button.setEnabled(active)
        self.done.setEnabled(active)
        session = self.tracker.session if active else None
        self.pages_row.setVisible(active and session.unit == "pages")
        self.revision_counts.setVisible(active and session.mode == "Revision")
        if active:
            self.revision_counts.setText(f"{session.added:,} words added · {session.removed:,} words removed")
        paused = active and session.status == "paused"
        self.pause_button.setText("Resume" if paused else "Pause")
        self.state_label.setText("Paused" if paused else "Running" if active else "Ready")
        seconds = int(session.seconds) if active else 0
        minutes, seconds = divmod(seconds, 60)
        self.time_label.setText(f"{minutes:02d}:{seconds:02d}")
        estimated = active and session.unit == "estimated_pages"
        self.words.setText(f"{session.page_count:,.1f}" if estimated else f"{session.net if active else 0:+,}")
        self.words_caption.setText("Estimated pages" if estimated else "Net words")
        percent = round(session.progress * 100) if active else 0
        has_goal = bool(session.goal) if active else not self.skip_goal.isChecked()
        self.percent.setText(f"{percent}%" if has_goal else "—")
        self.percent.setToolTip("No goal set" if not has_goal else "Progress toward this session's goal")
        self.goal_caption.setText(f"Goal · {session.goal_label}" if active and has_goal else "Goal")
        self.percent.setVisible(has_goal)
        self.goal_caption.setVisible(has_goal)
        self.progress.setVisible(has_goal)
        self.progress.setValue(percent)
        from .metrics import rows
        enabled = self.enabled_metrics(session.mode if active else self.mode.currentText())
        self.pages_row.setVisible(active and session.unit == 'pages' and ('pages' in enabled or 'goal' in enabled))
        self.time_label.setVisible('time' in enabled)
        self.words.setVisible(('pages' if estimated else 'net') in enabled)
        self.words_caption.setVisible(('pages' if estimated else 'net') in enabled)
        for widget in (self.percent, self.goal_caption, self.progress):
            widget.setVisible(has_goal and 'goal' in enabled)
        self.revision_counts.hide()
        if active:
            extra = [(title, value) for key, title, value in rows(session, enabled) if key not in ('time', 'goal', 'pages' if estimated else 'net')]
            self.extra_metrics.setText('\n'.join(f'{title}: {value}' for title, value in extra))
            self.extra_metrics.setVisible(bool(extra))
        else:
            self.extra_metrics.hide()


    def refresh_history(self, *_):
        all_sessions = self.store.history()
        today = datetime.now().date()
        period = self.history_period.currentText()
        days_back = 7 if period == "Last 7 days" else 30 if period == "Last 30 days" else None
        mode = self.history_mode.currentText()
        self.history = [s for s in all_sessions
                        if (mode == "All sessions" or s.mode == mode)
                        and (days_back is None or today - timedelta(days=days_back - 1)
                             <= datetime.fromisoformat(s.started).astimezone().date() <= today)]
        self.table.setColumnHidden(2, not any('time' in self.enabled_metrics(mode) for mode in ('Writing', 'Revision')))
        self.table.setColumnHidden(3, not any('net' in self.enabled_metrics(mode) for mode in ('Writing', 'Revision')))
        self.table.setRowCount(len(self.history))
        for row, session in enumerate(self.history):
            date = datetime.fromisoformat(session.started).astimezone().strftime("%Y-%m-%d %H:%M")
            minutes, seconds = divmod(int(session.seconds), 60)
            values = [date, session.mode + (" (interrupted)" if session.status == "interrupted" else ""),
                      f"{minutes}m {seconds:02d}s", f"{session.net:+,}", session.goal_label, session.goal_result]
            enabled = self.enabled_metrics(session.mode)
            for col, key in ((2, "time"), (3, "net"), (4, "goal"), (5, "goal")):
                if key not in enabled:
                    values[col] = "—"
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col in (2, 3):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, col, item)
        self.empty.setText("No matching sessions" if all_sessions else "No sessions yet")
        self.empty.setVisible(not self.history)
        self.review_button.setEnabled(bool(self.history))
        # One definition of "week" everywhere: the 7 days ending today (#10).
        # Aggregate word/time totals are omitted when per-mode display
        # preferences differ or are disabled (recap.shown_metrics).
        from .recap import weekly, duration
        recap = weekly(all_sessions, datetime.now().date(), self.enabled_metrics)
        parts = [f'Last 7 days: {recap.sessions} session' + ('' if recap.sessions == 1 else 's')]
        if 'time' in recap.show:
            parts.append(duration(recap.seconds))
        if 'net' in recap.show:
            parts.append(f'{recap.net:+,} net words')
        self.totals.setText(' · '.join(parts) + f' | {recap.streak}-day streak')
        self.recap_button.setEnabled(bool(all_sessions))
        if self.history:
            self.table.selectRow(0)
        self.history_selection_changed()

    def history_selection_changed(self):
        selected = bool(self.table.selectionModel().selectedRows())
        self.review_button.setEnabled(selected)
        self.delete_session_button.setEnabled(selected)

    def delete_selected_session(self):
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            return
        row = selected[0].row()
        if not 0 <= row < len(self.history):
            return
        session = self.history[row]
        date = datetime.fromisoformat(session.started).astimezone().strftime("%B %d, %Y at %I:%M %p")
        choice = QMessageBox.question(
            self.history_dialog, "Delete this session?",
            f"Delete the {session.mode.lower()} session from {date}? Only this session's statistics will be removed. Your document is kept. This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if choice != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.delete_session(session.id)
        except Exception:
            QMessageBox.warning(self.history_dialog, "Session not deleted", "Could not delete this session. Check available disk space and try again.")
            return
        self.refresh_history()
        if self.history:
            self.table.selectRow(min(row, len(self.history) - 1))

    def weekly_recap(self):
        from .recap import weekly
        return weekly(self.store.history(), datetime.now().date(), self.enabled_metrics)

    def show_recap(self):
        RecapDialog(self.weekly_recap(), self.history_dialog).exec()

    def share_selected(self, *_):
        row = self.table.currentRow()
        if 0 <= row < len(self.history):
            ShareDialog(self.history[row], self, review=True).exec()

    def clear_history(self):
        if QMessageBox.question(self, "Delete history?", "Delete all completed and interrupted session statistics? This cannot be undone.") == QMessageBox.StandardButton.Yes:
            try:
                self.store.clear()
                self.refresh_history()
            except Exception:
                QMessageBox.warning(self, "History unavailable", "Could not update history. Check available disk space.")

    def closeEvent(self, event):
        if self.updates and not self.updates.allow_close():
            event.ignore()
            return
        if self.tracker:
            response = QMessageBox.question(self, "Session in progress", "Close and keep this as an interrupted session? Choose No to return and use Done to finish.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if response != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.tracker.tick()
            try:
                self.tracker.observe()
            except ScriptError:
                pass
            self.tracker.session.status = "interrupted"
            if not self.persist():
                event.ignore()
                return
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("WriteWatch")
    app.setOrganizationName("WriteWatch")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(icon())
    from .storage import locations, migrate, cleanup
    storage = locations(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    folder = storage.data
    locks = []
    try:
        folder.mkdir(parents=True, exist_ok=True)
        lock_folders = [folder]
        if storage.legacy and storage.legacy.is_dir():
            lock_folders.append(storage.legacy)
        for lock_folder in lock_folders:
            from .protection import writable_app_file
            writable_app_file(lock_folder / "writewatch.lock")
            lock = QLockFile(str(lock_folder / "writewatch.lock"))
            lock.setStaleLockTime(0)
            if not lock.tryLock(0):
                QMessageBox.information(None, "WriteWatch is open", "Close other WriteWatch versions before continuing.")
                return 0
            locks.append(lock)
        migrate(storage)
        store = Store(folder / "history.sqlite3")
    except ValueError as error:
        QMessageBox.critical(None, "History unavailable", str(error))
        return 1
    except Exception:
        QMessageBox.critical(None, "History unavailable", "WriteWatch could not open local history. Check disk space and folder permissions.")
        return 1
    try:
        window = Window(store, update_folder=folder, storage=storage)
    except ValueError as error:
        store.close()
        QMessageBox.critical(None, "Storage protection", str(error))
        return 1
    cleanup(storage, protected=window.protected_documents())
    retention = QTimer(window)
    def maintain_storage():
        panel = window.updates
        if panel and panel.worker and panel.worker.isRunning():
            return
        protected = [panel.pending[0]] if panel and panel.pending else []
        cleanup(storage, protected=[*protected, *window.protected_documents()])
    retention.timeout.connect(maintain_storage)
    retention.start(24 * 60 * 60 * 1000)
    window.show()
    result = app.exec()
    store.close()
    for lock in locks:
        lock.unlock()
    return result
