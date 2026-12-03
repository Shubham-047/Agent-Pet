"""The pet: a little orange robot that lives on your screen."""
import math
import os
import random
import threading
from datetime import date, datetime

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QMenu, QPushButton, QTextBrowser,
    QVBoxLayout, QWidget,
)

from . import config
from .summarizer import fmt_duration, summarize_day

ORANGE = QColor("#D97757")
ORANGE_DARK = QColor("#B5583A")
ORANGE_LIGHT = QColor("#F2A88B")
GRAY = QColor("#A8A29E")
GRAY_DARK = QColor("#78716C")
INK = QColor("#2B1B14")
GLOW = QColor("#FFD166")

U = 5                     # size of one robot "pixel"
WIN_W, WIN_H = 24 * U, 30 * U
OX, OY = 2 * U, 7 * U     # where the robot's (0, 0) sits inside the window


def _screen_rect():
    return QGuiApplication.primaryScreen().availableGeometry()


class Bubble(QWidget):
    """Speech bubble that floats above the pet."""

    def __init__(self):
        super().__init__(
            None,
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setMaximumWidth(240)
        self.label.setStyleSheet(
            "QLabel { background: #FFF8F3; color: #2B1B14; border: 2px solid #D97757;"
            " border-radius: 10px; padding: 8px 10px; font-size: 12px; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def say(self, text: str, anchor: QWidget, ms: int = 4000):
        self.label.setText(text)
        self.adjustSize()
        self.follow(anchor)
        self.show()
        self.raise_()
        self._hide_timer.start(ms)

    def follow(self, anchor: QWidget):
        g = anchor.frameGeometry()
        screen = _screen_rect()
        x = g.center().x() - self.width() // 2
        y = g.top() + OY // 2 - self.height()
        x = max(screen.left(), min(x, screen.right() - self.width()))
        y = max(screen.top(), y)
        self.move(x, y)


class SummaryDialog(QDialog):
    def __init__(self, markdown: str):
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.WindowCloseButtonHint)
        self.setWindowTitle("Agent Pet – Your day")
        self.resize(580, 660)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setStyleSheet("QTextBrowser { font-size: 13px; padding: 10px; }")
        browser.setMarkdown(markdown)
        close = QPushButton("Thanks, robot!")
        close.clicked.connect(self.close)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(browser)
        layout.addLayout(buttons)


class PetWindow(QWidget):
    summary_ready = Signal(str)
    summary_failed = Signal(str)

    def __init__(self, storage, tracker):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(WIN_W, WIN_H)
        self.setWindowTitle("Agent Pet")

        self.storage = storage
        self.tracker = tracker
        self.bubble = Bubble()
        self.summary_dialog = None

        self.frame = 0
        self.blink = 0
        self.wave = 0
        self.facing = 0
        self.walk_target = None
        self.thinking = False
        self._was_idle = False
        self._drag_offset = None
        self._press_pos = None
        self._moved = False
        self._started = datetime.now()
        self._auto_summary_day = None

        self.summary_ready.connect(self._show_summary)
        self.summary_failed.connect(self._summary_error)

        screen = _screen_rect()
        self.move(screen.right() - WIN_W - 40, screen.bottom() - WIN_H)

        self._anim = QTimer(self)
        self._anim.timeout.connect(self._animate)
        self._anim.start(100)
        self._brain = QTimer(self)
        self._brain.timeout.connect(self._check_state)
        self._brain.start(1000)

        QTimer.singleShot(800, lambda: self.say("Hi! I'll keep an eye on your day.\nRight-click me for options."))

    # ---------- talking ----------
    def say(self, text: str, ms: int = 4000):
        self.bubble.say(text, self, ms)

    @property
    def state(self) -> str:
        if self.thinking:
            return "thinking"
        if self.tracker.paused:
            return "paused"
        if self.tracker.is_idle:
            return "sleep"
        return "awake"

    # ---------- animation ----------
    def _animate(self):
        self.frame += 1
        if self.blink:
            self.blink -= 1
        elif random.random() < 0.025:
            self.blink = 2
        if self.wave:
            self.wave -= 1

        if self.state == "awake" and self._drag_offset is None:
            if self.walk_target is None and random.random() < 0.004:
                screen = _screen_rect()
                target = self.x() + random.choice([-1, 1]) * random.randint(40, 140)
                self.walk_target = max(screen.left(), min(target, screen.right() - WIN_W))
            if self.walk_target is not None:
                step = 3 if self.walk_target > self.x() else -3
                if abs(self.walk_target - self.x()) <= 3:
                    self.move(self.walk_target, self.y())
                    self.walk_target = None
                    self.facing = 0
                else:
                    self.facing = 1 if step > 0 else -1
                    self.move(self.x() + step, self.y())
        else:
            self.walk_target = None
            self.facing = 0

        if self.bubble.isVisible():
            self.bubble.follow(self)
        self.update()

    def _check_state(self):
        idle = self.tracker.is_idle
        if self._was_idle and not idle and not self.tracker.paused:
            self.say("Welcome back! 👋")
        self._was_idle = idle

        # Automatic end-of-day summary at SUMMARY_TIME (only if the pet was running before then).
        if config.SUMMARY_TIME and not self.thinking:
            try:
                hh, mm = map(int, config.SUMMARY_TIME.split(":"))
            except ValueError:
                return
            now = datetime.now()
            target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if now >= target > self._started and self._auto_summary_day != date.today():
                self._auto_summary_day = date.today()
                self.generate_summary()

    # ---------- drawing ----------
    def paintEvent(self, _event):
        p = QPainter(self)
        state = self.state
        walking = self.walk_target is not None
        speed = 3 if state == "sleep" else 6
        bob = round(math.sin(self.frame / speed) * (1.5 if state != "paused" else 0))

        main, dark, light = (GRAY, GRAY_DARK, QColor("#D6D3D1")) if state == "paused" else (ORANGE, ORANGE_DARK, ORANGE_LIGHT)

        def r(x, y, w, h, color):
            p.fillRect(QRectF(OX + x * U, OY + y * U + bob, w * U, h * U), color)

        # antenna
        r(9.5, 1, 1, 2, dark)
        glow = state == "thinking" and (self.frame // 3) % 2 == 0
        r(8.5, -0.5, 3, 2, GLOW if glow else light)
        # head, ears, shine
        r(3, 3, 14, 9, main)
        r(4, 4, 2, 1, light)
        r(1.5, 6, 1.5, 3, dark)
        r(17, 6, 1.5, 3, dark)
        # eyes
        dx = self.facing * 0.6
        dy = -0.8 if state == "thinking" else 0
        for ex in (6, 12):
            if state in ("sleep", "paused") or self.blink:
                r(ex + dx, 7.5, 2, 0.6, INK)
            else:
                r(ex + dx, 6.3 + dy, 2, 2.5, INK)
                r(ex + dx + 1.2, 6.5 + dy, 0.6, 0.6, QColor("white"))
        # mouth
        if state == "sleep":
            r(9.5, 9.6, 1, 1, dark)
        else:
            r(8, 9.8, 4, 0.7, dark)
        # neck, body, chest light
        r(8, 12, 4, 1, dark)
        r(5, 13, 10, 6, main)
        r(8, 14.5, 4, 2.5, dark)
        heartbeat = (self.frame // 8) % 2 == 0 and state != "paused"
        r(9.25, 15.25, 1.5, 1, light if heartbeat else main)
        # arms
        r(3, 13.5, 2, 4, dark)
        if self.wave:
            r(15, 10 + ((self.frame // 2) % 2) * 0.6, 2, 4, dark)
        else:
            r(15, 13.5, 2, 4, dark)
        # legs (lift alternately while walking)
        lift = (self.frame // 2) % 2 if walking else -1
        r(6, 19, 3, 3 - (0.8 if lift == 0 else 0), dark)
        r(11, 19, 3, 3 - (0.8 if lift == 1 else 0), dark)

        # little extras: zzz when sleeping, dots when thinking
        p.setPen(INK)
        if state == "sleep":
            font = QFont("Segoe UI", 9, QFont.Bold)
            p.setFont(font)
            t = (self.frame % 30) / 30
            p.drawText(QPoint(OX + int(16.5 * U), OY + int((2 - t * 2) * U)), "z")
            font.setPointSize(12)
            p.setFont(font)
            p.drawText(QPoint(OX + int(18.5 * U), OY + int((0 - t * 2) * U)), "Z")
        elif state == "thinking":
            p.setFont(QFont("Segoe UI", 14, QFont.Bold))
            p.drawText(QPoint(OX + 13 * U, OY + int(0.5 * U)), "." * (1 + (self.frame // 4) % 3))
        p.end()

    # ---------- mouse ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press_pos = e.globalPosition().toPoint()
            self._drag_offset = self._press_pos - self.frameGeometry().topLeft()
            self._moved = False
            self.walk_target = None

    def mouseMoveEvent(self, e):
        if self._drag_offset is not None and e.buttons() & Qt.LeftButton:
            pos = e.globalPosition().toPoint()
            if (pos - self._press_pos).manhattanLength() > 4:
                self._moved = True
            if self._moved:
                self.move(pos - self._drag_offset)
                if self.bubble.isVisible():
                    self.bubble.follow(self)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            if not self._moved:
                self._on_click()
            self._drag_offset = None

    def mouseDoubleClickEvent(self, _e):
        self.generate_summary()

    def contextMenuEvent(self, e):
        menu = QMenu(self)
        summary = QAction("📋  Today's summary", menu)
        summary.triggered.connect(self.generate_summary)
        pause = QAction("▶  Resume watching" if self.tracker.paused else "⏸  Pause watching", menu)
        pause.triggered.connect(self.toggle_pause)
        folder = QAction("📁  Open past summaries", menu)
        folder.triggered.connect(self.open_summaries)
        quit_ = QAction("👋  Quit", menu)
        quit_.triggered.connect(QApplication.quit)
        for a in (summary, pause, folder):
            menu.addAction(a)
        menu.addSeparator()
        menu.addAction(quit_)
        menu.exec(e.globalPos())

    def _on_click(self):
        self.wave = 12
        if self.tracker.paused:
            self.say("I'm on a break (paused).\nRight-click → Resume to wake me up.")
            return
        active = fmt_duration(self.storage.active_seconds(date.today()))
        self.say(f"You've been active for {active} today.\nDouble-click me for your summary!")

    # ---------- actions ----------
    def toggle_pause(self):
        self.tracker.paused = not self.tracker.paused
        self.say("Okay, eyes closed. Not watching. 🙈" if self.tracker.paused else "Back on duty! 👀")

    def open_summaries(self):
        config.SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(config.SUMMARY_DIR)

    def generate_summary(self):
        if self.thinking:
            return
        self.thinking = True
        self.say("Let me think about your day…", 60000)

        def job():
            try:
                self.summary_ready.emit(summarize_day(self.storage))
            except Exception as exc:
                self.summary_failed.emit(str(exc))

        threading.Thread(target=job, daemon=True).start()

    def _show_summary(self, text: str):
        self.thinking = False
        self.wave = 15
        self.say("Here's your day! ✨")
        self.summary_dialog = SummaryDialog(text)
        self.summary_dialog.show()
        self.summary_dialog.raise_()
        self.summary_dialog.activateWindow()

    def _summary_error(self, message: str):
        self.thinking = False
        self.say(f"Oops, I couldn't make the summary:\n{message[:200]}", 10000)
