#!/usr/bin/env python3
"""Render a scene: frames -> MP4 outputs + contact sheets + seam report.

Usage:
  python tools/render_scene.py noche-luna --out out --sizes 540x648,1080x1296
  python tools/render_scene.py noche-luna --frames        # frames only
  python tools/render_scene.py noche-luna --check-only    # verify existing frames
"""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.encode import (  # noqa: E402
    encode_outputs,
    make_loop_sheet,
    make_seam_strip,
    seam_check,
    select_outputs,
)
from engine.scene import Scene  # noqa: E402


def write_report(out_dir, report):
    lines = [f"{k}: {v}" for k, v in report.items()]
    (out_dir / "report.txt").write_text("\n".join(lines) + "\n")
    (out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n")


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("scene", nargs="?", default="noche-luna")
    ap.add_argument("--out", default=str(ROOT / "out"))
    ap.add_argument(
        "--sizes", default=None, help="comma list of WxH, e.g. 540x648,1080x1296"
    )
    ap.add_argument("--frames", action="store_true", help="only render PNG frames")
    ap.add_argument(
        "--check-only", action="store_true", help="only verify existing frames"
    )
    args = ap.parse_args()

    t0 = time.time()
    scene = Scene(args.scene)
    out_dir = Path(args.out) / scene.name
    frames_dir = out_dir / "frames"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not args.check_only:
        scene.render_all(frames_dir)
        print(
            f"rendered {scene.N} frames {scene.out_w}x{scene.out_h} -> {frames_dir} ({time.time() - t0:.1f}s)"
        )
    if args.frames:
        return
    if not frames_dir.exists():
        raise SystemExit(f"frames not found: {frames_dir}")

    outputs = select_outputs(scene, args.sizes)
    if not args.check_only:
        mp4s = encode_outputs(scene, frames_dir, out_dir, outputs)
        for m in mp4s:
            print("encoded", m, f"{m.stat().st_size / 1024:.0f} KB")

    make_loop_sheet(scene, frames_dir, out_dir / "sheet_loop.png")
    make_seam_strip(scene, frames_dir, out_dir / "sheet_seam.png")
    report = seam_check(scene, frames_dir)
    report["outputs"] = [f"{o['w']}x{o['h']}@{o['fps']}" for o in outputs]
    report["render_seconds"] = round(time.time() - t0, 2)
    write_report(out_dir, report)
    for k, v in report.items():
        print(f"{k}: {v}")
    if not report["ok"]:
        raise SystemExit("seam check failed")


if __name__ == "__main__":
    main()
