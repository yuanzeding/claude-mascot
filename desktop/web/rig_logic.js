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
  // movement; still: the "calm motion" setting
  step(dt, { look = null, mode = "calm", lean = 0, hop = 0, still = false } = {}) {
    dt = clamp(dt, 0, 0.1); this.t += dt;
    const t = this.t, sleepy = mode === "sleepy", amp = still ? 0.35 : 1;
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
      gazeX: this.gx, gazeY: this.gy,
      blink: Math.max(this.lid, blinkAt(t - this.blinkStart)),
      breath: 0.5 - 0.5 * Math.cos((2 * Math.PI * t) / (sleepy ? 4.6 : 3.4)),
      sway: clamp(this.hair.step(carried, dt), -26, 26) * amp,
      lift: clamp(this.lift.step(-hop, dt), -14, 14) * amp,
      ribbon: clamp(this.rib.step(carried, dt) * 0.0045, -0.14, 0.14) * amp,
    };
  }
}
