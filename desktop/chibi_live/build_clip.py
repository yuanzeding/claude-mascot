#!/usr/bin/env python3
"""Turn a sheet of 4 in-between frames (neutral pose -> a sticker's pose) into a clip of the live chibi.

    python3 build_clip.py <kit folder> <pose> <full-size sticker .png> [output folder]

The kit folder holds placement.json (where the neutral sticker and each pose sit on a shared square
canvas: scale, x, y) and <pose>/sheet.png|jpg|jpeg|webp, a 2 x 2 grid on flat green, read left to
right, top to bottom. An optional second sheet, <pose>/sheet_2.*, holds four more: A and B between
frames 1 and 2 (at 1/3 and 2/3), C halfway between 2 and 3, D halfway between 3 and 4.
Output: clips/<pose>/1..4.webp (or 1..8), end.webp (the sticker itself, with its effects)
and clip.json (their common box in pixels of the neutral sticker). Image models let her grow or
shrink a little from frame to frame: her head is measured in frame 1 against the kit's
1_neutral.png, in frame 4 against <pose>/2_<pose>.png and between the frames, and each frame is
scaled (about the ground line) and shifted to undo that. numpy, scipy, scikit-image, Pillow.
"""
import json
import os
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
    """The figure over the stickers' white border (small gaps between curls are white too)."""
    d = ni.distance_transform_edt(fig[..., 3] < 128)
    closed = ni.distance_transform_edt(d < 24) - 24
    w = np.maximum(np.clip(BORDER + .5 - d, 0, 1), np.clip(closed + .5, 0, 1))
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


def corrections_2(cells, more, fix):
    """The same for the second sheet: each new frame's head against its neighbours'."""
    jobs = [(0, 1, 1 / 3), (0, 1, 2 / 3), (1, 2, 1 / 2), (2, 3, 1 / 2)]
    with ThreadPoolExecutor(8) as ex:
        m = list(ex.map(lambda a: match_head(*a), [(cells[k], more[i], head_box(cells[k]))
                                                  for i, (a, b, _) in enumerate(jobs) for k in (a, b)]))
    out = []
    for i, (a, b, t) in enumerate(jobs):
        ra, rb = m[2 * i], m[2 * i + 1]
        r, k = max((ra, a), (rb, b))                   # the neighbour that matches better
        mid = fix[a][0] + (fix[b][0] - fix[a][0]) * t
        s = fix[k][0] / r[1] if r[0] >= MIN_SCORE else mid
        out.append((min(max(s, mid * .93), mid * 1.07), fix[a][1] + (fix[b][1] - fix[a][1]) * t))
        print("frame %s: head against frame %d %.2f, size %.2f" % ("ABCD"[i], k + 1, r[0], r[1]))
    return out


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
    sheet, sheet_2 = (find_sheet(os.path.join(kit, pose), n) for n in ("sheet", "sheet_2"))
    if not sheet:
        sys.exit("no sheet.png / .jpeg / .jpg / .webp in %s" % os.path.join(kit, pose))
    cells = cut(sheet)
    fix = corrections(Image.open(os.path.join(kit, "1_neutral.png")).convert("RGB"),
                      Image.open(os.path.join(kit, pose, "2_%s.png" % pose)).convert("RGB"), cells)
    if sheet_2:
        more = cut(sheet_2)
        f2 = corrections_2(cells, more, fix)
        order = [(0, 0), (1, 0), (1, 1), (0, 1), (1, 2), (0, 2), (1, 3), (0, 3)]      # 1 A B 2 C 3 D 4
        cells, fix = [(cells, more)[s][i] for s, i in order], [(fix, f2)[s][i] for s, i in order]
    print("corrections (scale, shift in px):", [(round(s, 2), round(d)) for s, d in fix])

    def frame(i):
        s, d = fix[i]                 # out(x, y) = in(MID + (x - MID - d) / s, GROUND + (y - GROUND) / s)
        cell = cells[i].transform((CANVAS, CANVAS), Image.AFFINE,
                                  (1 / s, 0, MID - (MID + d) / s, 0, 1 / s, GROUND - GROUND / s),
                                  Image.BICUBIC, fillcolor=(0, 255, 0))
        return bordered(key(cell))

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
    json.dump({"box": [int(x0 - n["x"]), int(y0 - n["y"]), int(x1 - x0), int(y1 - y0)], "frames": len(cells)},
              open(os.path.join(out, "clip.json"), "w"))
    print("wrote %s: %s" % (out, {f: os.path.getsize(os.path.join(out, f)) // 1024 for f in sorted(os.listdir(out))}))


if __name__ == "__main__":
    main()
