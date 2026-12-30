#!/usr/bin/env python3
"""Pictures for what she does while she stays in a pose (web/loops.js): redrawn frames, eyes, loose pieces.

    python3 build_loop.py <kit folder> [poses]

The kit's _a1.._a4/sheet_3.* hold redrawn versions of the poses' pictures (2 x 2 each, see CELLS) in
which one part is in another place. Only what changed inside BOX is taken from them, the rest stays the
pose's own picture, so nothing else flickers. Writes into clips/<pose>/: a_<name>.webp, whole pictures
as large as end.webp; e_<name>.webp, patches laid over any of them (eyes, a finger on her skin);
l_<name>.webp, the bug and its marks; loop.json: the boxes of patches and pieces in pixels of the
neutral sticker. Uses the parts of build_clip.py."""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ni

import build_clip as bc

C, K = bc.CANVAS, 1 / bc.OUT_SCALE
CLIPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clips")
# pose: { name: (sheet, cell, whole picture or patch, [boxes in pixels of end.webp]) }
CELLS = {
    "typing": {"left": (1, 1, "a", [(255, 430, 480, 572)]), "right": (1, 2, "a", [(255, 430, 480, 572)]),
               "blink": (1, 3, "e", [(208, 285, 312, 390), (342, 266, 446, 374)])},
    "bug_squash": {"up": (2, 1, "a", [(-90, 190, 345, 560)]), "down": (2, 2, "a", [(-90, 190, 345, 760)])},
    "thumb_press": {"up": (2, 3, "a", [(60, 395, 425, 705)]), "down": (2, 4, "a", [(60, 395, 425, 705)])},
    "ganbare": {"low": (3, 1, "a", [(205, 288, 314, 485), (314, 318, 440, 485), (440, 255, 585, 485)]), "high": (3, 2, "a", [(205, 288, 314, 485), (314, 318, 440, 485), (440, 255, 585, 485)])},
    "idea": {"left": (3, 3, "a", [(110, 90, 300, 450)]), "right": (3, 4, "a", [(110, 90, 300, 450)])},
    "thinking_cloud": {"tap": (4, 1, "e", [(280, 325, 388, 480)]), "look": (4, 2, "e", [(318, 232, 398, 318), (425, 262, 520, 345)]),
                       "blink": (1, 4, "e", [(318, 232, 398, 318), (425, 262, 520, 345)])},
    "side_eye": {"look": (4, 3, "e", [(222, 225, 312, 288), (330, 196, 432, 262)]), "blink": (4, 4, "e", [(222, 218, 312, 292), (330, 190, 432, 268)]),
                 "foot": (4, 4, "a", [(325, 625, 440, 720)])},
}
# above this line the effects stay in front of her (the bulb hides some of her hair)
FX_FRONT = {"idea": 240}
# (x, y, radius): not taken over, something the redrawing added
NOT = {("idea", "left"): [(242, 318, 17)]}
# the loose pieces of bug_squash: polygons in pixels of end.webp
PIECES = {"bug": [(0, 545), (100, 535), (182, 575), (182, 606), (152, 613), (125, 652), (130, 690), (0, 690)],
          "trail": [(155, 612), (184, 607), (290, 640), (290, 725), (130, 700), (134, 645)],
          "hit": [(5, 280), (108, 275), (108, 340), (76, 362), (50, 402), (5, 402)],
          "swing": [(33, 418), (52, 418), (80, 452), (92, 452), (165, 505), (165, 520), (33, 520)]}


def figure(im):
    """Where she is on a green canvas, and her colours without green in the edge."""
    f = bc.key(im)
    return f[..., 3] > 127, f


def save(f, box, path):
    im = Image.fromarray(np.clip(f[box[1]:box[3], box[0]:box[2]], 0, 255).astype(np.uint8), "RGBA").convert("RGBa")
    im = im.resize((round((box[2] - box[0]) * bc.OUT_SCALE), round((box[3] - box[1]) * bc.OUT_SCALE)), Image.LANCZOS).convert("RGBA")
    a = im.getchannel("A")
    im = im.convert("RGB").filter(ImageFilter.UnsharpMask(1.2, 70, 0))
    im.putalpha(a)
    im.save(path, quality=90, method=4)


def bounds(mask, pad):
    ys, xs = np.where(mask)
    return [max(0, xs.min() // 5 * 5 - pad), max(0, ys.min() // 5 * 5 - pad), min(C, xs.max() // 5 * 5 + 5 + pad), min(C, ys.max() // 5 * 5 + 5 + pad)]


def build(kit, pose):
    place, out = json.load(open(os.path.join(kit, "placement.json"))), os.path.join(CLIPS, pose)
    p, n, box = place[pose], place["stare"], json.load(open(os.path.join(out, "clip.json")))["box"]
    x0, y0 = box[0] + n["x"], box[1] + n["y"]
    whole = [x0, y0, x0 + box[2], y0 + box[3]]
    for f in os.listdir(out):
        if f[:2] in ("a_", "e_", "l_"):
            os.remove(os.path.join(out, f))
    st = Image.open(os.path.join(kit, "stickers", pose + ".png")).convert("RGBA")
    st = st.resize((round(st.width * p["scale"]), round(st.height * p["scale"])), Image.LANCZOS)
    full = Image.new("RGBA", (C, C))
    full.paste(st, (p["x"], p["y"]))
    end = np.asarray(full).astype(float)                                   # the sticker with its effects and border
    ink = (end[..., 3] > 200) & ((end[..., :3].min(-1) < 225) | (np.ptp(end[..., :3], -1) > 18))
    base = Image.open(os.path.join(kit, pose, "2_%s.png" % pose)).convert("RGB")
    her, colour = figure(base)
    lab, k = ni.label(ink & ~ni.binary_dilation(her, iterations=2))
    size = ni.sum(lab > 0, lab, range(k + 1))
    fx = np.isin(lab, np.where(size > 120)[0]) & (lab > 0)                 # sparks, bulb, bug ... beside her
    boxes, layers, report = {}, {}, []

    def inside(poly):
        m = Image.new("L", (C, C))
        ImageDraw.Draw(m).polygon([(x0 + x * K, y0 + y * K) for x, y in poly], fill=255)
        return np.asarray(m) > 0

    if pose == "bug_squash":                                               # these move on their own
        for name, poly in PIECES.items():
            m = ni.binary_fill_holes(inside(poly) & fx)
            f = end.copy()
            f[..., 3] = 255 * m
            f = bc.bordered(f)
            b = bounds(f[..., 3] > 8, 5)
            save(f, b, os.path.join(out, "l_%s.webp" % name))
            layers[name] = [int(b[0] - n["x"]), int(b[1] - n["y"]), int(b[2] - b[0]), int(b[3] - b[1])]
            fx &= ~m
        fx = ni.binary_opening(fx, iterations=1)

    def picture(mask, rgb):
        """Her (mask, colours) with the effects beside her and one white border around it all."""
        f = np.dstack([rgb, np.zeros((C, C))])
        eff = fx & ~mask
        f[eff, :3] = end[eff, :3]
        f[..., 3] = 255 * np.clip(ni.gaussian_filter((mask | eff).astype(float), .7) * 2 - .35, 0, 1)
        i = ni.distance_transform_edt(~(mask | eff), return_distances=False, return_indices=True)
        f[..., :3] = f[..., :3][i[0], i[1]]
        return bc.bordered(f)

    if pose == "bug_squash":
        save(picture(her, colour[..., :3]), whole, os.path.join(out, "a_rest.webp"))
    old = np.asarray(base).astype(float)
    for name, (sheet, cell, kind, areas) in CELLS[pose].items():
        new = bc.cut(bc.find_sheet(os.path.join(kit, "_a%d" % sheet), "sheet_3"))[cell - 1]
        nm, nc = figure(new)
        allowed = np.zeros((C, C), bool)
        for a, b, c, d in areas:
            allowed[max(0, round(y0 + b * K)):round(y0 + d * K), max(0, round(x0 + a * K)):round(x0 + c * K)] = True
        d = ni.gaussian_filter(np.abs(np.asarray(new).astype(float) - old).max(-1), 1.5)
        ch = ni.binary_opening((d > 34) & allowed, iterations=2)
        ch = ni.binary_fill_holes(ni.binary_closing(ch, iterations=10)) & allowed
        lab, k = ni.label(ch)
        ch = np.isin(lab, 1 + np.where(ni.sum(ch, lab, range(1, k + 1)) > 500)[0]) if k else ch
        ch = ni.binary_dilation(ch, iterations=5) & allowed
        front = np.zeros((C, C), bool)
        if pose in FX_FRONT:
            front = ni.binary_dilation(fx, iterations=bc.BORDER)
            front[round(y0 + FX_FRONT[pose] * K):] = False
        yy, xx = np.mgrid[:C, :C]
        for x, y, rad in NOT.get((pose, name), []):
            ch &= np.hypot(xx - x0 - x * K, yy - y0 - y * K) > rad * K
        report.append("%s: %d px changed, median difference elsewhere %.1f" % (name, ch.sum(), np.median(d[her & ~allowed])))
        soft = np.clip(ni.gaussian_filter(ni.binary_erosion(ch, iterations=2).astype(float), 1.5), 0, 1)[..., None]
        if pose == "bug_squash":                                           # the holes of the swatter are white, not green
            r, g, b = nc[..., 0], nc[..., 1], nc[..., 2]
            hole = ch & (g > r - 25) & (b < g - 30) & (g > 150)
            nc[hole, :3] = [250, 244, 232]
        if kind == "e":
            f = np.dstack([nc[..., :3], 255 * soft[..., 0]])
            f[~nm, 3] = 0
            b = bounds(f[..., 3] > 8, 5)
            save(f, b, os.path.join(out, "e_%s.webp" % name))
            boxes[name] = [int(b[0] - n["x"]), int(b[1] - n["y"]), int(b[2] - b[0]), int(b[3] - b[1])]
            continue
        mask = np.where(ch, nm, her)
        rgb = np.where(nm[..., None] & her[..., None], nc[..., :3] * soft + colour[..., :3] * (1 - soft), np.where((nm & ch)[..., None], nc[..., :3], colour[..., :3]))
        f = picture(mask, rgb)
        if pose != "bug_squash":                                           # away from the change: the sticker's own pixels
            near = ni.binary_dilation(ch, iterations=bc.BORDER + 8)
            f = np.where((near & ~front)[..., None], f, end)
        save(f, whole, os.path.join(out, "a_%s.webp" % name))
    json.dump({"patches": boxes, "pieces": layers}, open(os.path.join(out, "loop.json"), "w"))
    return pose + "  " + "; ".join(report)


if __name__ == "__main__":
    todo = sys.argv[2:] or list(CELLS)
    with ProcessPoolExecutor(7) as ex:
        for line in ex.map(build, [sys.argv[1]] * len(todo), todo):
            print(line)
