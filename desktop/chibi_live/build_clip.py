#!/usr/bin/env python3
"""Turn a sheet of 4 in-between frames (neutral pose -> a sticker's pose) into a clip of the live chibi.

    python3 build_clip.py <kit folder> <pose> <full-size sticker .png> [output folder]

The kit folder holds placement.json (where the neutral sticker and each pose sit on a shared square
canvas: scale, x, y) and <pose>/sheet.png|jpg|jpeg|webp, a 2 x 2 grid on flat green, read left to
right, top to bottom. More in-between frames may come from sheet_2.*, sheet_3.* ...; then
<pose>/order.txt lists the frames to play as sheet.cell, e.g. "1.1 2.1 1.2 1.3 1.4" (sheet 1 holds
the four main ones, in this order); "3.1=" says that this frame is already in the kit's place and
size, as frames made from corrected ones are, and is not measured again;
"1.2+60" moves the frame 60 canvas pixels to the right after that ("-60": left). Output: clips/<pose>/1..n.webp, end.webp (the sticker itself, with its effects)
and clip.json (their common box in pixels of the neutral sticker, and the pace of the steps). Image models let her grow or
shrink a little from frame to frame: her head is measured in frame 1 against the kit's
1_neutral.png, in frame 4 against <pose>/2_<pose>.png and between the frames, and each frame is
scaled (about the ground line) and shifted to undo that; then her height is evened out over all of them. numpy, scipy, scikit-image, Pillow.
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as ni
from skimage.feature import match_template

CANVAS, BORDER, OUT_SCALE = 1536, 17, 0.6
GROUND, MID = 1440, CANVAS / 2       # the kit's ground line and centre
MIN_SCORE = 0.6                      # a head match below this is not used


def key(cell):
    """RGB cell on green -> RGBA figure: greenness to alpha, no green left in the edge pixels."""
    a = np.asarray(cell.convert("RGB")).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    spill = g - np.maximum(r, b)                       # 255 on the background, <= 0 on her
    solid = spill < 40
    lab, n = ni.label(solid)
    size = ni.sum(solid, lab, range(n + 1))
    solid = np.isin(lab, np.where(size > 200)[0]) & (lab > 0)      # her and her props, no specks
    core = ni.binary_erosion(solid, iterations=1)      # the outermost pixel is mixed with green (JPEG)
    i = ni.distance_transform_edt(~core, return_distances=False, return_indices=True)
    rgb = a[i[0], i[1]]
    rgb[..., 1] = np.minimum(rgb[..., 1], np.maximum(rgb[..., 0], rgb[..., 2]))
    alpha = np.clip(ni.gaussian_filter(core.astype(float), 0.7) * 2 - 0.35, 0, 1)
    return np.dstack([rgb, 255 * alpha])


def bordered(fig):
    """The figure over the stickers' white border. What she encloses is white too (gaps between curls,
    a lens), or it would flicker from frame to frame; only between the ankles the stickers are open."""
    d = ni.distance_transform_edt(fig[..., 3] < 128)
    closed = ni.distance_transform_edt(d < 24) - 24
    w = np.maximum(np.clip(BORDER + .5 - d, 0, 1), np.clip(closed + .5, 0, 1))
    holes = ni.binary_fill_holes(w > .5) & (w <= .5)
    holes[GROUND - 130:] = False
    w = np.maximum(w, ni.binary_dilation(holes, iterations=2))
    f = fig[..., 3] / 255
    out = np.zeros_like(fig)
    al = f + w * (1 - f)
    out[..., :3] = (fig[..., :3] * f[..., None] + 252 * (w * (1 - f))[..., None]) / np.maximum(al, 1e-6)[..., None]
    out[..., 3] = 255 * al
    return out


def head_box(im):
    """Where her head is: the upper part of the figure, without the outer hair."""
    a = np.asarray(im).astype(int)
    ys, xs = np.where(a[..., 1] - np.maximum(a[..., 0], a[..., 2]) < 40)
    w, h = xs.max() - xs.min(), ys.max() - ys.min()
    return [int(v) for v in (xs.min() + .24 * w, ys.min() + .02 * h, xs.min() + .82 * w, ys.min() + .47 * h)]


def match_head(ref, im, box, q=6):
    """(score, scale, x, y): the size of ref's head in `im` relative to ref, and its centre there."""
    small = lambda i: np.asarray(i.convert("L").resize((i.width // q, i.height // q), Image.BOX)).astype(float)
    t, G = ref.crop(box), small(im)

    def at(s):
        T = small(t.resize((int(t.width * s), int(t.height * s)), Image.BICUBIC))
        r = match_template(G, T)
        y, x = np.unravel_index(r.argmax(), r.shape)
        return float(r.max()), float(s), (x + T.shape[1] / 2) * q, (y + T.shape[0] / 2) * q
    best = max(at(s) for s in np.arange(.80, 1.27, .03))                      # coarse, then fine
    return max([best] + [at(best[1] + d) for d in (-.02, -.01, .01, .02)])


def corrections(neutral, end, cells):
    """[(scale, dx)] per frame that bring her to the size and place of the two key poses."""
    bn, be, b2, b3 = head_box(neutral), head_box(end), head_box(cells[0]), head_box(cells[3])
    with ThreadPoolExecutor(4) as ex:
        m = list(ex.map(lambda a: match_head(*a), [(neutral, cells[0], bn), (cells[0], cells[1], b2),
                                                  (cells[3], cells[2], b3), (end, cells[3], be)]))
    print("head matches (score, size): frame1/neutral %.2f %.2f, frame2/frame1 %.2f %.2f, "
          "frame3/frame4 %.2f %.2f, frame4/end %.2f %.2f" % tuple(v for r in m for v in r[:2]))
    s1 = m[0][1] if m[0][0] >= MIN_SCORE else 1.0
    s4 = m[3][1] if m[3][0] >= MIN_SCORE else 1.0
    s2 = s1 * m[1][1] if m[1][0] >= MIN_SCORE else s1 + (s4 - s1) / 3
    s3 = s4 * m[2][1] if m[2][0] >= MIN_SCORE else s1 + (s4 - s1) * 2 / 3
    shift = lambda r, b, s: ((b[0] + b[2]) / 2 - (MID + (r[2] - MID) / s)) if r[0] >= MIN_SCORE else 0.0
    d1, d4 = shift(m[0], bn, s1), shift(m[3], be, s4)
    return [(1 / s, d1 + (d4 - d1) * i / 3) for i, s in enumerate((s1, s2, s3, s4))]


def corrections_more(cells, fix, order, sheets, aligned):
    """The same for frames of further sheets: each one's head against its neighbours of sheet 1.
    order: [(sheet, cell)] in playing order; returns [(scale, dx)] in that order."""
    first = [k for k, (s, _) in enumerate(order) if s == 1]
    jobs = []
    for k, (s, c) in enumerate(order):
        if s != 1 and k not in aligned:
            a, b = max([f for f in first if f < k], default=first[0]), min([f for f in first if f > k], default=first[-1])
            jobs.append((k, order[a][1], order[b][1], (k - a) / (b - a) if b > a else 0))
    with ThreadPoolExecutor(8) as ex:
        m = list(ex.map(lambda q: match_head(*q), [(cells[n], sheets[order[k][0]][order[k][1]], head_box(cells[n]))
                                                  for k, a, b, _ in jobs for n in (a, b)]))
    out = {k: fix[c] if s == 1 else (1.0, 0.0) for k, (s, c) in enumerate(order) if s == 1 or k in aligned}
    for i, (k, a, b, t) in enumerate(jobs):
        r, n = max((m[2 * i], a), (m[2 * i + 1], b))    # the neighbour that matches better
        mid = fix[a][0] + (fix[b][0] - fix[a][0]) * t
        s = fix[n][0] / r[1] if r[0] >= MIN_SCORE else mid
        out[k] = (min(max(s, mid * .93), mid * 1.07), fix[a][1] + (fix[b][1] - fix[a][1]) * t)
        print("frame %d.%d: head against frame %d %.2f, size %.2f" % (order[k][0], order[k][1] + 1, n + 1, r[0], r[1]))
    return [out[k] for k in range(len(order))]


def height(im):
    """How far the crown of her head is above the ground line."""
    a = np.asarray(im).astype(int)
    m = a[..., 1] - np.maximum(a[..., 0], a[..., 2]) < 40
    x0, _, x1, _ = head_box(im)
    w = (x1 - x0) // 4
    return GROUND - int(np.where(m[:, x0 + w:x1 - w].sum(1) > 12)[0].min())


def even(heights):
    """Scale per frame that evens out how her height changes from the neutral pose (first) to the
    sticker (last): frames of different sheets differ by a few percent, which looks like a wobble."""
    h = np.array(heights, float)
    g = h.copy()
    for _ in range(3):
        g[1:-1] = (g[:-2] + 2 * g[1:-1] + g[2:]) / 4
    return np.clip(g / h, .965, 1.035)[1:-1]


def pace(frames):
    """The share of time of each step, neutral -> 1 -> ... -> sticker (mean 1): more change, more time."""
    small = [np.asarray(Image.fromarray(np.clip(f, 0, 255).astype(np.uint8), "RGBA").convert("RGBa").resize((256, 256), Image.BOX)).astype(int)
             for f in frames]
    d = [np.mean(np.abs(a - b).max(-1) > 40) for a, b in zip(small, small[1:])]
    d = np.clip(np.array(d) / np.mean(d), .55, 1.6)
    return [round(float(v), 2) for v in d / d.mean()]


def find_sheet(folder, name):
    return next((p for e in ("png", "jpeg", "jpg", "webp") for p in [os.path.join(folder, name + "." + e)]
                 if os.path.exists(p)), None)


def cut(path):
    """The 4 cells of a sheet, as canvases."""
    sh = Image.open(path).convert("RGB")
    cw, ch = sh.width // 2, sh.height // 2
    return [sh.crop((i % 2 * cw, i // 2 * ch, i % 2 * cw + cw, i // 2 * ch + ch)).resize((CANVAS, CANVAS), Image.LANCZOS)
            for i in range(4)]


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    kit, pose, sticker = sys.argv[1:4]
    out = os.path.join(sys.argv[4] if len(sys.argv) > 4 else
                       os.path.join(os.path.dirname(os.path.abspath(__file__)), "clips"), pose)
    place = json.load(open(os.path.join(kit, "placement.json")))
    sheet = find_sheet(os.path.join(kit, pose), "sheet")
    if not sheet:
        sys.exit("no sheet.png / .jpeg / .jpg / .webp in %s" % os.path.join(kit, pose))
    cells = cut(sheet)
    keys = [Image.open(os.path.join(kit, *f)).convert("RGB") for f in (("1_neutral.png",), (pose, "2_%s.png" % pose))]
    fix = corrections(*keys, cells)
    order_file = os.path.join(kit, pose, "order.txt")
    if os.path.exists(order_file):
        words = open(order_file).read().split()
        parsed = [re.fullmatch(r"(\d+)\.(\d)(=?)([+-]\d+)?", w) for w in words]
        if None in parsed:
            sys.exit("order.txt: cannot read " + words[parsed.index(None)])
        aligned = {k for k, m in enumerate(parsed) if m[3]}
        order = [(int(m[1]), int(m[2]) - 1) for m in parsed]
        if [c for s, c in order if s == 1] != [0, 1, 2, 3]:
            sys.exit("order.txt must hold 1.1 1.2 1.3 1.4 in this order")
        sheets = {s: cells if s == 1 else cut(find_sheet(os.path.join(kit, pose), "sheet_%d" % s)) for s in {s for s, _ in order}}
        fix = corrections_more(cells, fix, order, sheets, aligned)
        fix = [(s, d + int(m[4] or 0)) for (s, d), m in zip(fix, parsed)]
        cells = [sheets[s][c] for s, c in order]
    def placed(i, s, d):              # out(x, y) = in(MID + (x - MID - d) / s, GROUND + (y - GROUND) / s)
        return cells[i].transform((CANVAS, CANVAS), Image.AFFINE,
                                  (1 / s, 0, MID - (MID + d) / s, 0, 1 / s, GROUND - GROUND / s),
                                  Image.BICUBIC, fillcolor=(0, 255, 0))
    hs = [height(keys[0])] + [height(placed(i, *f)) for i, f in enumerate(fix)] + [height(keys[1])]
    ev = even(hs)
    fix = [(f[0] * e, f[1]) for f, e in zip(fix, ev)]
    print("heights:", hs, "evened by", [round(float(e), 3) for e in ev])
    print("corrections (scale, shift in px):", [(round(s, 2), round(d)) for s, d in fix])

    def frame(i):
        return bordered(key(placed(i, *fix[i])))

    p = place[pose]
    st = Image.open(sticker).convert("RGBA")
    st = st.resize((round(st.width * p["scale"]), round(st.height * p["scale"])), Image.LANCZOS)
    end = Image.new("RGBA", (CANVAS, CANVAS))
    end.paste(st, (p["x"], p["y"]))
    with ThreadPoolExecutor(4) as ex:
        frames = list(ex.map(frame, range(len(cells))))
    frames.append(np.asarray(end).astype(float))
    ys, xs = np.where(np.max([f[..., 3] for f in frames], 0) > 8)
    x0, y0 = xs.min() // 10 * 10, ys.min() // 10 * 10
    x1, y1 = min(CANVAS, -(-xs.max() // 10) * 10), min(CANVAS, -(-ys.max() // 10) * 10)
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):                           # frames of an earlier, longer clip
        if f[:-5].isdigit() and int(f[:-5]) > len(cells):
            os.remove(os.path.join(out, f))

    def save(k):
        im = Image.fromarray(np.clip(frames[k][y0:y1, x0:x1], 0, 255).astype(np.uint8), "RGBA").convert("RGBa")
        im = im.resize((round((x1 - x0) * OUT_SCALE), round((y1 - y0) * OUT_SCALE)), Image.LANCZOS).convert("RGBA")
        a = im.getchannel("A")                         # a little sharpening, for what the scaling softens
        im = im.convert("RGB").filter(ImageFilter.UnsharpMask(1.2, 70, 0))
        im.putalpha(a)
        im.save(os.path.join(out, "%s.webp" % ("end" if k == len(cells) else k + 1)), quality=90, method=4)
    with ThreadPoolExecutor(5) as ex:
        list(ex.map(save, range(len(frames))))
    n = place["stare"]
    plain = [bordered(key(im)) for im in keys]
    steps = pace([plain[0]] + frames[:-1] + [plain[1]])
    json.dump({"box": [int(x0 - n["x"]), int(y0 - n["y"]), int(x1 - x0), int(y1 - y0)], "frames": len(cells), "pace": steps},
              open(os.path.join(out, "clip.json"), "w"))
    print("wrote %s: %s" % (out, {f: os.path.getsize(os.path.join(out, f)) // 1024 for f in sorted(os.listdir(out))}))


if __name__ == "__main__":
    main()
