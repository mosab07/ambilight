import os
import sys
import time

import numpy as np
from PySide6.QtCore import (
    QEvent, QPoint, QPointF, QPropertyAnimation, QRectF, QTimer, QUrl, Qt, Signal,
)
from PySide6.QtGui import (
    QColor, QCursor, QFont, QIcon, QImage, QKeySequence, QLinearGradient, QPainter,
    QPainterPath, QPen, QPixmap, QPolygonF,
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QPushButton, QSlider, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from colors import (
    _zone_averages, _zone_highlights, boost_saturation, find_content_bounds, gamma_lift, smooth,
)
from led_config import (
    COLOR_ORDER, DEVICE_IP, EDGE_FRACTION, LED_COUNTS, NUM_LEDS, SAMPLE_H, SAMPLE_INTERVAL,
    SAMPLE_W,
)
from wled import WLEDClient

SEEK_DEBOUNCE_MS = 120    # wait this long after the last skip before seeking
SEEK_SETTLE_MS = 400      # fallback: resume playback this long after a seek if no position arrives
SEEK_TOLERANCE_MS = 500   # position counts as "arrived" when it's this close to the target
CONTROLS_HIDE_MS = 3000   # controls fade out after 3 seconds with no input
CURSOR_POLL_MS = 100      # how often we check whether the mouse moved
FADE_MS = 300
SKIP_MS = 10000
VOLUME_STEP = 5           # up/down arrows change volume by this much
VOLUME_TOAST_MS = 1500    # how long the volume label stays on screen
PILL_RADIUS = 22          # corner radius of the glass bar
SMOOTH_FAST = 0.6         # responsiveness on scene cuts
SMOOTH_SLOW = 0.25        # steadiness during still scenes
SCENE_CUT_THRESHOLD = 40  # average channel change that counts as a cut
HIGHLIGHT_WEIGHT = 0.4    # how much the bright-pixel sample counts vs the average
DOWNLOADS = os.path.expanduser("~/Downloads")
VIDEO_FILTER = "Video files (*.mp4 *.mov *.m4v *.mkv *.avi *.webm)"

STYLE = """
QWidget { background: #0b0b0c; color: #e8e8e8; }
QLabel { background: transparent; }
QPushButton#primary {
    background: #f2f2f2; color: #111; border: none; border-radius: 10px;
    padding: 10px 24px; font-size: 15px; font-weight: 600;
}
QPushButton#primary:hover { background: #ffffff; }
QLabel#title { font-size: 26px; font-weight: 600; }
QLabel#subtitle { color: #8a8a8a; font-size: 14px; }
QFrame#pill { background: transparent; border: none; }
QSlider { background: transparent; }
QSlider::groove:horizontal { height: 4px; background: rgba(255, 255, 255, 60); border-radius: 2px; }
QSlider::sub-page:horizontal { background: #ffffff; border-radius: 2px; }
QSlider::handle:horizontal {
    background: #ffffff; width: 10px; height: 10px; margin: -3px 0; border-radius: 5px;
}
QToolButton#round { background: transparent; border: none; border-radius: 10px; }
QToolButton#round:hover { background: rgba(255, 255, 255, 28); }
QToolButton#round:pressed { background: rgba(255, 255, 255, 50); }
QToolButton#led {
    background: transparent; border: 1px solid rgba(255, 255, 255, 60); border-radius: 8px;
    color: rgba(255, 255, 255, 200); font-size: 10px; font-weight: 600; padding: 2px 6px;
}
QToolButton#led:hover { background: rgba(255, 255, 255, 28); }
QToolButton#led:checked { background: rgba(255, 255, 255, 220); color: #111; border: none; }
QLabel#time { color: rgba(255, 255, 255, 190); font-size: 11px; background: transparent; }
QLabel#toast {
    color: #ffffff; font-size: 13px; font-weight: 600;
    background: rgba(40, 40, 44, 190); border: 1px solid rgba(255, 255, 255, 30);
    border-radius: 10px; padding: 6px 12px;
}
"""


def format_time(ms):
    seconds = max(0, ms) // 1000
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def make_icon(kind, color="#f5f5f5"):
    """Draw a crisp icon with QPainter, so it doesn't depend on emoji fonts."""
    s = 96
    pm = QPixmap(s, s)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))

    def poly(points):
        p.drawPolygon(QPolygonF([QPointF(x * s, y * s) for x, y in points]))

    if kind == "play":
        poly([(0.34, 0.24), (0.34, 0.76), (0.78, 0.5)])
    elif kind == "pause":
        p.drawRoundedRect(QRectF(0.30 * s, 0.24 * s, 0.14 * s, 0.52 * s), 3, 3)
        p.drawRoundedRect(QRectF(0.56 * s, 0.24 * s, 0.14 * s, 0.52 * s), 3, 3)
    elif kind == "forward":
        poly([(0.10, 0.28), (0.10, 0.72), (0.46, 0.5)])
        poly([(0.46, 0.28), (0.46, 0.72), (0.82, 0.5)])
    elif kind == "back":
        poly([(0.90, 0.28), (0.90, 0.72), (0.54, 0.5)])
        poly([(0.54, 0.28), (0.54, 0.72), (0.18, 0.5)])
    elif kind == "folder":
        p.drawRoundedRect(QRectF(0.14 * s, 0.30 * s, 0.72 * s, 0.48 * s), 6, 6)
        p.drawRoundedRect(QRectF(0.14 * s, 0.22 * s, 0.30 * s, 0.14 * s), 4, 4)
    elif kind == "volume":
        poly([(0.16, 0.40), (0.30, 0.40), (0.50, 0.24), (0.50, 0.76), (0.30, 0.60), (0.16, 0.60)])

    p.end()
    return QIcon(pm)


def mix_samples(average, highlight):
    """Blend the average color with the bright-pixel color for one LED."""
    keep = 1 - HIGHLIGHT_WEIGHT
    return tuple(int(keep * a + HIGHLIGHT_WEIGHT * h) for a, h in zip(average, highlight))


def edge_zones(region, num_zones, axis):
    """Average and highlight samples for one side, blended per LED."""
    avg = _zone_averages(region, num_zones, axis)
    hi = _zone_highlights(region, num_zones, axis)
    return [mix_samples(a, h) for a, h in zip(avg, hi)]


def led_colors_from_image(image):
    """Return one (r, g, b) per LED, in the same loop order as ring_rects()."""
    image = image.convertToFormat(QImage.Format.Format_BGR888)
    w, h = image.width(), image.height()
    bpl = image.bytesPerLine()
    # constBits() gives a memoryview in newer PySide6; read exactly the bytes we need
    buf = np.frombuffer(image.constBits(), dtype=np.uint8, count=bpl * h)
    arr = buf.reshape(h, bpl)[:, : w * 3].reshape(h, w, 3).copy()

    # Ignore letterbox and pillarbox black bars so they don't dim the ring
    top, bottom, left, right = find_content_bounds(arr)
    arr = arr[top:bottom, left:right]
    h, w = arr.shape[:2]

    t = max(1, int(h * EDGE_FRACTION))
    s = max(1, int(w * EDGE_FRACTION))
    left_c = edge_zones(arr[:, :s], LED_COUNTS["left"], axis=0)
    top_c = edge_zones(arr[:t, :], LED_COUNTS["top"], axis=1)
    right_c = edge_zones(arr[:, w - s:], LED_COUNTS["right"], axis=0)
    bottom_c = edge_zones(arr[h - t:, :], LED_COUNTS["bottom"], axis=1)

    colors = left_c[::-1] + top_c + right_c + bottom_c[::-1]
    colors = boost_saturation(colors, factor=1.6)
    return gamma_lift(colors)


def adaptive_alpha(previous, current):
    """Fast blending when the scene changes sharply, slow blending when it's steady."""
    if not previous or not current:
        return SMOOTH_FAST
    prev = np.array(previous, dtype=np.float32)
    cur = np.array(current, dtype=np.float32)
    change = np.abs(cur - prev).mean()
    return SMOOTH_FAST if change > SCENE_CUT_THRESHOLD else SMOOTH_SLOW


def fill_glow(painter, rect, color, side):
    """Fill one LED segment: bright at the outer edge, fading toward the video."""
    if side == "left":
        grad = QLinearGradient(rect.left(), 0, rect.right(), 0)
    elif side == "right":
        grad = QLinearGradient(rect.right(), 0, rect.left(), 0)
    elif side == "top":
        grad = QLinearGradient(0, rect.top(), 0, rect.bottom())
    else:
        grad = QLinearGradient(0, rect.bottom(), 0, rect.top())
    strong = QColor(color)
    strong.setAlpha(255)
    soft = QColor(color)
    soft.setAlpha(40)
    grad.setColorAt(0, strong)
    grad.setColorAt(1, soft)
    painter.fillRect(rect, grad)


class ControlPill(QFrame):
    """
    Floating glass control bar. It's a tool window owned by the player, so it stays
    above the player's window and moves with it, but it hides when you switch to
    another app. The glass look is painted by hand.
    """

    def __init__(self, parent):
        super().__init__(
            parent,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setObjectName("pill")
        self.setFixedWidth(540)

        self.vol_icon = QLabel()
        self.vol_icon.setPixmap(make_icon("volume").pixmap(16, 16))
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(100)
        self.volume.setFixedWidth(80)
        self.volume.setFocusPolicy(Qt.NoFocus)

        self.btn_back = self._round("back", "Back 10 seconds")
        self.btn_fwd = self._round("forward", "Forward 10 seconds")
        self.btn_play = self._round("pause", "Play / pause")
        self.btn_play.setFixedSize(40, 40)
        self.btn_play.setIconSize(self.btn_play.size() * 0.5)
        self.btn_open = self._round("folder", "Open another video")

        self.btn_led = QToolButton()
        self.btn_led.setObjectName("led")
        self.btn_led.setText("LED")
        self.btn_led.setCheckable(True)
        self.btn_led.setToolTip("Send colors to the LED device")
        self.btn_led.setFocusPolicy(Qt.NoFocus)
        self.btn_led.setCursor(Qt.PointingHandCursor)

        self.elapsed = QLabel("0:00")
        self.elapsed.setObjectName("time")
        self.total = QLabel("0:00")
        self.total.setObjectName("time")
        self.seek = QSlider(Qt.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.setFocusPolicy(Qt.NoFocus)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(self.vol_icon)
        top.addWidget(self.volume)
        top.addStretch()
        top.addWidget(self.btn_back)
        top.addWidget(self.btn_play)
        top.addWidget(self.btn_fwd)
        top.addStretch()
        top.addWidget(self.btn_led)
        top.addWidget(self.btn_open)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(8)
        bottom.addWidget(self.elapsed)
        bottom.addWidget(self.seek, stretch=1)
        bottom.addWidget(self.total)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(8)
        layout.addLayout(top)
        layout.addLayout(bottom)
        self.adjustSize()

    def _round(self, icon_kind, tip):
        btn = QToolButton()
        btn.setObjectName("round")
        btn.setFixedSize(36, 36)
        btn.setIconSize(btn.size() * 0.5)
        btn.setIcon(make_icon(icon_kind))
        btn.setToolTip(tip)
        btn.setFocusPolicy(Qt.NoFocus)
        btn.setCursor(Qt.PointingHandCursor)
        return btn

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, PILL_RADIUS, PILL_RADIUS)

        # Body: lighter at the top, darker at the bottom, see-through throughout
        body = QLinearGradient(0, 0, 0, rect.height())
        body.setColorAt(0.0, QColor(255, 255, 255, 52))
        body.setColorAt(0.5, QColor(30, 30, 36, 120))
        body.setColorAt(1.0, QColor(12, 12, 16, 150))
        p.fillPath(path, body)

        # Glossy sheen across the top half, clipped to the rounded shape
        p.save()
        p.setClipPath(path)
        sheen = QLinearGradient(0, 0, 0, rect.height() * 0.55)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 70))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(0, 0, rect.width(), rect.height() * 0.55), sheen)
        p.restore()

        # Faint rim, brighter at the top, so the edge reads as glass not a box
        rim = QLinearGradient(0, 0, 0, rect.height())
        rim.setColorAt(0.0, QColor(255, 255, 255, 90))
        rim.setColorAt(1.0, QColor(255, 255, 255, 18))
        pen = QPen()
        pen.setBrush(rim)
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.end()


class VolumeToast(QLabel):
    """Small glass label in the top-left that shows the volume level briefly."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.hide()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(VOLUME_TOAST_MS)
        self.timer.timeout.connect(self.hide)

    def show_level(self, level):
        self.setText(f"Vol {level}")
        self.adjustSize()
        self.move(16, 16)
        self.show()
        self.raise_()
        self.timer.start()


class Player(QWidget):
    """Full-window player: video inset 5%, LED ring at the window edge, floating bar."""

    open_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.colors = [(0, 0, 0)] * NUM_LEDS
        self.last_sample = 0.0
        self.user_seeking = False
        self.pending_seek = None
        self.seek_target = None
        self.resume_after_seek = False
        self.controls_visible = False

        # LED output: off until the LED button is turned on in the control bar
        self.led_client = WLEDClient(DEVICE_IP, NUM_LEDS, COLOR_ORDER)
        self.led_enabled = False

        self.video = QVideoWidget(self)
        self.video.setAttribute(Qt.WA_TransparentForMouseEvents)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(1.0)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.videoSink().videoFrameChanged.connect(self.on_frame)
        self.player.positionChanged.connect(self.on_position)
        self.player.durationChanged.connect(self.on_duration)
        self.player.playbackStateChanged.connect(self.on_state)

        # Floating control bar, owned by this player. Fades by animating its opacity.
        self.pill = ControlPill(self)
        self.pill.setWindowOpacity(0.0)
        self.pill.hide()
        self.fade = QPropertyAnimation(self.pill, b"windowOpacity", self)
        self.fade.setDuration(FADE_MS)
        self.fade.finished.connect(self._on_fade_finished)

        # Small volume label in the top-left, shown when the volume changes
        self.toast = VolumeToast(self)

        self.pill.btn_play.clicked.connect(self.toggle_play)
        self.pill.btn_back.clicked.connect(lambda: self.skip(-SKIP_MS))
        self.pill.btn_fwd.clicked.connect(lambda: self.skip(SKIP_MS))
        self.pill.btn_open.clicked.connect(self.open_requested.emit)
        self.pill.btn_led.toggled.connect(self.set_led_enabled)
        self.pill.volume.valueChanged.connect(self.set_volume)
        self.pill.seek.sliderPressed.connect(lambda: setattr(self, "user_seeking", True))
        self.pill.seek.sliderMoved.connect(self.request_seek)
        self.pill.seek.sliderReleased.connect(self.on_seek_released)

        self.seek_timer = QTimer(self)
        self.seek_timer.setSingleShot(True)
        self.seek_timer.setInterval(SEEK_DEBOUNCE_MS)
        self.seek_timer.timeout.connect(self.apply_seek)

        # Fallback so playback always resumes after a seek, even if no position update arrives
        self.settle_timer = QTimer(self)
        self.settle_timer.setSingleShot(True)
        self.settle_timer.setInterval(SEEK_SETTLE_MS)
        self.settle_timer.timeout.connect(self._resume_after_seek)

        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.setInterval(CONTROLS_HIDE_MS)
        self.hide_timer.timeout.connect(self.hide_controls)

        # Mouse movement is checked on a timer. Event delivery is unreliable over the
        # native video layer and in fullscreen, but the cursor position always updates.
        self.last_cursor = QCursor.pos()
        self.cursor_timer = QTimer(self)
        self.cursor_timer.setInterval(CURSOR_POLL_MS)
        self.cursor_timer.timeout.connect(self.check_cursor)
        self.cursor_timer.start()

        # Key presses anywhere in the app also wake the bar
        QApplication.instance().installEventFilter(self)

    # ---- volume ----
    def set_volume(self, level):
        self.audio.setVolume(level / 100)
        self.pill.volume.blockSignals(True)
        self.pill.volume.setValue(level)
        self.pill.volume.blockSignals(False)
        self.toast.show_level(level)

    def change_volume(self, delta):
        level = max(0, min(100, self.pill.volume.value() + delta))
        self.set_volume(level)
        self.show_controls()

    # ---- LED output ----
    def set_led_enabled(self, on):
        self.led_enabled = on
        if not on:
            self.send_led([(0, 0, 0)] * NUM_LEDS)  # turn the strip off

    def send_led(self, colors):
        try:
            self.led_client.send(colors)
        except OSError:
            pass  # a bad or unreachable IP shouldn't stop playback

    def shutdown_led(self):
        if self.led_enabled:
            self.send_led([(0, 0, 0)] * NUM_LEDS)

    # ---- playback ----
    def is_playing(self):
        return self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def open(self, path):
        self.colors = [(0, 0, 0)] * NUM_LEDS
        self.pending_seek = None
        self._cancel_resume()
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()
        self.show_controls()

    def toggle_play(self):
        self._cancel_resume()  # a manual play/pause overrides any seek in progress
        if self.is_playing():
            self.player.pause()
        else:
            self.player.play()
        self.show_controls()

    def skip(self, delta):
        # Arrow keys, the bar buttons and the slider all come through here or through
        # request_seek, so every seek goes through one path (apply_seek below)
        base = self.pending_seek if self.pending_seek is not None else self.player.position()
        target = max(0, base + delta)
        duration = self.player.duration()
        if duration:
            target = min(duration, target)
        self.request_seek(target)
        self.show_controls()

    # ---- seeking: pause, move, resume once the position has arrived ----
    def request_seek(self, ms):
        self.pending_seek = ms
        self._show_time(ms)
        self.seek_timer.start()  # each new request restarts the countdown

    def apply_seek(self):
        self.seek_timer.stop()
        if self.pending_seek is None:
            return
        target = self.pending_seek
        self.pending_seek = None
        self.seek_target = target

        # Pause first so audio and video stop together, then jump
        if self.is_playing() or self.resume_after_seek:
            self.player.pause()
            self.resume_after_seek = True
            self.settle_timer.start()  # fallback: resume even if no position update arrives
        self.player.setPosition(target)

    def _resume_after_seek(self):
        self.settle_timer.stop()
        if self.resume_after_seek:
            self.resume_after_seek = False
            self.player.play()

    def _cancel_resume(self):
        self.settle_timer.stop()
        self.resume_after_seek = False

    def on_seek_released(self):
        self.user_seeking = False
        self.request_seek(self.pill.seek.value())
        self.apply_seek()

    # ---- sync the UI with the player ----
    def on_position(self, ms):
        # The first position update near the target means the seek has landed
        if self.resume_after_seek and self.seek_target is not None:
            if abs(ms - self.seek_target) <= SEEK_TOLERANCE_MS:
                self._resume_after_seek()

        if not self.user_seeking and self.pending_seek is None:
            self.pill.seek.blockSignals(True)
            self.pill.seek.setValue(ms)
            self.pill.seek.blockSignals(False)
            self._show_time(ms)

    def on_duration(self, ms):
        self.pill.seek.setRange(0, ms)
        self._show_time(self.player.position())

    def on_state(self, state):
        icon = "pause" if self.is_playing() else "play"
        self.pill.btn_play.setIcon(make_icon(icon))
        self.show_controls()

    def _show_time(self, ms):
        self.pill.elapsed.setText(format_time(ms))
        self.pill.total.setText(format_time(self.player.duration()))

    # ---- controls visibility: show on input, fade after 3 s of quiet ----
    def check_cursor(self):
        pos = QCursor.pos()
        if pos == self.last_cursor:
            return
        self.last_cursor = pos
        # Only wake the bar when the mouse is over this window (works in fullscreen too)
        if self.isVisible() and self.window().frameGeometry().contains(pos):
            self.show_controls()

    def show_controls(self):
        self.hide_timer.start()  # every input restarts the countdown
        self._place_pill()
        if not self.controls_visible:
            self.controls_visible = True
            if not self.pill.isVisible():
                self.pill.setWindowOpacity(0.0)
            self.pill.show()
            self._animate_to(1.0)

    def hide_controls(self):
        if self.controls_visible:
            self.controls_visible = False
            self._animate_to(0.0)

    def _animate_to(self, target):
        self.fade.stop()
        self.fade.setStartValue(self.pill.windowOpacity())
        self.fade.setEndValue(target)
        self.fade.start()

    def _on_fade_finished(self):
        if not self.controls_visible:
            self.pill.hide()

    def eventFilter(self, obj, event):
        etype = event.type()
        if etype == QEvent.Type.KeyPress and self.isVisible():
            self.show_controls()
        elif etype == QEvent.Type.Move and obj is self.window() and self.pill.isVisible():
            self._place_pill()  # keep the bar attached when the window moves
        return super().eventFilter(obj, event)

    # ---- LED colors ----
    def on_frame(self, frame):
        now = time.monotonic()
        if now - self.last_sample < SAMPLE_INTERVAL:
            return
        self.last_sample = now

        img = frame.toImage()
        if img.isNull():
            return
        small = img.scaled(SAMPLE_W, SAMPLE_H, Qt.IgnoreAspectRatio, Qt.FastTransformation)
        raw = led_colors_from_image(small)
        alpha = adaptive_alpha(self.colors, raw)
        self.colors = smooth(self.colors, raw, alpha=alpha)
        self.update()
        if self.led_enabled:
            self.send_led(self.colors)

    # ---- layout and painting ----
    def _place_pill(self):
        """Position the floating bar in screen coordinates: bottom center of the player."""
        self.pill.adjustSize()
        W, H = self.width(), self.height()
        origin = self.mapToGlobal(QPoint(0, 0))
        x = origin.x() + (W - self.pill.width()) // 2
        y = origin.y() + H - self.pill.height() - int(H * 0.08)
        self.pill.move(x, y)

    def resizeEvent(self, event):
        W, H = self.width(), self.height()
        mx, my = int(W * EDGE_FRACTION), int(H * EDGE_FRACTION)
        self.video.setGeometry(mx, my, W - 2 * mx, H - 2 * my)
        self._place_pill()
        super().resizeEvent(event)

    def ring_rects(self):
        """(rect, side) for each LED, in the same order as the colors."""
        W, H = self.width(), self.height()
        mx, my = W * EDGE_FRACTION, H * EDGE_FRACTION
        nl, nt, nr, nb = (LED_COUNTS[k] for k in ("left", "top", "right", "bottom"))
        rects = []
        for k in range(nl):
            rects.append((QRectF(0, H * (1 - (k + 1) / nl), mx, H / nl), "left"))
        for k in range(nt):
            rects.append((QRectF(W * k / nt, 0, W / nt, my), "top"))
        for k in range(nr):
            rects.append((QRectF(W - mx, H * k / nr, mx, H / nr), "right"))
        for k in range(nb):
            rects.append((QRectF(W * (1 - (k + 1) / nb), H - my, W / nb, my), "bottom"))
        return rects

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        for (rect, side), (r, g, b) in zip(self.ring_rects(), self.colors):
            fill_glow(p, rect, QColor(r, g, b), side)
        p.end()

    # ---- input ----
    def mouseDoubleClickEvent(self, event):
        self.window().toggle_fullscreen()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self.window().open_path(url.toLocalFile())
                return


class DropScreen(QWidget):
    """The start screen shown before any video is chosen."""

    choose_clicked = Signal()

    def __init__(self):
        super().__init__()
        title = QLabel("Drop a video here")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignCenter)
        subtitle = QLabel("Or choose one below. You can also paste a file with ⌘V.")
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignCenter)
        button = QPushButton("Choose video")
        button.setObjectName("primary")
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(self.choose_clicked.emit)

        layout = QVBoxLayout(self)
        layout.addStretch()
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(18)
        layout.addWidget(button, alignment=Qt.AlignCenter)
        layout.addStretch()


class AmbilightVideoApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ambilight")
        self.resize(1200, 760)
        self.setStyleSheet(STYLE)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)

        self.player = Player()
        self.drop = DropScreen()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.drop)
        self.stack.addWidget(self.player)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

        self.drop.choose_clicked.connect(self.open_dialog)
        self.player.open_requested.connect(self.open_dialog)

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a video", DOWNLOADS, VIDEO_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path):
        self.player.open(path)
        self.stack.setCurrentWidget(self.player)
        self.setWindowTitle(os.path.basename(path))
        self.setFocus()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def paste_from_clipboard(self):
        mime = QApplication.clipboard().mimeData()
        for url in mime.urls():
            if url.isLocalFile():
                self.open_path(url.toLocalFile())
                return
        if mime.hasText() and os.path.isfile(mime.text().strip()):
            self.open_path(mime.text().strip())

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self.open_path(url.toLocalFile())
                return

    def keyPressEvent(self, event):
        key = event.key()
        on_player = self.stack.currentWidget() is self.player
        if event.matches(QKeySequence.StandardKey.Paste):
            self.paste_from_clipboard()
            return
        if key == Qt.Key_O:
            self.open_dialog()
            return
        if key == Qt.Key_F:
            self.toggle_fullscreen()
            return
        if key == Qt.Key_Escape and self.isFullScreen():
            self.showNormal()
            return
        if on_player:
            if key == Qt.Key_Space:
                self.player.toggle_play()
                return
            if key == Qt.Key_Left:
                self.player.skip(-SKIP_MS)
                return
            if key == Qt.Key_Right:
                self.player.skip(SKIP_MS)
                return
            if key == Qt.Key_Up:
                self.player.change_volume(VOLUME_STEP)
                return
            if key == Qt.Key_Down:
                self.player.change_volume(-VOLUME_STEP)
                return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.player.shutdown_led()  # turn the strip off before quitting
        self.player.pill.close()    # the bar is its own window, so close it too
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    window = AmbilightVideoApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()