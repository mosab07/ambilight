import time

import mss

from colors import grab_led_colors, boost_saturation, smooth
from wled import WLEDClient

HOST = "127.0.0.1"  # sends to the listener on this Mac
NUM_LEDS = 60
FPS = 30

# How many LEDs cover each side. These must add up to NUM_LEDS.
EDGE_COUNTS = {"left": 15, "top": 30, "right": 15, "bottom": 0}


def main():
    client = WLEDClient(HOST, NUM_LEDS)
    sct = mss.mss()
    monitor = sct.monitors[1]
    colors = [(0, 0, 0)] * NUM_LEDS

    print(f"Sending screen colors to {HOST}. Press Ctrl+C to stop.")

    try:
        while True:
            raw = grab_led_colors(sct, monitor, EDGE_COUNTS)
            boosted = boost_saturation(raw, factor=1.6)
            colors = smooth(colors, boosted, alpha=0.3)
            client.send(colors)
            time.sleep(1 / FPS)
    except KeyboardInterrupt:
        client.send([(0, 0, 0)] * NUM_LEDS)
        print("\nStopped.")


if __name__ == "__main__":
    main()