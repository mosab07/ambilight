import time
import numpy as np
import mss

NUM_ZONES = 10  # how many "LEDs" to split the top edge into

try:
    with mss.mss() as sct:
        monitor = sct.monitors[1]  # main display
        print("Screen size:", monitor["width"], "x", monitor["height"])
        print("Press Ctrl+C to stop.\n")

        while True:
            # Grab the screen. mss returns BGRA, so keep the first 3 channels (BGR)
            shot = np.array(sct.grab(monitor))[:, :, :3]

            # Top 20% of the screen, sampling every 10th pixel to keep it fast
            top = shot[: shot.shape[0] // 5, ::10]

            # Split into zones and average each one
            row = []
            for zone in np.array_split(top, NUM_ZONES, axis=1):
                b, g, r = zone.reshape(-1, 3).mean(axis=0).astype(int)
                row.append(f"({r:3},{g:3},{b:3})")

            print(" ".join(row))
            time.sleep(0.5)

except KeyboardInterrupt:
    print("\nStopped.")