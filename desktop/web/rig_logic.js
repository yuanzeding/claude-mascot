// Motion of the live chibi rig (no DOM, testable in node): from the cursor, the mood and the
// body's own movement to the numbers the renderer (rig.js) draws with.

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

// Cursor offset from her head in px -> -1..1 on each axis (soft near the ends).
export function lookFromOffset(dx, dy) {
  return [Math.tanh(dx / 420), Math.tanh(dy / 320)];
}

// Lids 0 (open) .. 1 (closed) at `age` seconds after a blink began.
export const BLINK_S = 0.24;
export function blinkAt(age) {
  if (age < 0 || age >= BLINK_S) return 0;
  const f = age / BLINK_S;                       // closes faster than it opens
  return f < 0.35 ? Math.sin((f / 0.35) * Math.PI / 2) : Math.cos(((f - 0.35) / 0.65) * Math.PI / 2);
}

// A damped spring that trails `target`; x - target is the lag that swings hair and ribbon.
export class Spring {
  constructor(freq, damping) { this.k = (2 * Math.PI * freq) ** 2; this.c = 2 * damping * 2 * Math.PI * freq; this.x = 0; this.v = 0; }
  step(target, dt) {
    const n = Math.max(1, Math.ceil(dt / 0.008)), h = dt / n;
    for (let i = 0; i < n; i++) { this.v += (this.k * (target - this.x) - this.c * this.v) * h; this.x += this.v * h; }
    return this.x - target;
  }
}

// Keeps the body's motion {y, rot, sx, sy} continuous when its kind changes (say, in the middle of a
// hop): the jump becomes an offset that fades away.
export class Carry {
  constructor(fadeS = 0.12) { this.fadeS = fadeS; this.off = { y: 0, rot: 0, sx: 0, sy: 0 }; this.kind = null; this.last = null; }
  step(dt, kind, m) {
    if (this.last && kind !== this.kind) for (const k in this.off) this.off[k] = this.last[k] - m[k];
    this.kind = kind;
    const f = Math.exp(-dt / this.fadeS), out = {};
    for (const k in this.off) { out[k] = m[k] + this.off[k]; this.off[k] *= f; }
    return (this.last = out);
  }
}

// Moving between the neutral pose (the rig) and a sticker's pose through its clip of in-between
// frames. The place on the clip is one number p: 0 = neutral, then the frames, end = the sticker
// (the clip's number of frames + 1). It only ever moves along the clip, so a change of mind turns her around where she is,
// and from one pose to another she passes through neutral. rest (0..1): the rig brought to its
// still pose, as frame 1 begins there.
export class Transit {
  // clips: { name: { frames: how many, pace: the share of time of each step (mean 1) } }; with more
  // frames each is shown for a shorter time
  constructor(clips = {}, { settleS = 0.11, wakeS = 0.6 } = {}) {
    Object.assign(this, { clips, settleS, wakeS, clip: null, p: 0, rest: 0 });
  }
  get end() { return ((this.clips[this.clip] || {}).frames || 4) + 1; }
  // seconds per step at the place p (going back: the step below it)
  stepS(back) {
    const { pace } = this.clips[this.clip] || {}, i = clamp(back ? Math.ceil(this.p) - 1 : Math.floor(this.p), 0, this.end - 1);
    return (0.24 + 0.028 * this.end) / this.end * ((pace && pace[i]) || 1);
  }
  jump(clip) { this.clip = clip; this.p = clip ? this.end : 0; this.rest = clip ? 1 : 0; }
  // target: the clip to be at the end of, or null for neutral
  step(dt, target) {
    if (this.clip && this.clip !== target) {
      this.p -= dt / this.stepS(true);
      if (this.p <= 0) { this.p = 0; this.clip = null; }
    } else if (this.clip) this.p = Math.min(this.end, this.p + dt / this.stepS(false));
    else if (target) {
      this.rest = Math.min(1, this.rest + dt / this.settleS);
      if (this.rest === 1) this.clip = target;
    } else this.rest = Math.max(0, this.rest - dt / this.wakeS);
    return this;
  }
  // on the way to `target` (or back), settling included
  moving(target) { return this.clip !== target || (this.clip !== null && this.p < this.end); }
  // the two pictures on screen and the share of the later one: each is held, then dissolves into the next
  get blend() {
    const i = Math.min(this.end - 1, Math.floor(this.p)), f = clamp((this.p - i - 0.6) / 0.4, 0, 1);
    return { from: i, to: i + 1, mix: f * f * (3 - 2 * f) };
  }
}

export class RigMotion {
  constructor(rand = Math.random) {
    this.rand = rand; this.t = 0;
    this.yaw = this.pitch = this.gx = this.gy = 0; this.lid = 0;
    this.blinkStart = -9; this.nextBlink = 1.5;
    this.glance = [0, 0]; this.nextGlance = 3;
    this.hair = new Spring(0.75, 0.22); this.lift = new Spring(1.6, 0.3); this.rib = new Spring(1.0, 0.16);
  }

  // look: [x, y] in -1..1, or null when the cursor has not moved lately (she glances around)
  // mode: "calm" | "working" | "sleepy" | "alert"; lean in degrees and hop in px: the body's own
  // movement; still: the "calm motion" setting; rest: see Transit
  step(dt, { look = null, mode = "calm", lean = 0, hop = 0, still = false, rest = 0 } = {}) {
    dt = clamp(dt, 0, 0.1); this.t += dt;
    const t = this.t, sleepy = mode === "sleepy", on = 1 - rest * rest * (3 - 2 * rest);
    const amp = (still ? 0.35 : 1) * on;
    if (t >= this.nextGlance) {
      this.glance = this.rand() < 0.45 ? [0, 0] : [1.2 * this.rand() - 0.6, 0.7 * this.rand() - 0.3];
      this.nextGlance = t + 2.5 + 4 * this.rand();
    }
    let [lx, ly] = look || this.glance;
    if (mode === "working") { lx *= 0.5; ly = 0.45 + 0.3 * ly; }     // eyes on her work
    if (sleepy) { lx *= 0.25; ly = 0.35; }
    const ease = (rate) => 1 - Math.exp(-rate * dt);
    this.gx += (lx - this.gx) * ease(14); this.gy += (ly - this.gy) * ease(14);   // eyes first,
    this.yaw += (lx - this.yaw) * ease(4); this.pitch += (ly - this.pitch) * ease(4);   // then the head
    if (t >= this.nextBlink) {
      this.blinkStart = t;
      this.nextBlink = t + (this.rand() < 0.15 ? 0.32 : 2.2 + 3.8 * this.rand());   // now and then twice
    }
    this.lid += ((sleepy ? 0.62 + 0.1 * Math.sin(t * 0.7) : 0) - this.lid) * ease(3);
    const roll = amp * (0.018 * Math.sin(t * 0.9) + (sleepy ? 0.03 * Math.sin(t * 0.5) : 0)) + 0.035 * this.yaw * amp;
    const carried = 16 * this.yaw + 260 * roll + 5 * lean;           // how far the head carries the hair, px
    return {
      t: still ? 0 : t, amp,
      yaw: this.yaw * amp, pitch: this.pitch * amp, roll,
      gazeX: this.gx * on, gazeY: this.gy * on,
      blink: Math.max(this.lid * on, blinkAt(t - this.blinkStart) * on, 0.18 * (1 - on)),   // as in frame 1
      breath: 0.5 - 0.5 * Math.cos((2 * Math.PI * t) / (sleepy ? 4.6 : 3.4)),
      sway: clamp(this.hair.step(carried, dt), -26, 26) * amp,
      lift: clamp(this.lift.step(-hop, dt), -14, 14) * amp,
      ribbon: clamp(this.rib.step(carried, dt) * 0.0045, -0.14, 0.14) * amp,
    };
  }
}
