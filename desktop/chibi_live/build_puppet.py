#!/usr/bin/env python3
"""Takes the pictures of the thinking poses apart into whole layers that turn about real joints (web/loops.js,
Rig.drawPuppet): hair behind her, ribbon, foot, body, hand, cuff, head, and the effects beside her.

    python3 build_puppet.py <kit folder> [poses]

The kit's _l1, _l2, _l3/sheet_3.* hold her body, her head and the hair behind her, each drawn complete, for
neutral, thinking_cloud, side_eye and idea (2 x 2). What is visible in the pose's own picture is taken from
it, the drawn parts only fill what it hides, so the layers at rest are that picture. Writes
clips/<pose>/p_<layer>.webp and puppet.json: boxes and joints in pixels of the neutral sticker, back to
front. No white border: the player draws it around the whole."""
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
# pixels of the kit's canvas; hand: its outline, drawn a little wide; wrist, ankle, neck: where it turns;
# cuff: where the sleeve lies over the hand; foot: the part below the sock
POSES = {
    "thinking_cloud": dict(cell=1, neck=(775, 765), wrist=(655, 838), ankle=(748, 1318),
        hand=[(700, 661), (712, 672), (711, 692), (697, 722), (716, 738), (721, 760), (713, 788), (697, 802), (694, 818), (610, 818), (610, 795), (628, 750), (662, 700), (688, 668)],
        cuff=[(560, 770), (720, 770), (720, 930), (560, 930)],
        foot=[(690, 1318), (745, 1324), (798, 1318), (792, 1352), (772, 1400), (722, 1452), (606, 1452), (614, 1396), (636, 1364), (660, 1326)],
        fx={"cloud": (-190, -190, 578, 452), "sparks": None}),
    "side_eye": dict(cell=2, neck=(757, 832), wrist=(676, 892), ankle=(778, 1342),
        hand=[(660, 802), (680, 784), (700, 777), (722, 781), (728, 800), (717, 816), (723, 840), (713, 853), (702, 864), (698, 884), (648, 884), (646, 860), (654, 825)],
        cuff=[(600, 840), (725, 840), (725, 960), (600, 960)],
        foot=[(733, 1342), (770, 1346), (806, 1330), (816, 1345), (838, 1400), (842, 1432), (800, 1444), (758, 1442), (744, 1400)],
        fx={"sparks": None}),
    "idea": dict(cell=3, neck=(767, 842), wrist=(500, 872), ankle=(672, 1262),
        hand=[(430, 700), (446, 688), (463, 700), (489, 752), (510, 762), (522, 790), (520, 820), (524, 852), (482, 866), (453, 846), (422, 816), (416, 795), (434, 765), (450, 760)],
        cuff=[(425, 800), (580, 800), (580, 930), (425, 930)],
        foot=[(616, 1240), (640, 1218), (664, 1238), (668, 1264), (704, 1274), (698, 1300), (692, 1352), (650, 1364), (622, 1332), (616, 1290)],
        fx={"bulb": (-190, -190, 490, 626), "sparks": None}),
}


def sheet(kit, n, i):
    im = bc.cut(bc.find_sheet(os.path.join(kit, n), "sheet_3"))[i]
    f = bc.key(im)
    return f[..., 3] > 127, f[..., :3]


def poly(pts):
    m = Image.new("L", (C, C))
    ImageDraw.Draw(m).polygon(pts, fill=255)
    return np.asarray(m) > 0


def grown(rgb, ok, by):
    """The colours of `ok`, continued outwards by `by` pixels."""
    d, i = ni.distance_transform_edt(~ok, return_indices=True)
    return d <= by, rgb[i[0], i[1]]


def build(kit, pose):
    P, out = POSES[pose], os.path.join(CLIPS, pose)
    place = json.load(open(os.path.join(kit, "placement.json")))
    p, n = place[pose], place["stare"]
    O = bc.key(Image.open(os.path.join(kit, pose, "2_%s.png" % pose)).convert("RGB"))
    om, oc = O[..., 3] > 127, O[..., :3]
    body, head, back = (sheet(kit, "_l%d" % k, P["cell"]) for k in (1, 2, 3))
    near = lambda c: np.abs(ni.gaussian_filter(oc, (2, 2, 0)) - ni.gaussian_filter(c, (2, 2, 0))).max(-1)
    r, g, b = oc[..., 0], oc[..., 1], oc[..., 2]
    orange = (r - b > 95) & (r > g + 25)

    hand = poly(P["hand"]) & om
    skin = (r > 205) & (r - b > 22) & (r - b < 120) & (g > 140)
    low = poly(P["cuff"]) & (near(body[1]) < 30) & body[0]                 # the cuff in front of the hand
    dark = (g < 192) & ~((r > 225) & (b < 85)) & ~(orange & (r > 190))
    flesh = ni.binary_erosion(skin & hand, iterations=1)                   # inside its outline, which parts it from the cheek
    lab, k = ni.label(flesh)
    flesh = np.isin(lab, 1 + np.where(ni.sum(flesh, lab, range(1, k + 1)) > 420)[0])      # fist and finger; slivers of cheek are smaller
    flesh = ni.binary_dilation(flesh, iterations=1)
    rim = ni.binary_dilation(flesh, iterations=6) & hand & dark & ~low
    hand = ni.binary_fill_holes(ni.binary_closing(flesh | rim, iterations=3)) & om

    # whose is each visible pixel?  0 none, 1 hair behind, 2 ribbon, 3 body, 4 head, 5 hand
    dh, db, dk = [np.where(m, near(c), 999) for m, c in (head, body, back)]
    who = np.zeros((C, C), int)
    hair_zone = head[0] & (orange | (dh < 45))
    who[om] = np.select([hair_zone & (dh <= np.minimum(db, 60)), body[0] & (db < 60) & ~(orange & (dh < db)), head[0] & orange, body[0] & ~orange, orange],
                        [4, 3, 4, 3, 1], 0)[om]
    who[om & (who == 0)] = np.where(np.arange(C)[None, :] > P["neck"][0] + 60, 2, 1)[0][np.where(om & (who == 0))[1]]
    votes = np.stack([ni.uniform_filter((who == w).astype(float), 9) * (1 if w else 0) for w in range(6)])
    smooth = votes.argmax(0)
    who = np.where(om, np.where(votes.max(0) > .55, smooth, who), 0)
    who[hand] = 5
    lab, k = ni.label(ni.binary_dilation(who == 2, iterations=4))                     # white gaps between curls are no ribbon
    big = lab == 1 + np.argmax(ni.sum(lab > 0, lab, range(1, k + 1)))
    who[(who == 2) & ~big] = 1

    st = Image.open(os.path.join(kit, "stickers", pose + ".png")).convert("RGBA")
    st = st.resize((round(st.width * p["scale"]), round(st.height * p["scale"])), Image.LANCZOS)
    full = Image.new("RGBA", (C + 400, C + 400))
    full.paste(st, (p["x"] + 200, p["y"] + 200))
    e = np.asarray(full).astype(float)
    ink = (e[..., 3] > 200) & ((e[..., :3].min(-1) < 225) | (np.ptp(e[..., :3], -1) > 18))
    her = np.pad(om, 200)
    lab, k = ni.label(ink & ~ni.binary_dilation(her, iterations=2))
    size = ni.sum(lab > 0, lab, range(k + 1))
    fx = ni.binary_fill_holes(np.isin(lab, np.where(size > 120)[0]) & (lab > 0))
    under = ni.binary_dilation(fx, iterations=bc.BORDER)[200:-200, 200:-200]          # hidden by an effect: drawn parts may show

    halo = ni.binary_dilation(who == 5, iterations=7)
    layers = []

    def put(name, mask, rgb, part, pad=0):
        mask = ni.binary_opening(mask, iterations=1) | (mask & ni.binary_erosion(mask))
        d, col = grown(rgb, mask, 3)
        a = 255 * np.clip(ni.gaussian_filter(mask.astype(float), .7) * 2 - .5, 0, 1)
        ys, xs = np.where(a > 8)
        x0, y0, x1, y1 = xs.min() // 5 * 5 - 5, ys.min() // 5 * 5 - 5, xs.max() // 5 * 5 + 10, ys.max() // 5 * 5 + 10
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, mask.shape[1]), min(y1, mask.shape[0])
        im = Image.fromarray(np.dstack([col, a])[y0:y1, x0:x1].clip(0, 255).astype(np.uint8), "RGBA").convert("RGBa")
        w, h = round((x1 - x0) * bc.OUT_SCALE), round((y1 - y0) * bc.OUT_SCALE)
        im.resize((w, h), Image.LANCZOS).convert("RGBA").save(os.path.join(out, "p_%s.webp" % name), quality=92, method=4, exact=True)
        layers.append(dict(name=name, part=part, box=[int(x0 - pad - n["x"]), int(y0 - pad - n["y"]), int(x1 - x0), int(y1 - y0)]))

    def layer(w, drawn, rgb):
        """Visible pixels of w from the picture; behind what covers it, the drawn part (never where something further
        back is visible: there the drawing disagrees with the picture)."""
        mine = who == w
        hidden = drawn & ~mine & ((who > w) | (~om & under))
        m = mine | hidden
        if w in (1, 4):
            mine = mine & ~(drawn & halo)                                  # no trace of the hand's outline
        m = ni.binary_fill_holes(m) & (m | (who > w)) | mine
        soft = np.clip(ni.gaussian_filter(mine.astype(float), 1.2) * 2 - 1, 0, 1)[..., None]
        full_rgb = np.where(drawn[..., None], rgb, grown(oc, mine, 60)[1])
        return m, oc * soft + full_rgb * (1 - soft)

    for f in os.listdir(out):
        if f.startswith("p_"):
            os.remove(os.path.join(out, f))
    put("back", *layer(1, back[0], back[1]), "back")
    if (who == 2).sum() > 2000:
        m = ni.binary_opening(who == 2, iterations=2)
        up = ni.binary_dilation(m, iterations=30) & (who == 4)                        # goes on under the hair and the flower
        put("ribbon", m | up, np.where(m[..., None], oc, grown(oc, m, 40)[1]), "ribbon")
    bm, bcol = layer(3, body[0], body[1])
    ax, ay = P["ankle"]
    yy, xx = np.mgrid[:C, :C]
    foot = poly(P["foot"]) & bm & ~((yy < ay) & (np.abs(xx - ax) > 18) & (bcol[..., 0] > 140))      # not the hem beside it
    lab, k = ni.label(foot)
    foot = lab == 1 + np.argmax(ni.sum(foot, lab, range(1, k + 1)))
    g_, gcol = grown(bcol, ni.binary_erosion(foot, iterations=6), 34)
    shank = g_ & (np.hypot(xx - ax, yy - ay) < 34) & bm                               # the ankle goes on under the sock
    put("foot", foot | shank, np.where(foot[..., None], bcol, gcol), "foot")
    rest = bm & ~foot
    gap = foot & ni.binary_dilation(rest, iterations=14) & ni.binary_closing(np.pad(rest, 60), iterations=30)[60:-60, 60:-60]
    put("body", rest | gap, np.where(rest[..., None], bcol, grown(bcol, rest, 30)[1]), "body")
    hm = who == 5
    wx, wy = P["wrist"]
    g_, gcol = grown(oc, ni.binary_erosion(hm, iterations=6), 60)
    wrist = g_ & (np.abs(xx - wx) < 24) & (yy > wy - 40) & (yy < wy + 14) & ~hm
    hands = (hm | wrist, np.where(hm[..., None], oc, gcol))
    cuff = poly(P["cuff"]) & (who == 3) & body[0] & (yy > wy - 60)
    hm4, hc4 = layer(4, head[0], head[1])
    if pose == "idea":                                                     # behind her hand only the smooth hair at the back
        hm4 &= ~(ni.binary_dilation(hm, iterations=12) & (xx < P["neck"][0] - 190))
    put("head", hm4, hc4, "head")
    put("hand", *hands, "hand")
    put("cuff", cuff, oc, "body")
    x = fx.copy()
    for name, a in P["fx"].items():
        if a is None:
            continue
        m = np.zeros_like(x)
        m[max(0, a[1] + 200):a[3] + 200, max(0, a[0] + 200):a[2] + 200] = True
        m &= x
        x &= ~m
        put(name, m, e[..., :3], "fx", 200)
    lab, k = ni.label(ni.binary_dilation(x, iterations=6))                            # each spark on its own
    for j in range(1, k + 1):
        m = (lab == j) & x
        if m.sum() > 150:
            put("spark%d" % j, m, e[..., :3], "fx", 200)
    joint = lambda q: [int(q[0] - n["x"]), int(q[1] - n["y"])]
    json.dump(dict(layers=layers, neck=joint(P["neck"]), wrist=joint(P["wrist"]), ankle=joint(P["ankle"]), feet=joint((768, bc.GROUND))),
              open(os.path.join(out, "puppet.json"), "w"))
    Image.fromarray((np.array([[0, 0, 0], [90, 60, 200], [240, 240, 90], [80, 200, 90], [230, 80, 80], [240, 150, 40]])[who]).astype(np.uint8)).resize((512, 512), 0).save(os.path.join(kit, "work", "who_%s.png" % pose))
    return pose, [(l["name"], l["box"]) for l in layers]


if __name__ == "__main__":
    todo = sys.argv[2:] or list(POSES)
    with ProcessPoolExecutor(3) as ex:
        for line in ex.map(build, [sys.argv[1]] * len(todo), todo):
            print(*line)
