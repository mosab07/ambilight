import sys

import mss
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QSlider, QVBoxLayout, QWidget,
)

from colors import grab_led_colors, boost_saturation, smooth
from wled import WLEDClient

NUM_LEDS = 60
FPS = 30

# How many LEDs cover each side. These must add up to NUM_LEDS.
EDGE_COUNTS = {"left": 15, "top": 30, "right": 15, "bottom": 0}


class AmbilightWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ambilight")
        self.resize(420, 200)

        self.sct = mss.mss()
        self.monitor = self.sct.monitors[1]
        self.client = None
        self.colors = [(0, 0, 0)] * NUM_LEDS

        # Device IP field
        self.ip_input = QLineEdit("127.0.0.1")
        self.ip_input.setPlaceholderText("LED device IP, e.g. 192.168.1.50")
        ip_row = QHBoxLayout()
        ip_row.addWidget(QLabel("Device IP:"))
        ip_row.addWidget(self.ip_input)

        # Brightness slider
        self.brightness_label = QLabel("Brightness: 100%")
        self.brightness = QSlider(Qt.Horizontal)
        self.brightness.setRange(0, 100)
        self.brightness.setValue(100)
        self.brightness.valueChanged.connect(
            lambda v: self.brightness_label.setText(f"Brightness: {v}%")
        )

        # Start/Stop button and status line
        self.toggle_button = QPushButton("Start")
        self.toggle_button.clicked.connect(self.toggle)
        self.status = QLabel("Stopped")

        layout = QVBoxLayout(self)
        layout.addLayout(ip_row)
        layout.addWidget(self.brightness_label)
        layout.addWidget(self.brightness)
        layout.addWidget(self.toggle_button)
        layout.addWidget(self.status)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_frame)

    def toggle(self):
        if self.timer.isActive():
            self.stop()
        else:
            self.start()

    def start(self):
        host = self.ip_input.text().strip()
        if not host:
            self.status.setText("Enter a device IP first")
            return
        self.client = WLEDClient(host, NUM_LEDS)
        self.colors = [(0, 0, 0)] * NUM_LEDS
        self.timer.start(1000 // FPS)
        self.toggle_button.setText("Stop")
        self.ip_input.setEnabled(False)
        self.status.setText(f"Running, sending to {host}")

    def stop(self):
        self.timer.stop()
        if self.client:
            self.client.send([(0, 0, 0)] * NUM_LEDS)  # turn the LEDs off
            self.client = None
        self.toggle_button.setText("Start")
        self.ip_input.setEnabled(True)
        self.status.setText("Stopped")

    def update_frame(self):
        raw = grab_led_colors(self.sct, self.monitor, EDGE_COUNTS)
        boosted = boost_saturation(raw, factor=1.6)
        self.colors = smooth(self.colors, boosted, alpha=0.3)

        scale = self.brightness.value() / 100
        scaled = [(int(r * scale), int(g * scale), int(b * scale))
                  for r, g, b in self.colors]
        self.client.send(scaled)

    def closeEvent(self, event):
        self.stop()
        self.sct.close()
        event.accept()


def main():
    app = QApplication(sys.argv)
    window = AmbilightWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()