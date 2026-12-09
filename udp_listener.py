import socket
import struct

WLED_PORT = 21324

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", WLED_PORT))
print(f"Listening on UDP port {WLED_PORT}. Press Ctrl+C to stop.\n")

try:
    while True:
        data, addr = sock.recvfrom(2048)
        protocol = data[0]
        timeout = data[1]
        if protocol != 1:
            print(f"Unknown protocol {protocol} from {addr}")
            continue

        # After the 2-byte header, each LED is 4 bytes: index, r, g, b
        leds = []
        for j in range(2, len(data), 4):
            index, r, g, b = struct.unpack("4B", data[j:j + 4])
            leds.append((index, r, g, b))

        preview = ", ".join(f"{i}:({r},{g},{b})" for i, r, g, b in leds[:3])
        print(f"From {addr[0]} | {len(leds)} LEDs | first 3: {preview}")
except KeyboardInterrupt:
    print("\nStopped.")