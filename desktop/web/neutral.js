// Her neutral stance as a layered model with physics (../chibi_live/p2l/neutral.p2lrt, made with PSD2Live
// from the same sticker): her head really turns, locks, ribbon and skirt swing by themselves. The model is
// drawn on a canvas of its own; Rig.drawModel puts that picture into the scene, with her sway and border.

const BOX = [-104, -265, 1536, 1536];                  // the model's canvas in pixels of the neutral sticker
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

export class Neutral {
  static async load(base) {
    const { P2LPlayer } = await import(base + "p2l/p2l.js");
    const get = async (f) => { const r = await fetch(base + "p2l/" + f); if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.arrayBuffer(); };
    const [wasm, model] = await Promise.all([get("p2l_runtime.wasm"), get("neutral.p2lrt")]);
    const { instance } = await WebAssembly.instantiate(wasm, {}), canvas = document.createElement("canvas");
    let side = 64;                                     // the canvas is never in the page: it is told its size
    Object.defineProperty(canvas, "clientWidth", { get: () => side }); Object.defineProperty(canvas, "clientHeight", { get: () => side });
    const player = await P2LPlayer.fromBytes(canvas, instance.exports, new Uint8Array(model));
    player.behaviors(0);                               // blinking, gaze and breath come from RigMotion
    return new Neutral(player, canvas, (v) => { side = v; });
  }
  constructor(player, canvas, resize) { Object.assign(this, { player, canvas, resize, box: BOX, body: 0, lost: false });
    canvas.addEventListener("webglcontextlost", () => { this.lost = true; }); }
  // m: the numbers from RigMotion.step(); scale: screen pixels per sticker pixel
  draw(dt, m, scale) {
    const p = this.player, set = (k, v) => p.setParameter("Param" + k, v), ratio = window.devicePixelRatio || 1;
    this.resize(Math.round(clamp(BOX[2] * scale * 1.25, 64, 1536)) / ratio);
    this.body += (m.yaw - this.body) * (1 - Math.exp(-2.5 * dt));              // the body follows the head
    set("AngleX", 17 * m.yaw); set("AngleY", -12 * m.pitch); set("AngleZ", clamp(95 * m.roll, -14, 14));
    set("BodyAngleX", 5 * this.body); set("BodyAngleZ", 2.5 * this.body);
    set("EyeBallX", clamp(0.9 * m.gazeX, -1, 1)); set("EyeBallY", clamp(-0.8 * m.gazeY, -1, 1));
    set("EyeLOpen", 1 - m.blink); set("EyeROpen", 1 - m.blink); set("Breath", m.breath * m.amp);
    p.update(Math.min(dt, 0.05)); p.draw();
    return this.canvas;
  }
}
