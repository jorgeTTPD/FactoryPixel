#!/usr/bin/env python3
"""Generate preview.png for every component (inventory) and every scene."""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.scene import COMPONENTS, SCENES, Scene  # noqa: E402

PREVIEW_BG = (78, 104, 150)


def main():
    scenes = {}
    for p in sorted(SCENES.glob("*/scene.json")):
        spec = json.loads(p.read_text())
        scenes[spec["name"]] = p
        sc = Scene(p)
        fr = sc.render_frame(0)
        Image.fromarray(fr).save(p.parent / "preview.png")
        print("scene preview:", p.parent / "preview.png")

    for manifest_path in sorted(COMPONENTS.glob("*/*/manifest.json")):
        manifest = json.loads(manifest_path.read_text())
        cid = (
            manifest.get("id")
            or f"{manifest_path.parent.parent.name}/{manifest_path.parent.name}"
        )
        scene_name = manifest.get("scene")
        target = None
        for name, sp in scenes.items():
            spec = json.loads(sp.read_text())
            if scene_name and name != scene_name:
                continue
            for idx, lyr in enumerate(spec["layers"]):
                if lyr["component"] == cid:
                    target = (sp, name, idx)
                    break
            if target:
                break
        if not target:
            print("skip (not used in any scene):", cid)
            continue
        sp, name, idx = target
        sc = Scene(sp)
        frame_idx = manifest.get("preview_frame", 0)
        lyr = sc.layers[idx]
        bg = PREVIEW_BG if lyr["phase"] == "overlay" else None
        fr = sc.render_layer_only(idx, frame_idx, bg=bg)
        dst = manifest_path.parent / manifest.get("preview", "preview.png")
        Image.fromarray(fr).save(dst)
        print(f"component preview: {cid} <- {name} layer {idx} ({lyr['phase']})")


if __name__ == "__main__":
    main()
