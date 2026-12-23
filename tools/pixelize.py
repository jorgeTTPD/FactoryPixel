#!/usr/bin/env python3
"""Convert any image into crisp pixel art: optional bg removal -> downscale -> palette -> binary alpha.

Examples:
  python tools/pixelize.py foto.jpg -o out/pixel.png --height 180 --colors 16
  python tools/pixelize.py sprite.png -o out/pixel.png --height 64 --palette 05070f,1b2c5e,507db8,e9effc
  python tools/pixelize.py sprite.png -o out/pixel.png --width 32 --remove-bg --upscale 8
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

RESAMPLE = {
    "nearest": Image.Resampling.NEAREST,
    "box": Image.Resampling.BOX,
    "bilinear": Image.Resampling.BILINEAR,
    "lanczos": Image.Resampling.LANCZOS,
}


def parse_hex_list(text):
    cols = []
    for tok in text.split(","):
        tok = tok.strip().lstrip("#")
        if not tok:
            continue
        if len(tok) == 3:
            tok = "".join(c * 2 for c in tok)
        if len(tok) != 6:
            raise SystemExit(f"invalid hex color: {tok}")
        cols.append(tuple(int(tok[i : i + 2], 16) for i in (0, 2, 4)))
    return cols


def remove_background(im, tol, sample="corners"):
    arr = np.asarray(im).astype(np.int16)
    h, w = arr.shape[:2]
    pts = (
        [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
        if sample == "corners"
        else [(0, 0)]
    )
    refs = np.array([arr[y, x, :3] for x, y in pts], dtype=np.int16)
    rgb = arr[..., :3]
    dist = np.min(
        np.abs(rgb[:, :, None, :] - refs[None, None, :, :]).max(axis=-1), axis=-1
    )
    out = arr.copy()
    out[dist <= tol, 3] = 0
    out[out[..., 3] == 0, :3] = 0
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def palette_image(rgb, palette, dither):
    pal = Image.new("P", (1, 1))
    flat = []
    for c in palette:
        flat.extend(c)
    flat += [0] * (768 - len(flat))
    pal.putpalette(flat)
    return rgb.quantize(palette=pal, dither=dither).convert("RGB")


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("input")
    ap.add_argument("-o", "--output", default=None)
    ap.add_argument("--width", type=int, default=None, help="target pixel width")
    ap.add_argument(
        "--height",
        type=int,
        default=None,
        help="target pixel height (keeps aspect if width omitted)",
    )
    ap.add_argument(
        "--colors",
        type=int,
        default=16,
        help="palette size for auto quantization (0 = keep colors)",
    )
    ap.add_argument(
        "--palette", default=None, help="comma list of hex colors; overrides --colors"
    )
    ap.add_argument("--resample", choices=sorted(RESAMPLE), default="box")
    ap.add_argument("--dither", action="store_true", help="Floyd-Steinberg dithering")
    ap.add_argument(
        "--remove-bg",
        action="store_true",
        help="make corner background color transparent",
    )
    ap.add_argument("--bg-sample", choices=["corner", "corners"], default="corners")
    ap.add_argument("--bg-tolerance", type=int, default=24)
    ap.add_argument(
        "--keep-alpha",
        action="store_true",
        help="keep soft alpha instead of thresholding",
    )
    ap.add_argument("--alpha-threshold", type=int, default=128)
    ap.add_argument(
        "--upscale",
        type=int,
        default=1,
        help="nearest upscale of the result for viewing",
    )
    args = ap.parse_args()

    src = Path(args.input)
    im = Image.open(src).convert("RGBA")
    if args.remove_bg:
        im = remove_background(im, args.bg_tolerance, args.bg_sample)

    w0, h0 = im.size
    if args.width and args.height:
        size = (args.width, args.height)
    elif args.width:
        size = (args.width, max(1, int(round(h0 * args.width / w0))))
    elif args.height:
        size = (max(1, int(round(w0 * args.height / h0))), args.height)
    else:
        size = (w0, h0)

    rgb = im.convert("RGB")
    alpha = im.getchannel("A")
    rs = RESAMPLE[args.resample]
    if size != (w0, h0):
        rgb = rgb.resize(size, rs)
        alpha = alpha.resize(size, Image.Resampling.BOX)
    if not args.keep_alpha:
        alpha = alpha.point(lambda v: 255 if v >= args.alpha_threshold else 0)

    dither = Image.Dither.FLOYDSTEINBERG if args.dither else Image.Dither.NONE
    if args.palette:
        rgb = palette_image(rgb, parse_hex_list(args.palette), dither)
    elif args.colors and args.colors > 0:
        rgb = rgb.quantize(colors=args.colors, dither=dither).convert("RGB")

    out = Image.merge("RGBA", (*rgb.split(), alpha))
    if args.upscale > 1:
        out = out.resize(
            (out.width * args.upscale, out.height * args.upscale),
            Image.Resampling.NEAREST,
        )

    dst = Path(args.output) if args.output else src.with_name(src.stem + "_pixel.png")
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst)
    n_cols = len(out.convert("RGB").getcolors(maxcolors=1 << 20) or [])
    print(f"pixel art {out.width}x{out.height} -> {dst} ({n_cols} colors)")
    if args.upscale > 1:
        print(f"native pixel grid: {size[0]}x{size[1]}")


if __name__ == "__main__":
    main()
