#!/usr/bin/env python3
"""Eye pictures for what she does while she stays in a pose (web/loops.js): blinks and glances, laid over her head.

    python3 build_loop.py <kit folder> [poses]

The kit's _a1, _a4/sheet_3.* hold redrawn versions of the poses' pictures (2 x 2 each, see CELLS); what
changed inside the boxes becomes clips/<pose>/e_<name>.webp, and loop.json has their boxes in pixels of
the neutral sticker. Uses the parts of build_clip.py. The moving parts: build_puppet.py, build_puppet_run.py."""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as ni

import build_clip as bc

C, K = bc.CANVAS, 1 / bc.OUT_SCALE
CLIPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clips")
# pose: { name: (sheet, cell, [boxes in pixels of end.webp]) }
CELLS = {
    "typing": {"blink": (1, 3, [(208, 285, 312, 390), (342, 266, 446, 374)])},
    "thinking_cloud": {"look": (4, 2, [(318, 232, 398, 318), (425, 262, 520, 345)]), "blink": (1, 4, [(318, 232, 398, 318), (425, 262, 520, 345)])},
    "side_eye": {"look": (4, 3, [(222, 225, 312, 288), (330, 196, 432, 262)]), "blink": (4, 4, [(222, 218, 312, 292), (330, 190, 432, 268)])},
}


def build(kit, pose):
    place, out = json.load(open(os.path.join(kit, "placement.json"))), os.path.join(CLIPS, pose)
    n, box = place["stare"], json.load(open(os.path.join(out, "clip.json")))["box"]
    x0, y0 = box[0] + n["x"], box[1] + n["y"]
    old = np.asarray(Image.open(os.path.join(kit, pose, "2_%s.png" % pose)).convert("RGB")).astype(float)
    boxes = {}
    for name, (sheet, cell, areas) in CELLS[pose].items():
        new = bc.cut(bc.find_sheet(os.path.join(kit, "_a%d" % sheet), "sheet_3"))[cell - 1]
        f = bc.key(new)
        her = f[..., 3] > 127
        allowed = np.zeros((C, C), bool)
        for a, b, c, d in areas:
            allowed[round(y0 + b * K):round(y0 + d * K), round(x0 + a * K):round(x0 + c * K)] = True
        d = ni.gaussian_filter(np.abs(np.asarray(new).astype(float) - old).max(-1), 1.5)
        ch = ni.binary_opening((d > 34) & allowed, iterations=2)
        ch = ni.binary_fill_holes(ni.binary_closing(ch, iterations=10)) & allowed
        lab, k = ni.label(ch)
        ch = np.isin(lab, 1 + np.where(ni.sum(ch, lab, range(1, k + 1)) > 500)[0])
        ch = ni.binary_dilation(ch, iterations=5) & allowed
        f[..., 3] = 255 * np.clip(ni.gaussian_filter(ni.binary_erosion(ch, iterations=2).astype(float), 1.5), 0, 1) * her
        ys, xs = np.where(f[..., 3] > 8)
        b = [int(v) for v in (xs.min() // 5 * 5 - 5, ys.min() // 5 * 5 - 5, xs.max() // 5 * 5 + 10, ys.max() // 5 * 5 + 10)]
        im = Image.fromarray(np.clip(f[b[1]:b[3], b[0]:b[2]], 0, 255).astype(np.uint8), "RGBA").convert("RGBa")
        im = im.resize((round((b[2] - b[0]) * bc.OUT_SCALE), round((b[3] - b[1]) * bc.OUT_SCALE)), Image.LANCZOS).convert("RGBA")
        a = im.getchannel("A")
        im = im.convert("RGB").filter(ImageFilter.UnsharpMask(1.2, 70, 0))
        im.putalpha(a)
        im.save(os.path.join(out, "e_%s.webp" % name), quality=90, method=4)
        boxes[name] = [b[0] - n["x"], b[1] - n["y"], b[2] - b[0], b[3] - b[1]]
    json.dump({"patches": boxes}, open(os.path.join(out, "loop.json"), "w"))
    return pose, list(boxes)


if __name__ == "__main__":
    todo = sys.argv[2:] or list(CELLS)
    with ProcessPoolExecutor(3) as ex:
        for line in ex.map(build, [sys.argv[1]] * len(todo), todo):
            print(*line)
