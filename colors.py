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


def _zone_highlights(region, num_zones, axis, percentile=90):
    """Like _zone_averages, but uses a bright-pixel percentile so small highlights still show."""
    if num_zones <= 0:
        return []
    colors = []
    for zone in np.array_split(region, num_zones, axis=axis):
        pixels = zone.reshape(-1, 3).astype(np.float32)
        # Pick the pixels in the top part of the brightness range, then average those
        brightness = pixels.sum(axis=1)
        cutoff = np.percentile(brightness, percentile)
        bright = pixels[brightness >= cutoff]
        b, g, r = bright.mean(axis=0).astype(int)
        colors.append((int(r), int(g), int(b)))
    return colors


def find_content_bounds(arr, threshold=12):
    """
    Find the picture area inside letterbox or pillarbox black bars.
    arr is an (h, w, 3) BGR array. Returns (top, bottom, left, right) indices.
    """
    h, w = arr.shape[:2]
    brightness = arr.max(axis=2)  # brightest channel per pixel

    row_mean = brightness.mean(axis=1)
    col_mean = brightness.mean(axis=0)

    rows = np.where(row_mean > threshold)[0]
    cols = np.where(col_mean > threshold)[0]
    if rows.size == 0 or cols.size == 0:
        return 0, h, 0, w  # all dark: use the whole frame
    return rows[0], rows[-1] + 1, cols[0], cols[-1] + 1


def gamma_lift(colors, gamma=0.7, floor=12):
    """Brighten dark colors so dim scenes still show on the strip."""
    lifted = []
    for r, g, b in colors:
        out = []
        for c in (r, g, b):
            v = (c / 255) ** gamma * 255
            v = max(v, floor) if c > 0 else 0  # keep pure black black
            out.append(int(min(255, v)))
        lifted.append(tuple(out))
    return lifted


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