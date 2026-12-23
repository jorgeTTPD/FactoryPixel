#!/usr/bin/env python3
"""Turn external pixel-art PNGs / sprite sheets into FactoryPixel components.

Types:
  sprite  -> sprites.npz RGBA frames + manifest type "sprite.strip" (characters, props)
  mask    -> sprites.npz boolean mask frames + manifest type "mask.strip" (grass, fog silhouettes)
  image   -> art.png + manifest type "image.file" (backgrounds, static props)

Examples:
  # single sprite placed at (210, 520)
  python tools/import_sprite.py hero.png --component characters/hero --pos 210,520
  # 4x3 sprite sheet, each cell 32x48, placed at (180, 500), key "hero"
  python tools/import_sprite.py sheet.png --component characters/hero --grid 4x3 --pos 180,500 --key hero
  # directory of frame PNGs as a grass mask on the 540x960 canvas
  python tools/import_sprite.py frames/ --component flora/grass-2 --type mask --canvas 540,960 --color "#05070f"
  # static pixel-art background covering the full canvas
  python tools/import_sprite.py bg.png --component skies/sky-2 --type image
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
COMPONENTS = ROOT / "components"


def parse_pair(text, name):
    parts = [
        int(v.strip()) for v in text.lower().replace("x", ",").split(",") if v.strip()
    ]
    if len(parts) != 2:
        raise SystemExit(f"{name} must be 'a,b' or 'AxB'")
    return parts


def parse_box(text):
    parts = [int(v.strip()) for v in text.split(",") if v.strip()]
    if len(parts) != 4:
        raise SystemExit("--box must be x0,y0,x1,y1")
    return parts


def load_frames(input_path, grid):
    p = Path(input_path)
    if p.is_dir():
        paths = sorted(
            q
            for q in p.iterdir()
            if q.suffix.lower() in {".png", ".webp", ".bmp", ".gif"}
        )
        if not paths:
            raise SystemExit(f"no image frames in {p}")
        frames = [np.asarray(Image.open(q).convert("RGBA")) for q in paths]
        return frames
    im = Image.open(p).convert("RGBA")
    arr = np.asarray(im)
    if not grid:
        return [arr]
    cols, rows = grid
    h, w = arr.shape[:2]
    cw, ch = w // cols, h // rows
    if cw * cols != w or ch * rows != h:
        raise SystemExit(f"sheet {w}x{h} is not divisible by grid {cols}x{rows}")
    frames = []
    for r in range(rows):
        for c in range(cols):
            frames.append(arr[r * ch : (r + 1) * ch, c * cw : (c + 1) * cw].copy())
    return frames


def remove_bg(arr, tol):
    rgb = arr[..., :3].astype(np.int16)
    h, w = rgb.shape[:2]
    pts = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    refs = np.array([rgb[y, x] for x, y in pts], dtype=np.int16)
    dist = np.min(
        np.abs(rgb[:, :, None, :] - refs[None, None, :, :]).max(axis=-1), axis=-1
    )
    out = arr.copy()
    out[dist <= tol, 3] = 0
    out[out[..., 3] == 0, :3] = 0
    return out


def crop_frames(frames, crop):
    if not crop:
        return frames
    x0, y0, x1, y1 = crop
    for fr in frames:
        if x1 > fr.shape[1] or y1 > fr.shape[0]:
            raise SystemExit(
                f"--crop {crop} exceeds frame size {fr.shape[1]}x{fr.shape[0]}"
            )
    return [fr[y0:y1, x0:x1].copy() for fr in frames]


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("input")
    ap.add_argument(
        "--component", required=True, help="group/name, e.g. characters/hero"
    )
    ap.add_argument("--type", choices=["sprite", "mask", "image"], default="sprite")
    ap.add_argument("--key", default=None, help="npz key (default: component name)")
    ap.add_argument(
        "--pos", default=None, help="top-left on scene canvas: x,y (default 0,0)"
    )
    ap.add_argument(
        "--box",
        default=None,
        help="destination box x0,y0,x1,y1 (must match frame size)",
    )
    ap.add_argument(
        "--crop", default=None, help="source crop x0,y0,x1,y1 before placement"
    )
    ap.add_argument("--grid", default=None, help="sprite sheet grid CxR")
    ap.add_argument(
        "--canvas",
        default="540,960",
        help="scene canvas W,H (used by mask / image bounds)",
    )
    ap.add_argument("--title", default=None)
    ap.add_argument("--license", default="CC0")
    ap.add_argument("--author", default="FactoryPixel")
    ap.add_argument(
        "--mods", default=None, help="comma list of sprite mods, e.g. beard"
    )
    ap.add_argument("--color", default="#05070f", help="mask color")
    ap.add_argument(
        "--phase",
        choices=["static", "dynamic", "overlay"],
        default=None,
        help="image phase",
    )
    ap.add_argument("--mask-source", choices=["auto", "alpha", "luma"], default="auto")
    ap.add_argument("--mask-invert", action="store_true")
    ap.add_argument("--remove-bg", action="store_true")
    ap.add_argument("--bg-tolerance", type=int, default=24)
    args = ap.parse_args()

    cid = args.component.strip("/")
    comp_dir = COMPONENTS / cid
    comp_dir.mkdir(parents=True, exist_ok=True)
    name = cid.split("/")[-1]
    key = args.key or name
    grid = parse_pair(args.grid, "--grid") if args.grid else None
    crop = parse_box(args.crop) if args.crop else None
    canvas_w, canvas_h = parse_pair(args.canvas, "--canvas")
    manifest = {
        "id": cid,
        "title": args.title or name,
        "license": args.license,
        "author": args.author,
        "preview": "preview.png",
    }

    if args.type == "image":
        if grid or crop:
            raise SystemExit("--grid/--crop are not supported for --type image")
        src = Path(args.input)
        if not src.is_file():
            raise SystemExit("--type image needs a single image file")
        if args.remove_bg:
            arr = remove_bg(
                np.asarray(Image.open(src).convert("RGBA")), args.bg_tolerance
            )
            out = Image.fromarray(arr, "RGBA")
        else:
            out = Image.open(src).convert("RGBA")
        w, h = out.size
        x0, y0 = (
            (0, 0)
            if args.box
            else parse_pair(args.pos, "--pos")
            if args.pos
            else (0, 0)
        )
        if args.box:
            bx0, by0, bx1, by1 = parse_box(args.box)
            x0, y0 = bx0, by0
            if bx1 - bx0 != w or by1 - by0 != h:
                raise SystemExit(
                    f"--box size {(bx1 - bx0, by1 - by0)} does not match image {w}x{h}"
                )
        if x0 + w > canvas_w or y0 + h > canvas_h:
            raise SystemExit(
                f"image {w}x{h} at {(x0, y0)} exceeds canvas {canvas_w}x{canvas_h}"
            )
        out.save(comp_dir / "art.png")
        manifest["type"] = "image.file"
        params = {"file": "art.png", "x": x0, "y": y0}
        if args.phase:
            params["phase"] = args.phase
        manifest["params"] = params
        (comp_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
        )
        print(f"imported image {w}x{h} at {(x0, y0)} -> {comp_dir} (type image.file)")
        return

    frames = load_frames(args.input, grid)
    if args.remove_bg:
        frames = [remove_bg(fr, args.bg_tolerance) for fr in frames]
    frames = crop_frames(frames, crop)
    fh, fw = frames[0].shape[:2]
    if any(fr.shape[:2] != (fh, fw) for fr in frames):
        raise SystemExit("all frames must share the same size")
    if args.box:
        x0, y0, x1, y1 = parse_box(args.box)
        if (x1 - x0, y1 - y0) != (fw, fh):
            raise SystemExit(
                f"--box size {(x1 - x0, y1 - y0)} does not match frames {fw}x{fh}"
            )
    elif args.pos:
        x0, y0 = parse_pair(args.pos, "--pos")
    else:
        x0, y0 = 0, 0

    if args.type == "sprite":
        if x0 < 0 or y0 < 0 or x0 + fw > canvas_w or y0 + fh > canvas_h:
            raise SystemExit(
                f"sprite {fw}x{fh} at {(x0, y0)} exceeds canvas {canvas_w}x{canvas_h}"
            )
        stack = np.stack(frames, axis=0).astype(np.uint8)
        np.savez_compressed(
            comp_dir / "sprites.npz",
            **{key: stack, "box": np.array([x0, y0, x0 + fw, y0 + fh], dtype=np.int32)},
        )
        manifest["type"] = "sprite.strip"
        params = {"file": "sprites.npz", "key": key, "box": [x0, y0, x0 + fw, y0 + fh]}
        if args.mods:
            params["mods"] = [m.strip() for m in args.mods.split(",") if m.strip()]
        manifest["params"] = params
        (comp_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
        )
        print(
            f"imported sprite {len(frames)} frame(s) {fw}x{fh} at {(x0, y0)} -> {comp_dir} (key {key})"
        )
        return

    # mask
    if x0 < 0 or y0 < 0 or x0 + fw > canvas_w or y0 + fh > canvas_h:
        raise SystemExit(
            f"mask {fw}x{fh} at {(x0, y0)} exceeds canvas {canvas_w}x{canvas_h}"
        )
    masks = np.zeros((len(frames), canvas_h, canvas_w), dtype=bool)
    for i, fr in enumerate(frames):
        alpha = fr[..., 3]
        if args.mask_source == "alpha" or (
            args.mask_source == "auto" and alpha.min() < 255
        ):
            m = alpha > 127
        else:
            rgb = fr[..., :3].astype(np.float32)
            lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
            m = lum < 128
        if args.mask_invert:
            m = ~m
        masks[i, y0 : y0 + fh, x0 : x0 + fw] = m
    np.savez_compressed(comp_dir / "sprites.npz", **{key: masks})
    manifest["type"] = "mask.strip"
    manifest["params"] = {"file": "sprites.npz", "key": key, "color": args.color}
    (comp_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        f"imported mask {len(frames)} frame(s) {fw}x{fh} at {(x0, y0)} on {canvas_w}x{canvas_h} -> {comp_dir}"
    )


if __name__ == "__main__":
    main()
