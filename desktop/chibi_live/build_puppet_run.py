#!/usr/bin/env python3
"""The running poses as puppets, like build_puppet.py (whose notes hold here too), with whole arms that turn
at the shoulder, and the things she handles: laptop, fly swatter, button, the bug.

    python3 build_puppet_run.py <kit folder> [poses]

The kit's _m1.._m4/sheet_3.* hold body, head, hair behind her and arms, each complete, for typing,
bug_squash, ganbare and thumb_press (2 x 2); _a1, _a2 (see build_loop.py) the keys under her hands and
the button, up and pressed."""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ni

import build_clip as bc

C = bc.CANVAS
CLIPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clips")
# pixels of the kit's canvas; order: back to front
POSES = {
    "typing": dict(cell=0, order=["back", "ribbon", "body", "keys", "arm_l", "arm_r", "screen", "head"], neck=(790, 962), arm_l=(735, 985), arm_r=(938, 990),
                   split=[(0, 0), (752, 0), (752, 975), (712, 1112), (706, 1200), (0, 1200)], drawn=["arm_l", "arm_r"]),
    "bug_squash": dict(cell=1, order=["back", "ribbon", "body", "arm_l", "head"], neck=(668, 852), arm_l=(592, 925), over=("arm_l", 436)),
    "ganbare": dict(cell=2, order=["back", "ribbon", "body", "head", "arm_l", "arm_r"], neck=(794, 812), arm_l=(706, 872), arm_r=(962, 905), split=[(0, 0), (840, 0), (840, C), (0, C)]),
    "thumb_press": dict(cell=3, order=["back", "ribbon", "body", "button", "pressed", "arm_l", "head", "arm_r"], neck=(718, 868), arm_l=(596, 905), arm_r=(905, 1030),
                        split=[(0, 0), (760, 0), (760, C), (0, C)]),
}
# pixels of end.webp
SCREEN = [(96, 437), (252, 447), (262, 453), (292, 556), (288, 570), (268, 569), (142, 549)]
KEYS = [(262, 515), (285, 512), (366, 538), (362, 550), (290, 571), (272, 566)]
BUTTON = [(112, 625), (150, 590), (160, 545), (200, 535), (330, 535), (352, 560), (352, 590), (386, 605), (388, 640), (355, 708), (110, 672)]
FLASH = [(60, 395), (225, 395), (262, 470), (262, 540), (425, 530), (425, 620), (345, 600), (180, 600), (140, 620), (60, 600)]
PIECES = {"bug": [(0, 545), (100, 535), (182, 575), (182, 606), (152, 613), (125, 652), (130, 690), (0, 690)],
          "trail": [(155, 612), (184, 607), (290, 640), (290, 725), (130, 700), (134, 645)],
          "hit": [(5, 280), (108, 275), (108, 340), (76, 362), (50, 402), (5, 402)],
          "swing": [(33, 418), (52, 418), (80, 452), (92, 452), (165, 505), (165, 520), (33, 520)]}


def build(kit, pose):
    P, out = POSES[pose], os.path.join(CLIPS, pose)
    place = json.load(open(os.path.join(kit, "placement.json")))
    p, n, box = place[pose], place["stare"], json.load(open(os.path.join(out, "clip.json")))["box"]
    ex, ey, K = box[0] + n["x"], box[1] + n["y"], 1 / bc.OUT_SCALE

    def poly(pts, end=False, size=C, off=0):
        m = Image.new("L", (size, size))
        ImageDraw.Draw(m).polygon([(ex + x * K + off, ey + y * K + off) if end else (x, y) for x, y in pts], fill=255)
        return np.asarray(m) > 0

    def sheet(name, i):
        f = bc.key(bc.cut(bc.find_sheet(os.path.join(kit, name), "sheet_3"))[i])
        return f[..., 3] > 127, f[..., :3]

    def grown(rgb, ok, by):
        d, i = ni.distance_transform_edt(~ok, return_indices=True)
        return d <= by, rgb[i[0], i[1]]

    blur = lambda c: ni.gaussian_filter(c, (2, 2, 0))
    O = bc.key(Image.open(os.path.join(kit, pose, "2_%s.png" % pose)).convert("RGB"))
    om, oc = O[..., 3] > 127, O[..., :3]
    ob = blur(oc)
    r, g, b = oc[..., 0], oc[..., 1], oc[..., 2]
    orange = (r - b > 95) & (r > g + 25)
    parts = dict(zip(("body", "head", "back", "arm"), (sheet("_m%d" % k, P["cell"]) for k in (1, 2, 3, 4))))
    am, ac = parts.pop("arm")
    if "split" in P:
        left = poly(P["split"])
        parts["arm_l"], parts["arm_r"] = (am & left, ac), (am & ~left, ac)
    else:
        parts["arm_l"] = (am, ac)
    parts["ribbon"] = (np.zeros((C, C), bool), oc)
    gone = np.zeros((C, C), bool)                                          # where the picture shows what is now a layer of its own
    if pose == "typing":
        lift = [sheet("_a1", 0), sheet("_a1", 1)]                          # the left, the right hand lifted
        skin = lambda c: (c[..., 0] > 205) & (c[..., 0] - c[..., 2] > 34) & (c[..., 0] - c[..., 2] < 120)
        kc = oc.copy()
        for m, c in lift:
            use = skin(kc) & ~skin(c)
            kc[use] = c[use]
        parts["screen"], parts["keys"] = (poly(SCREEN, True) & om, oc), (poly(KEYS, True) & om & ~poly(SCREEN, True), kc)
    if pose == "thumb_press":
        up, down = sheet("_a2", 2), sheet("_a2", 3)
        zone = poly(BUTTON, True)
        flesh = lambda c: (c[..., 2] > 128)                                # hand and cuff, and the pale flashes
        parts["button"] = (zone & up[0], up[1])
        parts["pressed"] = (zone & down[0], down[1])
        gone = poly(FLASH, True) | ni.binary_dilation(zone, iterations=12) | ni.binary_dilation(parts["arm_l"][0], iterations=10)

    order = P["order"]
    rank = {w: i + 1 for i, w in enumerate(order)}
    who = np.zeros((C, C), int)
    todo = om & ~gone
    for w in reversed(order):                                              # from the front: whose drawing agrees with the picture?
        if w in ("ribbon", "pressed"):
            continue
        m, c = parts[w]
        ok = m & todo & (who == 0) & (np.abs(ob - blur(c)).max(-1) < (70 if w.startswith("arm") or w in ("screen", "keys") else 52))
        who[ok] = rank[w]
    left_over = todo & (who == 0)
    side = np.arange(C)[None, :] > P["neck"][0] + 90
    who[left_over] = np.select([parts["head"][0] & orange, parts["body"][0] & ~orange, orange, side & (np.arange(C)[:, None] < P["neck"][1] + 190)],
                               [rank["head"], rank["body"], rank["back"], rank["ribbon"]], rank["back"])[left_over]
    votes = np.stack([ni.uniform_filter((who == w).astype(float), 9) * (1 if w else 0) for w in range(len(order) + 1)])
    who = np.where(todo, np.where(votes.max(0) > .55, votes.argmax(0), who), 0)
    lab, k = ni.label(ni.binary_dilation(who == rank["ribbon"], iterations=4))
    if k:
        big = lab == 1 + np.argmax(ni.sum(lab > 0, lab, range(1, k + 1)))
        who[(who == rank["ribbon"]) & ~big] = rank["back"]
    for w in reversed(order):                                              # no picture there: the frontmost drawing
        if w not in ("ribbon", "pressed"):
            who[(who == 0) & gone & parts[w][0]] = -rank[w]
    top = np.abs(who)

    st = Image.open(os.path.join(kit, "stickers", pose + ".png")).convert("RGBA")
    st = st.resize((round(st.width * p["scale"]), round(st.height * p["scale"])), Image.LANCZOS)
    full = Image.new("RGBA", (C + 400, C + 400))
    full.paste(st, (p["x"] + 200, p["y"] + 200))
    e = np.asarray(full).astype(float)
    ink = (e[..., 3] > 200) & ((e[..., :3].min(-1) < 225) | (np.ptp(e[..., :3], -1) > 18))
    lab, k = ni.label(ink & ~ni.binary_dilation(np.pad(om, 200), iterations=2))
    size = ni.sum(lab > 0, lab, range(k + 1))
    fx = np.isin(lab, np.where(size > 120)[0]) & (lab > 0)
    fx |= ni.binary_fill_holes(ni.binary_closing(fx, iterations=14 if pose == "typing" else 5)) & (e[..., 3] > 200) & ~np.pad(om, 200)       # steam is white inside
    under = ni.binary_dilation(fx, iterations=bc.BORDER)[200:-200, 200:-200]
    for f in os.listdir(out):
        if f.startswith("p_"):
            os.remove(os.path.join(out, f))
    layers = []

    def put(name, mask, rgb, part, pad=0):
        mask = ni.binary_opening(mask, iterations=1)
        d, col = grown(rgb, mask, 3)
        a = 255 * np.clip(ni.gaussian_filter(mask.astype(float), .7) * 2 - .5, 0, 1)
        ys, xs = np.where(a > 8)
        x0, y0 = max(xs.min() // 5 * 5 - 5, 0), max(ys.min() // 5 * 5 - 5, 0)
        x1, y1 = min(xs.max() // 5 * 5 + 10, mask.shape[1]), min(ys.max() // 5 * 5 + 10, mask.shape[0])
        im = Image.fromarray(np.dstack([col, a])[y0:y1, x0:x1].clip(0, 255).astype(np.uint8), "RGBA").convert("RGBa")
        im.resize((round((x1 - x0) * bc.OUT_SCALE), round((y1 - y0) * bc.OUT_SCALE)), Image.LANCZOS).convert("RGBA").save(
            os.path.join(out, "p_%s.webp" % name), quality=92, method=4, exact=True)
        layers.append(dict(name=name, part=part, box=[int(x0 - pad - n["x"]), int(y0 - pad - n["y"]), int(x1 - x0), int(y1 - y0)]))

    arms = np.zeros((C, C), bool)
    for w in order:
        if w.startswith("arm"):
            arms |= ni.binary_dilation(top == rank[w], iterations=7)
    bows = ni.binary_dilation(top == rank["ribbon"], iterations=12)
    for w in order:
        m, c = parts[w]
        mine = who == rank[w]
        if w == "back":
            mine &= ~(m & bows)                                            # nor of the ribbon's
        if w == "ribbon":
            if mine.sum() < 2000:
                continue
            m = ni.binary_opening(mine, iterations=2)
            up = ni.binary_dilation(m, iterations=30) & (top == rank["head"])
            put(w, m | up, np.where(m[..., None], oc, grown(oc, m, 40)[1]), "head")
            continue
        if w in ("button", "pressed", "keys", "screen"):
            put(w, m, c, w)
            continue
        if w in P.get("drawn", ()):
            put(w, m, c, w)
            continue
        if w in ("back", "head", "body"):
            mine &= ~(m & arms & (rank[w] < max(rank[x] for x in order if x.startswith("arm"))))       # no trace of an arm's outline
        shape = mine | (m & ((top >= rank[w]) | (~om & under)))
        if w.startswith("arm"):
            shape = m & (mine | (top >= rank[w]) | ~om) | mine
        shape = (ni.binary_fill_holes(shape) & (shape | (top > rank[w]))) | mine
        soft = np.clip(ni.gaussian_filter(mine.astype(float), 1.2) * 2 - 1, 0, 1)[..., None]
        col = oc * soft + np.where(m[..., None], c, grown(oc, mine, 60)[1]) * (1 - soft)
        put(w, shape, col, w)
        if w == "head" and "over" in P:                                    # the fist and what it holds pass in front of her face
            arm, x = P["over"]
            l = next(l for l in layers if l["name"] == arm)
            im = Image.open(os.path.join(out, "p_%s.webp" % arm)).convert("RGBA")
            cut = round((x - n["x"] - l["box"][0]) * bc.OUT_SCALE)
            im.crop((0, 0, cut, im.height)).save(os.path.join(out, "p_fist.webp"), quality=92, method=4, exact=True)
            layers.append(dict(name="fist", part=arm, box=[l["box"][0], l["box"][1], round(cut * K), l["box"][3]]))
    x = fx.copy()
    if pose == "bug_squash":
        for name, pts in PIECES.items():
            m = poly(pts, True, C + 400, 200) & x
            x &= ~m
            put(name, ni.binary_fill_holes(m), e[..., :3], name, 200)
    if pose == "thumb_press":                                              # the burst around the button, seen at a hit
        drawn = np.zeros((C, C, 3))
        for w in order:
            if w not in ("ribbon", "pressed"):
                drawn[parts[w][0]] = parts[w][1][parts[w][0]]
        pale = (r > 228) & (g > 150) & (r - b > 24) & (np.abs(oc - drawn).max(-1) > 40)
        m = pale & poly(FLASH, True) & om & ~parts["arm_l"][0] & ~poly(BUTTON, True)
        m = ni.binary_opening(ni.binary_closing(m, iterations=3), iterations=2)
        put("flash", m, oc, "flash")
        layers.insert(next(i for i, l in enumerate(layers) if l["name"] == "button"), layers.pop())
    lab, k = ni.label(ni.binary_dilation(x, iterations=6))
    for j in range(1, k + 1):
        m = (lab == j) & x
        if m.sum() > 150:
            put("spark%d" % j, m, e[..., :3], "fx", 200)
    joint = lambda q: [int(q[0] - n["x"]), int(q[1] - n["y"])]
    J = {j: joint(P[j]) for j in ("neck", "arm_l", "arm_r") if j in P}
    json.dump(dict(layers=layers, feet=joint((768, bc.GROUND)), **J), open(os.path.join(out, "puppet.json"), "w"))
    pal = np.array([[0, 0, 0], [90, 60, 200], [240, 240, 90], [80, 200, 90], [230, 80, 80], [240, 150, 40], [80, 220, 230], [250, 250, 250], [200, 90, 220]])
    Image.fromarray(pal[top].astype(np.uint8)).resize((512, 512), 0).save(os.path.join(kit, "work", "who_%s.png" % pose))
    return pose, [l["name"] for l in layers]


if __name__ == "__main__":
    todo = sys.argv[2:] or list(POSES)
    with ProcessPoolExecutor(4) as pool:
        for line in pool.map(build, [sys.argv[1]] * len(todo), todo):
            print(*line)
