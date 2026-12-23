"""Component renderers. Each builder(params, comp_dir, ctx) returns (phase, fn).

Phases:
  "static"  -> drawn once into the float base (sky, halos), rounded before animation.
  "dynamic" -> drawn per frame on the float scene; rounded before overlays.
  "overlay" -> drawn per frame on the final uint8 frame (sprites, foreground masks).
"""

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from .beard import apply_beards
from .core import (
    TAU,
    band_stops,
    cloud_mask_blocks,
    disc_mask,
    hexrgb,
    interp_palette,
    shift_mask_x,
    sway_dx,
)


# --------------------------------------------------------------------- sky
def build_sky_bands(params, comp_dir, ctx):
    XX, YY = ctx["XX"], ctx["YY"]
    col = interp_palette(band_stops(params["bands"]), YY.astype(np.float32))

    def fn(img, i):
        img[:] = col

    return "static", fn


# --------------------------------------------------------------------- fx
def build_rings(params, comp_dir, ctx):
    XX, YY = ctx["XX"], ctx["YY"]
    cx, cy = params["cx"], params["cy"]
    glow = np.array(params["glow"], dtype=np.float32)
    dist = np.sqrt((XX - cx) ** 2 + (YY - cy) ** 2)
    rings = params.get("rings", [])
    mist = params.get("mist", [])

    def fn(img, i):
        for r0, r1, a in rings:
            m = (dist >= r0) & (dist < r1)
            img[m] = img[m] * (1 - a) + glow * a
        for y0, y1, x0, x1, a in mist:
            m = (YY >= y0) & (YY < y1) & (XX >= x0) & (XX < x1)
            img[m] = img[m] * (1 - a) + glow * a

    return "static", fn


# --------------------------------------------------------------------- moon
def build_moon(params, comp_dir, ctx):
    XX, YY = ctx["XX"], ctx["YY"]
    cx, cy, r = params["cx"], params["cy"], params["r"]
    m = disc_mask(XX, YY, cx, cy, r)
    moon = np.zeros((ctx["H"], ctx["W"], 3), dtype=np.float32)
    moon[:] = hexrgb(params["base"])
    for lo, hi, col in params.get("bands", []):
        sel = (YY - cy >= lo) & (YY - cy < hi)
        moon[sel] = hexrgb(col)
    cf = hexrgb(params["crater_fill"])
    ch = hexrgb(params["crater_hi"])
    for dx, dy, cr in params.get("craters", []):
        c1 = disc_mask(XX, YY, cx + dx, cy + dy, cr)
        moon[c1] = cf
        off = max(1, cr * 0.25)
        c2 = disc_mask(XX, YY, cx + dx - off, cy + dy - off, cr * 0.55)
        moon[c2] = ch

    def fn(img, i):
        img[m] = moon[m]

    return "dynamic", fn


# --------------------------------------------------------------------- stars
def build_stars(params, comp_dir, ctx):
    W, H, crop_top, fps, T = ctx["W"], ctx["H"], ctx["crop_top"], ctx["fps"], ctx["T"]
    ref = json.loads((Path(comp_dir) / params["ref_file"]).read_text())
    rng = np.random.default_rng(params["rng_seed"])
    stars = []
    for x, y, area in ref:
        if y < crop_top + params.get("y_min_crop_offset", 2):
            continue
        if area <= 4:
            size = 1
        elif area <= 6:
            size = 2
        else:
            size = 3
        stars.append((int(x), int(y), size, True))
    ax, ay, ar = params["avoid_moon"]
    spacing = params.get("spacing", 7)
    p1, p2 = params["size_probs"]
    tries = 0
    while len(stars) < params["target"] and tries < 4000:
        tries += 1
        x = int(rng.integers(4, W - 4))
        y = int(
            rng.integers(
                crop_top + params.get("extra_y_min_crop_offset", 6),
                params["extra_y_max"],
            )
        )
        if (x - ax) ** 2 + (y - ay) ** 2 < ar * ar:
            continue
        if any(abs(x - sx) < spacing and abs(y - sy) < spacing for sx, sy, *_ in stars):
            continue
        r = rng.random()
        size = 1 if r < p1 else (2 if r < p2 else 3)
        stars.append((x, y, size, False))

    rng2 = np.random.default_rng(params["param_seed"])
    star_params = []
    for x, y, size, is_ref in stars:
        k = int(rng2.choice(params["ks"]))
        ph = float(rng2.random())
        lo = float(rng2.choice(params["lo_ref"] if is_ref else params["lo_extra"]))
        star_params.append((k, ph, lo))

    colors = [hexrgb(c) for c in params["colors"]]

    def level(t, k, ph, lo):
        s = 0.5 + 0.5 * math.sin(TAU * (k * t / T + ph))
        v = lo + (1.0 - lo) * s
        return max(0, min(3, int(round(v * 3))))

    def fn(img, i):
        t = i / fps
        for (x, y, size, _), (k, ph, lo) in zip(stars, star_params):
            col = colors[level(t, k, ph, lo)]
            if size == 1:
                if 0 <= x < W and 0 <= y < H:
                    img[y, x] = col
            elif size == 2:
                x0, y0 = x - 1, y - 1
                img[max(0, y0) : y0 + 2, max(0, x0) : x0 + 2] = col
            else:
                img[max(0, y - 1) : y + 2, max(0, x - 1) : x + 2] = col

    return "dynamic", fn


# --------------------------------------------------------------------- clouds
def build_cloud_bank(params, comp_dir, ctx):
    W, H, N = ctx["W"], ctx["H"], ctx["N"]
    blk = params.get("blk", 3)
    clouds = []
    for c in params["clouds"]:
        mask = cloud_mask_blocks(W, H, blk, *c["bbox"], c["blobs"])
        sway = c.get("sway", [0, 1, 0])
        clouds.append(
            (
                mask,
                hexrgb(c["body"]),
                hexrgb(c["hi"]),
                hexrgb(c["shadow"]),
                sway[0],
                sway[1],
                sway[2],
            )
        )

    def fn(img, i):
        ph = i / N
        for mask, body, hi, shadow, amp, k, phase in clouds:
            dx = sway_dx(amp, k, phase, ph)
            mask = shift_mask_x(mask, dx) if dx else mask
            top = mask & ~np.roll(mask, 1, axis=0)
            bot = mask & ~np.roll(mask, -1, axis=0)
            img[mask] = body
            img[bot & mask] = shadow
            img[top & mask] = hi

    return "dynamic", fn


# --------------------------------------------------------------------- sprites
def build_sprite_strip(params, comp_dir, ctx):
    d = np.load(Path(comp_dir) / params["file"])
    frames = d[params["key"]]
    box = params.get("box") or [int(v) for v in d["box"]]
    x0, y0, x1, y1 = [int(v) for v in box]
    for mod in params.get("mods", []):
        if mod == "beard":
            frames = apply_beards(frames, box)
        else:
            raise ValueError(f"unknown sprite modifier: {mod}")
    n = frames.shape[0]

    def fn(frame, i):
        spr = frames[i % n]
        a = spr[..., 3:4].astype(np.float32) / 255.0
        roi = frame[y0:y1, x0:x1].astype(np.float32)
        roi = roi * (1 - a) + spr[..., :3].astype(np.float32) * a
        frame[y0:y1, x0:x1] = np.clip(np.rint(roi), 0, 255).astype(np.uint8)

    return "overlay", fn


def build_mask_strip(params, comp_dir, ctx):
    d = np.load(Path(comp_dir) / params["file"])
    masks = d[params["key"]].astype(bool)
    color = hexrgb(params.get("color", "#000000")).astype(np.uint8)
    n = masks.shape[0]

    def fn(frame, i):
        frame[masks[i % n]] = color

    return "overlay", fn


def build_image_file(params, comp_dir, ctx):
    W, H = ctx["W"], ctx["H"]
    im = Image.open(Path(comp_dir) / params["file"]).convert("RGBA")
    arr = np.asarray(im).astype(np.float32)
    h, w = arr.shape[:2]
    if "box" in params:
        x0, y0, x1, y1 = [int(v) for v in params["box"]]
        if x1 - x0 != w or y1 - y0 != h:
            raise ValueError(
                f"box size does not match image size: {params['box']} vs {w}x{h}"
            )
    else:
        x0, y0 = int(params.get("x", 0)), int(params.get("y", 0))
        x1, y1 = x0 + w, y0 + h
    if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
        raise ValueError(f"image layer out of canvas bounds: {(x0, y0, x1, y1)}")
    rgb = arr[..., :3]
    a = arr[..., 3:4] / 255.0
    phase = params.get("phase", "static")

    def fn(img, i):
        roi = img[y0:y1, x0:x1]
        blend = roi.astype(np.float32) * (1 - a) + rgb * a
        if img.dtype == np.uint8:
            img[y0:y1, x0:x1] = np.clip(np.rint(blend), 0, 255).astype(np.uint8)
        else:
            img[y0:y1, x0:x1] = blend

    return phase, fn


RENDERERS = {
    "sky.bands": build_sky_bands,
    "fx.rings": build_rings,
    "celestial.moon": build_moon,
    "celestial.stars": build_stars,
    "cloud.bank": build_cloud_bank,
    "sprite.strip": build_sprite_strip,
    "mask.strip": build_mask_strip,
    "image.file": build_image_file,
}
