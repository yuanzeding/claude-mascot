// What she does while she stays in a pose (no DOM, testable in node): types, swings at the bug, pushes the
// button, taps her cheek ... LOOPS[pose].at(t), t seconds after it began; Rig.drawPuppet draws it. Whole
// parts move, nothing is bent. Every loop begins with the pose as it is.

const TAU = 2 * Math.PI;
const smooth = (x) => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
// value at time t between key frames [time, value], eased
export function keys(t, k) {
  if (t <= k[0][0]) return k[0][1];
  for (let i = 1; i < k.length; i++) if (t <= k[i][0]) return k[i - 1][1] + (k[i][1] - k[i - 1][1]) * smooth((t - k[i - 1][0]) / (k[i][0] - k[i - 1][0]));
  return k[k.length - 1][1];
}
const during = (t, ...spans) => spans.some(([a, b]) => t >= a && t < b);
const BLINK = 0.13;

export const LOOPS = {
  // All of these are puppets: whole layers that turn about joints (chibi_live/build_puppet.py, build_puppet_run.py).
  // at(t) gives patches (of her eyes, they go with the head) and parts, in degrees and pixels of the sticker:
  //   head, hand, foot, hair: degrees;  arm_l, arm_r: { turn, dx, dy };  body: { turn, sx, sy }, all of her about the feet
  //   anything beside her: [dx, dy, scale, degrees, opacity];  rest: where a part is otherwise than that at rest;
  //   either: parts that take turns
  // types in bursts, both hands by turns, stops to read and blinks
  typing: {
    puppet: true, patches: ["blink"],
    at(t) {
      const c = t % 4.4, S = 0.13, burst = (a, n) => (c >= a && c < a + n * S ? (c - a) / S : -1), x = Math.max(burst(0.15, 11), burst(1.95, 9)), i = Math.floor(x), up = x < 0 ? 0 : Math.sin(Math.PI * (x - i));
      const read = keys(c, [[3.15, 0], [3.5, 1], [3.95, 1], [4.3, 0]]), both = i % 5 === 4;
      return { patches: during(c, [1.7, 1.7 + BLINK], [3.6, 3.6 + BLINK]) ? ["blink"] : [], parts: {
        arm_l: { turn: i % 2 === 0 && !both ? 7 * up : 0, dx: 0, dy: 0 }, arm_r: { turn: i % 2 === 1 || both ? 5.5 * up : 0, dx: 0, dy: 0 },
        head: -0.5 * up - 2.2 * read + 0.8 * Math.sin(TAU * t / 4.4), hair: -1 * read } };
    },
  },

  // lifts the swatter, aims, strikes; the bug slips away and comes back
  bug_squash: {
    puppet: true, patches: [],
    at(t) {
      const c = t % 2.4, S = 1.0, arm = keys(c, [[0.1, 0], [0.5, 37], [0.9, 40], [S, -34], [S + 0.06, -29], [S + 0.12, -33], [1.5, -33], [2.05, 0]]);
      const away = keys(c, [[S - 0.1, 0], [S + 0.03, 1], [1.45, 1], [2.15, 0]]), hover = 8 * Math.sin(TAU * t / 1.2) * (1 - away);
      const hop = keys(c, [[1.45, 0], [1.8, 1], [2.15, 0]]), back = keys(c, [[1.45, 0], [1.55, 1], [2.0, 1], [2.15, 0]]), hit = keys(c, [[S - 0.02, 0], [S, 1], [S + 0.16, 1], [S + 0.3, 0]]);
      const aim = during(c, [0.55, 0.9]) ? 1.3 * Math.sin(TAU * 6 * (c - 0.55)) * keys(c, [[0.55, 0], [0.65, 1], [0.8, 1], [0.9, 0]]) : 0, x = 225 * away, y = 78 * away + hover - 58 * hop, shown = Math.max(0, 1 - c / 0.12);
      const give = keys(c, [[S - 0.02, 0], [S + 0.03, 1], [S + 0.35, 0]]);
      return { patches: [], parts: {
        arm_l: { turn: arm + aim, dx: 0, dy: 0 }, head: 0.06 * arm, hair: 0.045 * arm, body: { turn: 0.045 * arm - 1.2 * give, sx: 1 + 0.01 * give, sy: 1 - 0.016 * give },
        bug: [x, y, 1, 12 * away * keys(c, [[1.35, 1], [1.5, 0]]), 1], trail: [x, y, 1, 0, Math.max(shown, back)], hit: [0, 0, 1, 0, Math.max(shown, hit)], swing: [0, 0, 1, 0, Math.max(shown, hit)] } };
    },
  },

  // "Come on, come on!": both fists, twice, then a breath
  ganbare: {
    puppet: true, patches: [],
    at(t) {
      const c = t % 2.2, one = (a) => keys(c, [[a, 0], [a + 0.15, -0.7], [a + 0.21, -0.7], [a + 0.31, 1], [a + 0.38, 0.82], [a + 0.55, 0]]), p = one(0.05) + one(0.62), d = Math.max(0, p);
      return { patches: [], parts: {
        arm_l: { turn: -5 * p, dx: -5 * d, dy: 34 * p }, arm_r: { turn: 5 * p, dx: 5 * d, dy: 34 * p }, head: 1.1 * Math.sin(TAU * t / 4.4) - 1.2 * p, hair: 0.5 * Math.sin(TAU * t / 4.4),
        body: { turn: 0, sx: 1 + 0.01 * p, sy: 1 - 0.02 * p } } };
    },
  },

  // pushes the button: three times quickly, then winds up for a big one
  thumb_press: {
    puppet: true, patches: [], rest: { pressed: [0, 0, 1, 0, 0] }, either: ["button", "pressed"],
    at(t) {
      const c = t % 3.2, hit = (a, lift, up, hold) => keys(c, [[a, 0], [a + up, -lift], [a + up + 0.03, -lift], [a + up + 0.1, 1], [a + up + 0.1 + hold, 0.9], [a + up + 0.28 + hold, 0]]);
      const p = hit(0.1, 0.55, 0.13, 0.05) + hit(0.56, 0.55, 0.13, 0.05) + hit(1.02, 0.55, 0.13, 0.05) + hit(1.62, 1.15, 0.45, 0.35), down = p > 0.45 ? 1 : 0, d = Math.max(0, p);
      return { patches: [], parts: {
        arm_l: { turn: -7 * Math.min(0, p), dx: 0, dy: p < 0 ? 66 * p : 24 * p }, arm_r: { turn: 4 * p, dx: 0, dy: -12 * p }, head: -1.6 * p, hair: -0.8 * p, body: { turn: 0, sx: 1 + 0.006 * d, sy: 1 - 0.012 * d },
        button: [0, 0, 1, 0, 1 - down], pressed: [0, 0, 1, 0, down], flash: [0, 0, 1 + 0.1 * d, 0, Math.max(0, Math.min(1, p < 0 ? 1 + 4 * p : 1))] } };
    },
  },

  // taps her cheek, looks elsewhere, blinks; her foot swings, the thought floats
  thinking_cloud: {
    puppet: true, patches: ["look", "blink"],
    at(t) {
      const c = t % 7.2, tap = (a) => keys(c, [[a, 0], [a + 0.2, 1], [a + 0.27, 1], [a + 0.41, 0]]);
      const eyes = during(c, [1.7, 1.7 + BLINK], [4.1, 4.1 + BLINK], [6.3, 6.3 + BLINK]) ? ["blink"] : during(c, [1.7, 4.1]) ? ["look"] : [];
      const away = keys(c, [[1.6, 0], [2.2, 1], [4.0, 1], [4.7, 0]]);
      return { patches: eyes, parts: {
        hand: -9 * (tap(0.35) + tap(0.85) + tap(4.9) + tap(5.4) + tap(5.9)), head: 2.4 * away - 0.9 * Math.sin(TAU * t / 7.2), hair: 1.1 * away,
        foot: 4.5 - 4.5 * Math.cos(TAU * t / 1.8), cloud: [3 * Math.sin(TAU * t / 7.2), -9 * Math.sin(TAU * t / 3.6), 1] } };
    },
  },

  // strokes her chin, glances over and back, blinks, taps her foot
  side_eye: {
    puppet: true, patches: ["look", "blink"],
    at(t) {
      const c = t % 6.4, tap = (a) => keys(c, [[a, 0], [a + 0.16, 1], [a + 0.28, 0]]);
      const eyes = during(c, [1.9, 1.9 + BLINK], [3.9, 3.9 + BLINK], [4.15, 4.15 + BLINK]) ? ["blink"] : during(c, [1.9, 3.9]) ? ["look"] : [];
      const over = keys(c, [[1.8, 0], [2.3, 1], [3.8, 1], [4.4, 0]]), rub = keys(c, [[0, 0], [0.3, 1], [1.5, 1], [1.8, 0]]);
      return { patches: eyes, parts: {
        hand: -3 * rub * (1 - Math.cos(TAU * c / 0.75)), head: -2.6 * over + 0.7 * Math.sin(TAU * t / 6.4), hair: -1.2 * over,
        foot: -13 * (tap(4.6) + tap(4.95) + tap(5.3) + tap(2.6) + tap(2.95)) } };
    },
  },

  // wags her finger and tilts her head with it; the lifted foot swings, the bulb glows
  idea: {
    puppet: true, patches: [],
    at(t) {
      const c = t % 4.2, on = keys(c, [[0, 0], [0.35, 1], [2.1, 1], [2.5, 0]]), w = Math.sin(TAU * c / 0.7);
      return { patches: [], parts: {
        hand: 11 * on * w, head: 1.3 * on * Math.sin(TAU * c / 0.7 - 0.7) + 1.6 * keys(c, [[2.4, 0], [2.9, 1], [3.6, 1], [4.2, 0]]), hair: 0.8 * keys(c, [[2.5, 0], [3, 1], [3.6, 1], [4.2, 0]]),
        foot: 6.5 * Math.sin(TAU * t / 1.4), bulb: [0, -5 * Math.sin(TAU * t / 2.1), 1 + 0.05 * (1 - Math.cos(TAU * t / 1.05))] } };
    },
  },
};

// How far a loop is turned on: it starts when she has arrived in the pose, and she is back to the pose
// as it is before she leaves it.
export class Play {
  constructor(onS = 0.3, offS = 0.16) { Object.assign(this, { onS, offS, on: 0, t: 0, pose: null, stay: false }); }
  step(dt, pose, stay) {
    if (pose !== this.pose) { this.pose = pose; this.on = this.t = 0; }
    this.stay = stay;
    if (!pose) return this;
    this.on = Math.max(0, Math.min(1, this.on + (stay ? dt / this.onS : -dt / this.offS)));
    this.t = this.on > 0 ? this.t + dt : 0;
    return this;
  }
  get busy() { return this.on > 0; }
  // at() of the pose, scaled by `on`
  state() {
    const L = LOOPS[this.pose], m = L.at(this.t), k = smooth(this.on), parts = {}, mix = (v, r) => r + (v - r) * k;
    for (const n in m.parts) {
      const v = m.parts[n], r = (L.rest && L.rest[n]) || [0, 0, 1, 0, 1];
      if (Array.isArray(v)) parts[n] = v.map((x, i) => mix(x, r[i]));
      else if (typeof v === "object") { parts[n] = {}; for (const q in v) parts[n][q] = mix(v[q], q[0] === "s" ? 1 : 0); }
      else parts[n] = v * k;
    }
    for (const n of L.either || []) parts[n][4] = Math.round(parts[n][4]);          // one or the other, never half of both
    return { parts, patches: this.stay ? m.patches : [], t: this.t, amp: k };
  }
}
