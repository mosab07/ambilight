import socket
import time

WLED_PORT = 21324       # WLED realtime UDP port
PROTO_WARLS = 1         # per-LED index packets, up to 255 LEDs
PROTO_DNRGB = 4         # start-index packets, for longer strips
MAX_WARLS_LEDS = 255
DNRGB_CHUNK = 480       # LEDs per DNRGB packet, keeps each packet under the UDP limit

# For each color order, which input channel (0=R, 1=G, 2=B) goes into each output byte
COLOR_INDEX = {
    "RGB": (0, 1, 2),
    "GRB": (1, 0, 2),
    "BRG": (2, 0, 1),
    "RBG": (0, 2, 1),
    "GBR": (1, 2, 0),
    "BGR": (2, 1, 0),
}


class WLEDClient:
    def __init__(self, host, num_leds, color_order="RGB", timeout=2):
        if color_order.upper() not in COLOR_INDEX:
            raise ValueError(f"Unknown color order: {color_order}")
        self.host = host
        self.num_leds = num_leds
        self.timeout = timeout  # WLED returns to its own effects after this many seconds
        self.order = COLOR_INDEX[color_order.upper()]
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def _pixel_bytes(self, rgb):
        """Clamp to 0-255 and reorder the channels for this strip's color order."""
        vals = [max(0, min(255, int(c))) for c in rgb]
        return bytes(vals[i] for i in self.order)

    def send(self, colors):
        """Send one frame. colors is a list of (r, g, b) tuples, one per LED."""
        colors = colors[: self.num_leds]
        if self.num_leds <= MAX_WARLS_LEDS:
            self._send_warls(colors)
        else:
            self._send_dnrgb(colors)

    def _send_warls(self, colors):
        packet = bytearray([PROTO_WARLS, self.timeout])
        for i, rgb in enumerate(colors):
            packet.append(i)
            packet += self._pixel_bytes(rgb)
        self.sock.sendto(bytes(packet), (self.host, WLED_PORT))

    def _send_dnrgb(self, colors):
        for start in range(0, len(colors), DNRGB_CHUNK):
            chunk = colors[start:start + DNRGB_CHUNK]
            packet = bytearray([PROTO_DNRGB, self.timeout, (start >> 8) & 0xFF, start & 0xFF])
            for rgb in chunk:
                packet += self._pixel_bytes(rgb)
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