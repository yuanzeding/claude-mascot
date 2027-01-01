// What she does while she stays in a pose (no DOM, testable in node): types, swings at the bug, pushes
// the button ... With redrawn pictures, switched like the frames of a sprite (chibi_live/build_loop.py).
//
// LOOPS[pose].at(t), t seconds after it began, gives { frame, patches, pieces, body }:
//   frame: one of `frames`, or null for the pose's own picture (clips/<pose>/a_<name>.webp)
//   patches: names laid over it, eyes or a finger (e_<name>.webp)
//   pieces: { name: [dx, dy, turn, alpha] }, what moves on its own (l_<name>.webp), as a whole
//   body: { turn, sx, sy }: all of her about `feet`; a slight give, never a bend
// Lengths are pixels of end.webp, angles degrees clockwise. Every loop begins with the pose as it is.

const TAU = 2 * Math.PI;
const smooth = (x) => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
// value at time t between key frames [time, value], eased
export function keys(t, k) {
  if (t <= k[0][0]) return k[0][1];
  for (let i = 1; i < k.length; i++) if (t <= k[i][0]) return k[i - 1][1] + (k[i][1] - k[i - 1][1]) * smooth((t - k[i - 1][0]) / (k[i][0] - k[i - 1][0]));
  return k[k.length - 1][1];
}
// what is up at time t in [start time, name] steps
export function step(t, k) { let v = null; for (const [at, n] of k) if (t >= at) v = n; return v; }
const during = (t, ...spans) => spans.some(([a, b]) => t >= a && t < b);
const BLINK = 0.13;

export const LOOPS = {
  // types in bursts of uneven strokes, stops to read and blinks
  typing: {
    feet: [330, 680], frames: ["left", "right"], patches: ["blink"],
    at(t) {
      const c = t % 4.2, S = 0.11, from = during(c, [0.15, 0.15 + 13 * S]) ? 0.15 : during(c, [1.85, 1.85 + 12 * S]) ? 1.85 : -1, on = from > 0, i = Math.floor((c - from) / S);
      const down = on && i % 7 === 6;                    // now and then both hands on the keys
      return { frame: on && !down ? (i % 2 ? "right" : "left") : null, patches: during(c, [1.66, 1.66 + BLINK], [3.45, 3.45 + BLINK]) ? ["blink"] : [],
        body: { turn: 0, sx: 1, sy: on ? 1 - 0.004 * (i % 2) : 1 } };
    },
  },

  // lifts the swatter, strikes; the bug slips away and comes back
  bug_squash: {
    feet: [400, 725], frames: ["rest", "up", "down"], still: "rest", pieces: ["bug", "trail", "hit", "swing"],
    at(t) {
      const c = t % 2.3, S = 0.95;                       // S: when the swatter comes down
      const frame = step(c, [[0, "rest"], [0.35, "up"], [S - 0.05, "rest"], [S, "down"], [1.42, "rest"]]);
      const away = keys(c, [[S - 0.12, 0], [S + 0.02, 1], [1.4, 1], [2.05, 0]]), hover = 5 * Math.sin(TAU * t / 1.15) * (1 - away);
      const hop = keys(c, [[1.4, 0], [1.72, 1], [2.05, 0]]), back = keys(c, [[1.4, 0], [1.5, 1], [1.9, 1], [2.05, 0]]);
      const x = 132 * away, y = 46 * away + hover - 34 * hop, down = c >= S && c < S + 0.24, give = keys(c, [[S, 0], [S + 0.03, 1], [S + 0.3, 0]]);
      const aim = during(c, [0.45, S - 0.05]) ? 0.5 * Math.sin(TAU * 8 * c) : 0;
      return { frame, patches: [],
        pieces: { bug: [x, y, 12 * away * keys(c, [[1.3, 1], [1.45, 0]]), 1], trail: [x, y, 0, c < 0.1 ? 1 - c / 0.1 : back],
          hit: [-8, 178, -76, down ? 1 : c < 0.1 ? 0 : 0], swing: [0, 0, 0, down ? 1 : 0] },
        body: { turn: -2 * give + aim + keys(c, [[0.35, 0], [0.42, 1.2], [S - 0.05, 1.5], [S, 0]]), sx: 1 + 0.012 * give, sy: 1 - 0.02 * give } };
    },
  },

  // "Come on, come on!": both fists, twice, then a breath
  ganbare: {
    feet: [345, 695], frames: ["low", "high"],
    at(t) {
      const c = t % 2.1, one = (a) => [[a, "high"], [a + 0.18, null], [a + 0.24, "low"], [a + 0.42, null]];
      const p = keys(c, [[0.28, 0], [0.34, 1], [0.6, 0]]) + keys(c, [[0.83, 0], [0.89, 1], [1.15, 0]]) - 0.5 * (keys(c, [[0.05, 0], [0.12, 1], [0.24, 0]]) + keys(c, [[0.6, 0], [0.67, 1], [0.79, 0]]));
      return { frame: step(c, [...one(0.05), ...one(0.6)]), patches: [], body: { turn: 0.5 * Math.sin(TAU * t / 4.2), sx: 1 + 0.012 * p, sy: 1 - 0.022 * p } };
    },
  },

  // pushes the button: three times quickly, then once for good
  thumb_press: {
    feet: [440, 690], frames: ["up", "down"],
    at(t) {
      const c = t % 2.9, push = (a, up, hold) => [[a, "up"], [a + up, null], [a + up + 0.05, "down"], [a + up + 0.05 + hold, null]];
      const hits = [0.28, 0.66, 1.04, 1.85], p = hits.reduce((s, a, i) => s + keys(c, [[a, 0], [a + 0.04, 1], [a + (i === 3 ? 0.6 : 0.2), 0]]), 0);
      return { frame: step(c, [...push(0.1, 0.13, 0.12), ...push(0.48, 0.13, 0.12), ...push(0.86, 0.13, 0.12), ...push(1.4, 0.4, 0.55)]), patches: [],
        body: { turn: -0.6 * p, sx: 1 + 0.008 * p, sy: 1 - 0.014 * p } };
    },
  },

  // The thinking poses are puppets: whole layers that turn about joints (chibi_live/build_puppet.py). at(t) gives
  // parts: { head, hand, foot, hair (degrees), cloud: [dx, dy, scale], ... } and the patches of her eyes, which go with the head.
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
  state() {
    const L = LOOPS[this.pose], m = L.at(this.t), k = smooth(this.on), to1 = (v) => 1 + (v - 1) * k, pieces = {};
    if (L.puppet) {
      const parts = {};
      for (const n in m.parts) { const v = m.parts[n]; parts[n] = Array.isArray(v) ? [v[0] * k, v[1] * k, to1(v[2])] : v * k; }
      return { parts, patches: this.stay ? m.patches : [], t: this.t, amp: k };
    }
    for (const n in m.pieces || {}) { const [x, y, r, a] = m.pieces[n]; pieces[n] = [x * k, y * k, r * k, to1(a)]; }
    return { frame: (this.stay ? m.frame : null) || L.still || null, patches: this.stay ? m.patches : [], pieces,
      body: { turn: m.body.turn * k, sx: to1(m.body.sx), sy: to1(m.body.sy) } };
  }
}
