"""Single place for LED layout and display settings. Edit values here only."""

# LEDs on each side of the window, going around in one loop:
# left (bottom to top), top (left to right), right (top to bottom), bottom (right to left)
LED_COUNTS = {"left": 24, "top": 48, "right": 24, "bottom": 48}
NUM_LEDS = sum(LED_COUNTS.values())

# Ring thickness and video inset, as a fraction of the window size
EDGE_FRACTION = 0.05

# Color sampling
SAMPLE_W, SAMPLE_H = 320, 180
SAMPLE_INTERVAL = 0.05  # seconds between color updates

# Real device settings (used when the hardware arrives)
DEVICE_IP = "127.0.0.1"
COLOR_ORDER = "RGB"     # change to "GRB" if red and green look swapped on your strip
MAX_WARLS_LEDS = 255    # WLED's WARLS protocol limit