"""Low-level pixel-art helpers shared by every component renderer."""

import math

import numpy as np

TAU = 2 * math.pi


def hexrgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i : i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


def interp_palette(stops, v):
    """stops: [(value, '#hexcolor'), ...] sorted by value; v array -> (...,3) float."""
    vals = [s[0] for s in stops]
    cols = [hexrgb(s[1]) for s in stops]
    out = np.zeros(v.shape + (3,), dtype=np.float32)
    for c in range(3):
        out[..., c] = np.interp(v, vals, [col[c] for col in cols])
    return out


def band_stops(bands):
    """[(y_end, '#hex'), ...] -> [(y_center, '#hex'), ...] for interp_palette."""
    stops = []
    prev = 0
    for y_end, col in bands:
        stops.append(((prev + y_end) / 2.0, col))
        prev = y_end
    return stops


def disc_mask(XX, YY, cx, cy, r):
    return (XX - cx) ** 2 + (YY - cy) ** 2 <= r * r


def cloud_mask_blocks(W, H, blk, x0, y0, x1, y1, blobs):
    """Rasterise ellipse blobs on a chunky block grid (blk px) -> full-res bool mask."""
    bx0, by0 = x0 // blk, y0 // blk
    bx1, by1 = int(math.ceil(x1 / blk)), int(math.ceil(y1 / blk))
    gx = np.arange(bx0, bx1 + 1) * blk + blk // 2
    gy = np.arange(by0, by1 + 1) * blk + blk // 2
    GX, GY = np.meshgrid(gx, gy)
    m = np.zeros(GX.shape, dtype=bool)
    for cx, cy, rx, ry in blobs:
        m |= ((GX - cx) / rx) ** 2 + ((GY - cy) / ry) ** 2 <= 1.0
    full = np.zeros((H, W), dtype=bool)
    for j, cy in enumerate(gy):
        for i, cx in enumerate(gx):
            if not m[j, i]:
                continue
            yy0 = max(0, int(cy) - blk // 2)
            xx0 = max(0, int(cx) - blk // 2)
            full[yy0 : min(H, yy0 + blk), xx0 : min(W, xx0 + blk)] = True
    return full


def shift_mask_x(mask, dx):
    if not dx:
        return mask
    m = np.zeros_like(mask)
    if dx > 0:
        m[:, dx:] = mask[:, :-dx]
    else:
        m[:, :dx] = mask[:, -dx:]
    return m


def sway_dx(amp, k, phase, ph):
    """Integer pixel offset for a loop-safe sway: k full cycles per loop."""
    return int(round(amp * math.sin(TAU * (k * ph + phase))))


def rounded_canvas_xy(W, H):
    YY, XX = np.mgrid[0:H, 0:W]
    return XX, YY
