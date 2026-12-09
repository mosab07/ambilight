import numpy as np


def _zone_averages(region, num_zones, axis):
    """Split a region into num_zones slices along an axis and average each one."""
    if num_zones <= 0:
        return []
    colors = []
    for zone in np.array_split(region, num_zones, axis=axis):
        b, g, r = zone.reshape(-1, 3).mean(axis=0).astype(int)
        colors.append((int(r), int(g), int(b)))
    return colors


def grab_top_edge_colors(sct, monitor, num_zones, edge_fraction=0.2, step=10):
    """Return a list of (r, g, b) tuples, one per zone along the top edge."""
    shot = np.array(sct.grab(monitor))[:, :, :3]  # mss gives BGRA, keep BGR
    h = shot.shape[0]
    top = shot[: max(1, int(h * edge_fraction)), ::step]
    return _zone_averages(top, num_zones, axis=1)


def grab_led_colors(sct, monitor, counts, edge_fraction=0.1, step=10):
    """
    Return one (r, g, b) per LED, going around the screen in a loop:
    left side bottom-to-top, top left-to-right, right side top-to-bottom,
    bottom right-to-left. counts = {"left": n, "top": n, "right": n, "bottom": n}.
    """
    shot = np.array(sct.grab(monitor))[:, :, :3]  # mss gives BGRA, keep BGR
    h, w = shot.shape[:2]
    t = max(1, int(h * edge_fraction))  # thickness of top/bottom strips
    s = max(1, int(w * edge_fraction))  # thickness of left/right strips

    left = _zone_averages(shot[:, :s][::step, ::step], counts.get("left", 0), axis=0)
    top = _zone_averages(shot[:t, :][::step, ::step], counts.get("top", 0), axis=1)
    right = _zone_averages(shot[:, w - s:][::step, ::step], counts.get("right", 0), axis=0)
    bottom = _zone_averages(shot[h - t:, :][::step, ::step], counts.get("bottom", 0), axis=1)

    # Reverse the sides that the loop travels in the opposite direction
    return left[::-1] + top + right + bottom[::-1]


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