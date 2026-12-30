// What she does while she stays in a pose (no DOM, testable in node): types, swings at the bug, pushes
// the button ... The pose's own picture is bent like a puppet, nothing is redrawn. Positions and
// lengths are pixels of the pose's end.webp; angles in degrees, clockwise.
//
// LOOPS[pose] = { warps, move(t) }. A warp is a part that moves: everything within `r[0]` of the line
// a-b moves fully, fading out to `r[1]`; it turns and grows about `c`. move(t) gives, t seconds after
// the loop began, { w: [[turn, dx, dy, scale] per warp], body: { turn, dy, sx, sy } about `feet`,
// and for a pose with pieces of its own (clips/<pose>/loop.json) layers: { name: [turn, dx, dy, alpha] } }.
// All zeros (scale and alpha 1) is the picture as it is: every loop starts there.

const TAU = 2 * Math.PI, sin = Math.sin;
const smooth = (x) => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
// value at time t between key frames [time, value], eased
export function keys(t, k) {
  if (t <= k[0][0]) return k[0][1];
  for (let i = 1; i < k.length; i++) if (t <= k[i][0]) return k[i - 1][1] + (k[i][1] - k[i - 1][1]) * smooth((t - k[i - 1][0]) / (k[i][0] - k[i - 1][0]));
  return k[k.length - 1][1];
}
const bump = (t, at, up, down) => keys(t, [[at - up, 0], [at, 1], [at + down, 0]]);   // 0 -> 1 -> 0
const dot = (x, y, r0, r1, c = [x, y]) => ({ a: [x, y], b: [x, y], r: [r0, r1], c });
const line = (a, b, r0, r1, c) => ({ a, b, r: [r0, r1], c });

export const LOOPS = {
  // types in bursts, her eyes follow the text; now and then she stops to read
  typing: {
    feet: [330, 680],
    warps: [line([288, 500], [300, 482], 14, 40, [300, 470]), line([338, 500], [394, 508], 15, 50, [432, 512]),
      dot(283, 348, 15, 31), dot(377, 336, 17, 33), line([330, 230], [340, 260], 150, 225, [345, 420]),
      dot(100, 385, 34, 50), dot(495, 465, 28, 44)],
    move(t) {
      const c = t % 3.6, on = keys(c, [[0, 0], [0.15, 1], [2.7, 1], [2.85, 0]]), p = TAU * 3.4 * c;
      const l = on * Math.max(0, sin(p)), r = on * Math.max(0, -sin(p)), x = keys(c, [[0, 0], [0.3, -7], [1.3, 6], [1.45, -7], [2.6, 6], [2.9, 0]]);
      const read = keys(c, [[2.8, 0], [3.05, 1], [3.35, 1], [3.6, 0]]), puff = 1 + 0.12 * on * sin(TAU * 1.1 * c);
      return { w: [[0, 2 * l, -11 * l, 1], [5 * r, 0, -9 * r, 1], [0, x, 5 * on - 4 * read, 1], [0, x, 5 * on - 4 * read, 1],
        [0.18 * x * on - 1.2 * read, 0, 2 * (l + r) - 5 * read, 1], [0, 0, 0, puff], [0, 0, 0, 2 - puff]] };
    },
  },

  // lifts the swatter, strikes; the bug slips away and comes back
  bug_squash: {
    feet: [400, 725],
    warps: [line([238, 482], [275, 476], 36, 74, [305, 455]), line([290, 200], [310, 240], 150, 240, [330, 420]),
      line([560, 610], [575, 640], 26, 60, [530, 570]), dot(480, 650, 40, 62)],
    wrist: [222, 482],
    move(t) {
      const c = t % 1.9;
      const arm = keys(c, [[0, 0], [0.5, 10], [0.72, 11], [0.83, -15], [1.05, -15], [1.6, 0]]);
      const wrist = keys(c, [[0, 0], [0.5, 27], [0.72, 31], [0.83, -62], [0.89, -56], [0.94, -61], [1.05, -60], [1.55, 0]]);
      const aim = c < 0.72 ? 1.5 * sin(TAU * 9 * c) * keys(c, [[0.4, 0], [0.5, 1], [0.7, 1], [0.72, 0]]) : 0;
      const away = keys(c, [[0.7, 0], [0.84, 1], [1.12, 1], [1.7, 0]]), hover = 5 * sin(TAU * t / 0.95) * (1 - away);
      const back = keys(c, [[1.12, 0], [1.25, 1], [1.6, 1], [1.75, 0]]), hop = bump(c, 1.4, 0.28, 0.3);
      const bug = [12 * away * keys(c, [[1.05, 1], [1.2, 0]]) + 0.8 * hover, 132 * away, 46 * away + hover - 34 * hop];
      const hit = keys(c, [[0.79, 0], [0.83, 1], [0.95, 1], [1.08, 0]]), swing = keys(c, [[0.72, 0], [0.78, 1], [0.9, 1], [1, 0]]);
      return {
        w: [[arm, 0, 0, 1], [0.16 * arm + 0.5 * aim, 0, 0, 1], [0.5 * arm, 0, 0, 1], [0, 0, 0, 1 + 0.12 * hit]],
        body: { turn: 0.1 * arm, dy: 0, sx: 1 + 0.012 * hit, sy: 1 - 0.02 * hit },
        layers: { hand: [wrist + aim, 0, 0, 1], bug: [...bug, 1], trail: [0, bug[1], bug[2], back], hit: [wrist, 0, 0, hit], swing: [0, 0, 0, swing] },
      };
    },
  },

  // "Come on, come on!": both fists, twice, then a breath
  ganbare: {
    feet: [345, 695],
    warps: [line([300, 348], [300, 395], 28, 72, [300, 430]), line([478, 343], [486, 395], 28, 72, [490, 430]), dot(385, 290, 22, 42),
      line([350, 160], [370, 200], 170, 262, [385, 400]), line([75, 250], [45, 350], 28, 66, [58, 330]), line([615, 130], [650, 190], 24, 60, [640, 190]),
      line([690, 300], [690, 350], 24, 60, [690, 345])],
    move(t) {
      const c = t % 2.0, one = (at) => keys(c, [[at, 0], [at + 0.16, -0.35], [at + 0.27, 1], [at + 0.37, 0.8], [at + 0.6, 0]]);
      const p = one(0) + one(0.62), a = sin(TAU * 1.9 * t), b = sin(TAU * 2.3 * t);
      return { w: [[-2 * p, 0, 18 * p, 1], [2 * p, 0, 18 * p, 1], [0, 0, 0, 1 + 0.16 * p], [0.9 * a * 0.6, 0, 6 * p, 1],
        [4 * a, 0, 0, 1 + 0.08 * b], [4 * b, 0, 0, 1 + 0.07 * a], [-4 * a, 0, 0, 1 - 0.08 * b]],
        body: { turn: 0.5 * sin(TAU * t / 4), dy: 0, sx: 1 + 0.014 * p, sy: 1 - 0.026 * p } };
    },
  },

  // pushes the button again and again
  thumb_press: {
    feet: [440, 690],
    warps: [line([205, 574], [318, 572], 32, 63, [260, 574]), line([255, 220], [290, 240], 170, 285, [345, 460]),
      line([135, 480], [195, 455], 32, 64, [165, 468]), line([470, 385], [475, 415], 28, 56, [480, 440])],
    move(t) {
      const c = t % 2.2, push = (at) => keys(c, [[at, 0], [at + 0.1, -0.3], [at + 0.18, 1], [at + 0.25, 0.9], [at + 0.36, 0]]);
      const p = push(0) + push(0.38) + push(0.76) + 0.9 * keys(c, [[1.2, 0], [1.42, -0.45], [1.52, 1], [1.75, 1], [2.1, 0]]);
      return { w: [[0, 0, 16 * p, 1], [-1.6 * p, 0, 9 * p, 1], [0, 0, 0, 1 + 0.12 * Math.max(0, p)], [5 * p, 0, -8 * p, 1]],
        body: { turn: 0, dy: 0, sx: 1 + 0.006 * p, sy: 1 - 0.01 * p } };
    },
  },

  // taps her cheek, her eyes wander, the thought floats
  thinking_cloud: {
    feet: [360, 800],
    warps: [line([374, 356], [345, 405], 22, 58, [318, 442]), dot(354, 273, 17, 34), dot(466, 305, 18, 35),
      line([425, 215], [435, 250], 160, 250, [430, 420]), line([110, 110], [210, 105], 84, 116, [160, 110]),
      line([350, 780], [375, 795], 32, 66, [350, 715])],
    move(t) {
      const c = t % 6, tap = bump(c, 0.55, 0.2, 0.16) + bump(c, 0.98, 0.2, 0.16) + bump(c, 3.6, 0.2, 0.16) + bump(c, 4.03, 0.2, 0.16) + bump(c, 4.46, 0.2, 0.16);
      const x = keys(c, [[1.2, 0], [1.45, 7], [3.0, 7], [3.2, -2], [5.2, -2], [5.5, 0]]), y = keys(c, [[1.2, 0], [1.45, 2], [2.1, 2], [2.3, 4], [3.0, 4], [3.2, 0]]);
      return { w: [[-7.5 * tap, 0, 0, 1], [0, x, y, 1], [0, x, y, 1], [1.7 * sin(TAU * t / 6), 0, 0, 1],
        [1.5 * sin(TAU * t / 3), 0, -7 * sin(TAU * t / 3), 1 + 0.02 * sin(TAU * t / 1.5)], [6 * sin(TAU * t / 1.5), 0, 0, 1]] };
    },
  },

  // rubs her chin, glances over and back, taps her foot
  side_eye: {
    feet: [330, 690],
    warps: [line([298, 322], [292, 350], 22, 46, [284, 385]), dot(288, 259, 14, 37), dot(398, 230, 15, 38),
      line([330, 170], [340, 200], 165, 250, [335, 345]), dot(366, 684, 24, 50, [366, 650])],
    move(t) {
      const c = t % 5, rub = sin(TAU * t / 0.8) * keys(c, [[0, 0], [0.3, 1], [1.8, 1], [2.1, 0]]);
      const x = keys(c, [[2.0, 0], [2.18, -12], [3.3, -12], [3.5, 0]]), foot = bump(c, 3.75, 0.13, 0.11) + bump(c, 4.1, 0.13, 0.11) + bump(c, 4.45, 0.13, 0.11);
      return { w: [[6 * rub, 0, 2 * rub, 1], [0, x, -0.24 * x, 1], [0, x, -0.24 * x, 1],
        [1.3 * sin(TAU * t / 5) + 0.12 * x, 0, 0, 1], [0, 0, -13 * foot, 1]] };
    },
  },

  // wags her finger, the bulb glows, the sparks twinkle
  idea: {
    feet: [325, 715],
    warps: [line([192, 275], [212, 335], 28, 74, [238, 392]), dot(145, 150, 72, 104, [160, 200]), dot(68, 285, 26, 42), dot(634, 146, 24, 40),
      dot(677, 210, 26, 42), dot(649, 266, 14, 26), line([370, 190], [385, 215], 165, 250, [390, 385]), line([535, 500], [550, 510], 26, 60, [480, 470])],
    move(t) {
      const c = t % 3.2, wag = sin(TAU * c / 0.64) * keys(c, [[0, 0], [0.2, 1], [1.75, 1], [1.95, 0]]), g = sin(TAU * t / 1.6), k = (f, s) => 1 + 0.11 * (sin(TAU * t / f + s) - sin(s));
      return { w: [[8.5 * wag, 0, 0, 1], [2 * g, 0, 0, 1.03 + 0.06 * sin(TAU * t / 0.8 - 0.52)], [0, 0, 0, k(1.1, 0)], [0, 0, 0, k(1.3, 1)], [0, 0, 0, k(0.9, 2)],
        [0, 0, 0, k(1.2, 4)], [1.5 * sin(TAU * t / 3.2), 0, 0, 1], [6 * sin(TAU * t / 1.6), 0, 0, 1]] };
    },
  },
};

// How far a loop is turned on: it starts when she has arrived in the pose and is brought back to the
// picture as it is before she leaves it.
export class Play {
  constructor(onS = 0.3, offS = 0.13) { Object.assign(this, { onS, offS, on: 0, t: 0, pose: null }); }
  step(dt, pose, stay) {
    if (pose !== this.pose) { this.pose = pose; this.on = this.t = 0; }
    if (!pose) return this;
    this.on = Math.max(0, Math.min(1, this.on + (stay ? dt / this.onS : -dt / this.offS)));
    this.t = this.on > 0 ? this.t + dt : 0;
    return this;
  }
  get busy() { return this.on > 0; }
  // move() of the pose, scaled by `on`
  state() {
    const L = LOOPS[this.pose], m = L.move(this.t), k = smooth(this.on), to1 = (v) => 1 + (v - 1) * k, b = m.body || { turn: 0, dy: 0, sx: 1, sy: 1 };
    const layers = {}; for (const n in m.layers || {}) { const [r, x, y, a] = m.layers[n]; layers[n] = [r * k, x * k, y * k, to1(a)]; }
    return { w: m.w.map(([r, x, y, s]) => [r * k, x * k, y * k, to1(s)]), body: { turn: b.turn * k, dy: b.dy * k, sx: to1(b.sx), sy: to1(b.sy) }, layers };
  }
}
