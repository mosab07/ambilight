import numpy as np


def grab_top_edge_colors(sct, monitor, num_zones, edge_fraction=0.2, step=10):
    """Return a list of (r, g, b) tuples, one per zone along the top edge."""
    shot = np.array(sct.grab(monitor))[:, :, :3]  # mss gives BGRA, keep BGR
    h = shot.shape[0]
    top = shot[: max(1, int(h * edge_fraction)), ::step]

    colors = []
    for zone in np.array_split(top, num_zones, axis=1):
        b, g, r = zone.reshape(-1, 3).mean(axis=0).astype(int)
        colors.append((int(r), int(g), int(b)))
    return colors


def boost_saturation(colors, factor=1.5):
    """Push each color away from its gray average to make it more vivid."""
    boosted = []
    for r, g, b in colors:
        gray = (r + g + b) / 3
        r2 = min(255, max(0, int(gray + (r - gray) * factor)))
        g2 = min(255, max(0, int(gray + (g - gray) * factor)))
        b2 = min(255, max(0, int(gray + (b - gray) * factor)))
        boosted.append((r2, g2, b2))
    return boosted


def smooth(previous, current, alpha=0.3):
    """Blend the new colors with the previous frame. Lower alpha = smoother."""
    return [
        (
            int(alpha * c[0] + (1 - alpha) * p[0]),
            int(alpha * c[1] + (1 - alpha) * p[1]),
            int(alpha * c[2] + (1 - alpha) * p[2]),
        )
        for p, c in zip(previous, current)
    ]