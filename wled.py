import socket
import time

WLED_PORT = 21324  # WLED realtime UDP port


class WLEDClient:
    def __init__(self, host, num_leds, timeout=2):
        self.host = host
        self.num_leds = num_leds
        self.timeout = timeout  # WLED returns to its own effects after this many seconds
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, colors):
        """Send one frame. colors is a list of (r, g, b) tuples, one per LED."""
        packet = bytearray([1, self.timeout])  # protocol 1 = WARLS
        for i, (r, g, b) in enumerate(colors[: self.num_leds]):
            packet += bytes([i, r, g, b])
        self.sock.sendto(bytes(packet), (self.host, WLED_PORT))


if __name__ == "__main__":
    # Quick test: sends a moving rainbow to the host below.
    # Use "127.0.0.1" to test with the listener on this Mac.
    HOST = "127.0.0.1"
    NUM_LEDS = 60

    client = WLEDClient(HOST, NUM_LEDS)
    print(f"Sending test pattern to {HOST}. Press Ctrl+C to stop.")

    offset = 0
    try:
        while True:
            colors = []
            for i in range(NUM_LEDS):
                hue = (i + offset) % NUM_LEDS / NUM_LEDS
                # Simple HSV-to-RGB for a rainbow at full brightness
                h6 = hue * 6
                x = int((1 - abs(h6 % 2 - 1)) * 255)
                sector = int(h6) % 6
                rgb = [(255, x, 0), (x, 255, 0), (0, 255, x),
                       (0, x, 255), (x, 0, 255), (255, 0, x)][sector]
                colors.append(rgb)
            client.send(colors)
            offset += 1
            time.sleep(1 / 30)
    except KeyboardInterrupt:
        client.send([(0, 0, 0)] * NUM_LEDS)
        print("\nStopped.")