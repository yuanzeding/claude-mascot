#!/usr/bin/env python3
"""Cuts the pieces of a pose that move on their own in its loop (web/loops.js); so far only bug_squash:
the hand with the swatter, the bug, its trail, the marks of a hit and of a swing.

    python3 build_loop.py <kit folder> <full-size bug_squash sticker .png> [clips folder]

Writes clips/bug_squash/l_<piece>.webp and loop.json (their boxes in pixels of the neutral sticker, in
drawing order). Together, unmoved, they are end.webp. Uses the parts of build_clip.py."""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ni

import build_clip as bc

# polygons in pixels of end.webp
HAND = [(20, 330), (118, 325), (175, 400), (205, 440), (204, 456), (226, 462), (233, 478), (231, 492), (236, 505), (232, 520), (205, 522), (170, 505), (30, 450)]
AREAS = {"bug": [(0, 545), (100, 535), (182, 575), (182, 606), (152, 613), (125, 652), (130, 690), (0, 690)],
         "trail": [(155, 612), (184, 607), (290, 640), (290, 725), (130, 700), (134, 645)],
         "hit": [(5, 280), (108, 275), (108, 340), (76, 362), (50, 402), (5, 402)],
         "swing": [(33, 418), (52, 418), (80, 452), (92, 452), (165, 505), (165, 520), (33, 520)]}


def main():
    kit, sticker = sys.argv[1:3]
    out = os.path.join(sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "clips"), "bug_squash")
    place = json.load(open(os.path.join(kit, "placement.json")))
    p, n, box = place["bug_squash"], place["stare"], json.load(open(os.path.join(out, "clip.json")))["box"]
    x0, y0 = box[0] + n["x"], box[1] + n["y"]
    C, K = bc.CANVAS, 1 / bc.OUT_SCALE

    def area(poly):
        m = Image.new("L", (C, C))
        ImageDraw.Draw(m).polygon([(x0 + x * K, y0 + y * K) for x, y in poly], fill=255)
        return np.asarray(m) > 0

    st = Image.open(sticker).convert("RGBA")
    st = st.resize((round(st.width * p["scale"]), round(st.height * p["scale"])), Image.LANCZOS)
    full = Image.new("RGBA", (C, C))
    full.paste(st, (p["x"], p["y"]))
    a = np.asarray(full).astype(float)
    ink = (a[..., 3] > 200) & ((a[..., :3].min(-1) < 225) | (np.ptp(a[..., :3], -1) > 18))      # not the white border

    her = Image.open(os.path.join(kit, "bug_squash", "2_bug_squash.png")).convert("RGB")
    green = np.asarray(her).astype(int)
    fig = green[..., 1] - np.maximum(green[..., 0], green[..., 2]) < 40
    hand = area(HAND) & fig
    lab, k = ni.label(hand)
    hand = lab == 1 + np.argmax(ni.sum(hand, lab, range(1, k + 1)))       # not the hair next to it

    def piece(mask, border=True):
        f = a.copy()
        f[..., 3] = 255 * np.clip(ni.gaussian_filter(mask.astype(float), .7) * 2 - .5, 0, 1)
        i = ni.distance_transform_edt(~mask, return_distances=False, return_indices=True)      # no foreign colour in the edge
        f[..., :3] = a[..., :3][i[0], i[1]]
        return bc.bordered(f) if border else f

    pieces = {"hand_back": piece(hand), "her": None, "hand": piece(hand, False)}
    rest = a.copy()                                       # the sticker without all these: her, and the dust at her foot
    cut = hand.copy()
    for name, poly in AREAS.items():
        m = area(poly) & ink & ~fig
        m = ni.binary_fill_holes(m)
        cut |= m
        pieces[name] = piece(m)
    def big(m, size):
        lab, k = ni.label(m)
        return np.isin(lab, 1 + np.where(ni.sum(m, lab, range(1, k + 1)) > size)[0])
    keep = big(ni.binary_opening(fig & ~cut), 5000) & fig                                      # her ...
    keep |= big(ink & ~fig & ~ni.binary_dilation(cut, iterations=4), 400)                      # ... and the dust
    near = ni.binary_dilation(cut, iterations=bc.BORDER + 6) & ~keep                           # the pieces' border goes too,
    edge = np.clip(bc.BORDER + .5 - ni.distance_transform_edt(~keep), 0, 1) * 255              # and hers is drawn anew there
    rest[near] = np.dstack([np.full((C, C, 3), 252.), edge])[near]
    pieces["her"] = rest

    boxes = {}
    for name, f in pieces.items():
        ys, xs = np.where(f[..., 3] > 8)
        b = [x0, y0, x0 + box[2], y0 + box[3]] if name == "her" else [xs.min() // 5 * 5 - 5, ys.min() // 5 * 5 - 5, xs.max() // 5 * 5 + 10, ys.max() // 5 * 5 + 10]
        im = Image.fromarray(np.clip(f[b[1]:b[3], b[0]:b[2]], 0, 255).astype(np.uint8), "RGBA").convert("RGBa")
        im = im.resize((round((b[2] - b[0]) * bc.OUT_SCALE), round((b[3] - b[1]) * bc.OUT_SCALE)), Image.LANCZOS).convert("RGBA")
        al = im.getchannel("A")
        im = im.convert("RGB").filter(ImageFilter.UnsharpMask(1.2, 70, 0))
        im.putalpha(al)
        im.save(os.path.join(out, "l_%s.webp" % name), quality=90, method=4)
        boxes[name] = [int(b[0] - n["x"]), int(b[1] - n["y"]), int(b[2] - b[0]), int(b[3] - b[1])]
    json.dump({"layers": boxes}, open(os.path.join(out, "loop.json"), "w"))
    print(boxes)


if __name__ == "__main__":
    main()
