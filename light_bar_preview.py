import sys

import mss
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from colors import grab_top_edge_colors, boost_saturation, smooth

NUM_ZONES = 60
FPS = 60


class LightBar(QWidget):
    def __init__(self, sct, monitor):
        super().__init__()
        self.sct = sct
        self.monitor = monitor
        self.colors = [(0, 0, 0)] * NUM_ZONES

        self.setWindowTitle("Light Bar Preview")
        self.resize(1200, 80)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_colors)
        self.timer.start(1000 // FPS)

    def update_colors(self):
        raw = grab_top_edge_colors(self.sct, self.monitor, NUM_ZONES)
        boosted = boost_saturation(raw, factor=1.6)
        self.colors = smooth(self.colors, boosted, alpha=0.3)
        self.update()  # ask Qt to redraw the window

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(Qt.NoPen)
        zone_width = self.width() / NUM_ZONES
        for i, (r, g, b) in enumerate(self.colors):
            painter.setBrush(QColor(r, g, b))
            painter.drawRect(int(i * zone_width), 0, int(zone_width) + 1, self.height())
        painter.end()


def main():
    app = QApplication(sys.argv)
    sct = mss.mss()
    monitor = sct.monitors[1]
    window = LightBar(sct, monitor)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()