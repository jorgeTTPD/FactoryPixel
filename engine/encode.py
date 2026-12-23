"""Encoding, contact sheets and loop verification."""

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image


def parse_size(text):
    w, h = text.lower().split("x")
    return int(w), int(h)


def default_outputs(scene):
    outs = []
    for o in scene.spec.get("outputs", []):
        if "size" in o:
            w, h = parse_size(o["size"])
        else:
            w, h = int(o["w"]), int(o["h"])
        outs.append({"w": w, "h": h, "fps": int(o.get("fps", scene.fps))})
    if not outs:
        outs.append({"w": scene.out_w, "h": scene.out_h, "fps": scene.fps})
    return outs


def select_outputs(scene, sizes=None):
    outs = default_outputs(scene)
    if not sizes:
        return outs
    wanted = [s.strip().lower() for s in sizes.split(",") if s.strip()]
    selected = []
    for s in wanted:
        w, h = parse_size(s)
        match = [o for o in outs if o["w"] == w and o["h"] == h]
        if match:
            selected.append(match[0])
        else:
            larger = w > scene.out_w or h > scene.out_h
            selected.append({"w": w, "h": h, "fps": 30 if larger else scene.fps})
    return selected


def encode_outputs(scene, frames_dir, out_dir, outputs=None):
    frames_dir = Path(frames_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for o in outputs or default_outputs(scene):
        w, h, out_fps = o["w"], o["h"], o["fps"]
        vf = f"scale={w}:{h}:flags=neighbor"
        if out_fps != scene.fps:
            vf = f"fps={out_fps},{vf}"
        dst = out_dir / f"{scene.name}_{w}x{h}.mp4"
        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-framerate",
            str(scene.fps),
            "-i",
            str(frames_dir / "f_%03d.png"),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "14",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(dst),
        ]
        subprocess.run(cmd, check=True)
        results.append(dst)
    return results


def sheet_indices(n):
    idx = [0, n // 4, n // 2, int(round(0.6 * n)), 3 * n // 4, n - 1]
    seen, out = set(), []
    for i in idx:
        if i not in seen and 0 <= i < n:
            seen.add(i)
            out.append(i)
    return out


def make_loop_sheet(scene, frames_dir, out_path, tile_w=216, indices=None):
    frames_dir = Path(frames_dir)
    idx = indices or sheet_indices(scene.N)
    tile_h = int(round(tile_w * scene.out_h / scene.out_w))
    sheet = Image.new("RGB", (tile_w * len(idx), tile_h))
    for k, i in enumerate(idx):
        im = (
            Image.open(frames_dir / f"f_{i:03d}.png")
            .convert("RGB")
            .resize((tile_w, tile_h), Image.NEAREST)
        )
        sheet.paste(im, (k * tile_w, 0))
    sheet.save(out_path)
    return out_path


def seam_region(scene):
    """Focus region around the subject sprite, in output coordinates."""
    for lyr in scene.layers:
        if lyr["phase"] == "overlay" and "box" in lyr["params"]:
            x0, y0, x1, y1 = [int(v) for v in lyr["params"]["box"]]
            rx0 = max(0, x0 - 72)
            ry0 = max(0, y0 - 58 - scene.crop_top)
            rx1 = min(scene.out_w, x1 + 96)
            ry1 = min(scene.out_h, y1 - scene.crop_top)
            return rx0, ry0, rx1, ry1
    return 0, 0, scene.out_w, scene.out_h


def make_seam_strip(scene, frames_dir, out_path):
    frames_dir = Path(frames_dir)
    rx0, ry0, rx1, ry1 = seam_region(scene)
    idx = [scene.N - 4, scene.N - 3, scene.N - 2, scene.N - 1, 0, 1, 2, 3]
    w, h = rx1 - rx0, ry1 - ry0
    strip = Image.new("RGB", (w * len(idx), h))
    for k, i in enumerate(idx):
        im = (
            Image.open(frames_dir / f"f_{i % scene.N:03d}.png")
            .convert("RGB")
            .crop((rx0, ry0, rx1, ry1))
        )
        strip.paste(im, (k * w, 0))
    strip.save(out_path)
    return out_path


def seam_check(scene, frames_dir):
    frames_dir = Path(frames_dir)
    F = [
        np.asarray(Image.open(frames_dir / f"f_{i:03d}.png").convert("RGB")).astype(
            np.int16
        )
        for i in range(scene.N)
    ]
    x0, y0, x1, y1 = seam_region(scene)

    def diff(a, b):
        return float(np.abs(F[a][y0:y1, x0:x1] - F[b][y0:y1, x0:x1]).mean())

    seq = [diff(i, (i + 1) % scene.N) for i in range(scene.N)]
    sky = float(
        np.abs(
            F[0][: max(1, scene.out_h // 2)]
            - F[scene.N // 2][: max(1, scene.out_h // 2)]
        ).mean()
    )
    return {
        "scene": scene.name,
        "frames": scene.N,
        "fps": scene.fps,
        "duration": scene.T,
        "canvas": f"{scene.out_w}x{scene.out_h}",
        "seam_47_0": round(seq[-1], 3),
        "consecutive_min": round(min(seq), 3),
        "consecutive_median": round(float(np.median(seq)), 3),
        "consecutive_max": round(max(seq), 3),
        "upper_half_change_0_mid": round(sky, 3),
        "ok": bool(seq[-1] <= max(seq) and seq[-1] <= np.median(seq) * 2 + 0.5),
    }
