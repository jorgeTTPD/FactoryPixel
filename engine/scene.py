"""Scene loader and frame renderer: assembles components listed in scenes/<name>/scene.json."""

import json
from pathlib import Path

import numpy as np
from PIL import Image

from .core import rounded_canvas_xy
from .renderers import RENDERERS

ROOT = Path(__file__).resolve().parent.parent
COMPONENTS = ROOT / "components"
SCENES = ROOT / "scenes"


def resolve_scene(name_or_path):
    p = Path(name_or_path)
    if p.is_dir():
        return p / "scene.json"
    if p.is_file():
        return p
    return SCENES / name_or_path / "scene.json"


class Scene:
    def __init__(self, name_or_path):
        self.path = resolve_scene(name_or_path)
        spec = json.loads(self.path.read_text())
        self.spec = spec
        self.name = spec["name"]
        self.W, self.H = spec["canvas"]
        self.crop_top = int(spec.get("crop_top", 0))
        self.N = int(spec["frames"])
        self.T = float(spec["T"])
        self.fps = int(spec["fps"])
        self.out_w = self.W
        self.out_h = self.H - self.crop_top
        self.scene_dir = self.path.parent

        XX, YY = rounded_canvas_xy(self.W, self.H)
        self.ctx = dict(
            W=self.W,
            H=self.H,
            N=self.N,
            T=self.T,
            fps=self.fps,
            crop_top=self.crop_top,
            XX=XX,
            YY=YY,
            out_w=self.out_w,
            out_h=self.out_h,
        )
        self.layers = []
        for spec_layer in spec["layers"]:
            comp_id = spec_layer["component"]
            comp_dir = COMPONENTS / comp_id
            manifest_path = comp_dir / "manifest.json"
            if not manifest_path.exists():
                raise FileNotFoundError(
                    f"component not found: {comp_id} ({manifest_path})"
                )
            manifest = json.loads(manifest_path.read_text())
            params = dict(manifest.get("params", {}))
            params.update(spec_layer.get("params", {}))
            rtype = spec_layer.get("type") or manifest["type"]
            if rtype not in RENDERERS:
                raise ValueError(f"unknown renderer type: {rtype}")
            if layer_disabled(spec_layer):
                continue
            phase, fn = RENDERERS[rtype](params, comp_dir, self.ctx)
            self.layers.append(
                dict(component=comp_id, rtype=rtype, params=params, phase=phase, fn=fn)
            )
        self._prep_base()

    def _prep_base(self):
        base = np.zeros((self.H, self.W, 3), dtype=np.float32)
        for lyr in self.layers:
            if lyr["phase"] == "static":
                lyr["fn"](base, 0)
        self.base = np.clip(np.rint(base), 0, 255).astype(np.uint8)

    def render_frame(self, i):
        img = self.base.astype(np.float32).copy()
        for lyr in self.layers:
            if lyr["phase"] == "dynamic":
                lyr["fn"](img, i)
        frame = np.clip(np.rint(img), 0, 255).astype(np.uint8)
        for lyr in self.layers:
            if lyr["phase"] == "overlay":
                lyr["fn"](frame, i)
        return frame[self.crop_top :, :]

    def render_all(self, frames_dir):
        frames_dir = Path(frames_dir)
        frames_dir.mkdir(parents=True, exist_ok=True)
        for old in frames_dir.glob("f_*.png"):
            old.unlink()
        for i in range(self.N):
            fr = self.render_frame(i)
            Image.fromarray(fr).save(frames_dir / f"f_{i:03d}.png")
        return frames_dir

    def render_layer_only(self, index, frame_idx=0, bg=None):
        """Render a single layer for inventory previews."""
        lyr = self.layers[index]
        if lyr["phase"] == "static":
            base = np.zeros((self.H, self.W, 3), dtype=np.float32)
            lyr["fn"](base, frame_idx)
            frame = np.clip(np.rint(base), 0, 255).astype(np.uint8)
        elif lyr["phase"] == "dynamic":
            img = self.base.astype(np.float32).copy()
            lyr["fn"](img, frame_idx)
            frame = np.clip(np.rint(img), 0, 255).astype(np.uint8)
        else:
            if bg is not None:
                frame = np.empty((self.H, self.W, 3), dtype=np.uint8)
                frame[:] = bg
            else:
                frame = self.base.copy()
            lyr["fn"](frame, frame_idx)
        return frame[self.crop_top :, :]


def layer_disabled(spec_layer):
    return bool(spec_layer.get("disabled", False))


def override_params(scene_spec, overrides):
    """overrides: {component_id: {param: value}} (used by previews / variants)."""
    layers = []
    for layer in scene_spec["layers"]:
        layer = dict(layer)
        comp = layer["component"]
        if comp in overrides:
            p = dict(layer.get("params", {}))
            p.update(overrides[comp])
            layer["params"] = p
        layers.append(layer)
    out = dict(scene_spec)
    out["layers"] = layers
    return out
