// Draws the live chibi: layers cut from one sticker (../chibi_live/, see build_layers.py there),
// each on a mesh bent in the vertex shader, eyes whose irises move and lids close, and the
// sticker's white border drawn anew around whatever shape she has this frame.
// All positions are pixels of the original sticker, y down; `view` places them in the window. The
// canvas covers the window and never moves: her sway and hops are part of `view`, so the browser
// copies the pixels as they are (a moving canvas is resampled every frame, which blurs it).

const ORDER = ["back", "ribbon", "body", "face", "hair", "eyes", "lash", "flower"];
//        parallax: how much the layer follows a turn of the head; head: moves with the head; hair: sways
const LAYER = {
  back: { par: -0.35, parLow: 1.12, head: 1, hair: 1 }, ribbon: { par: 0.9, head: 1, ribbon: 1 },
  body: { body: 1 }, face: { par: 1, head: 1 }, hair: { par: 1.12, head: 1, hair: 1 },
  eyes: { par: 1.04, head: 1 }, lash: { par: 1.06, head: 1 }, flower: { par: 1.45, head: 1 },
};
const STEP = 20;          // mesh cell, px
const BORDER = 17;        // width of the white border, px

const VERT = `
attribute vec2 aPos; attribute vec3 aLid;     // for the eyes: the lid lines at this x (top, bottom, closed)
uniform vec2 uYaw, uPar; uniform vec3 uVx, uVy; uniform vec4 uBox, uFlags;   // flags: head, hair, ribbon, body
uniform float uT, uAmp, uRoll, uBreath, uSway, uLift, uRib, uBlink, uLash;
varying vec2 vUv, vP; varying vec3 vLid;
vec2 turn(vec2 q, vec2 c, float a) { q -= c; return c + vec2(q.x*cos(a) - q.y*sin(a), q.x*sin(a) + q.y*cos(a)); }
void main() {
  vec2 p = aPos, q = p;
  if (uLash > .5) { float r = p.y - aLid.x;               // the lash rides on the lid; its tail folds up
    r = r > 6. ? 6. + (r - 6.)*(1. - uBlink) : r*(1. - .35*uBlink);
    q.y = aLid.x + uBlink*(aLid.z - aLid.x) + r; }
  float side = (p.x - 650.)/550.;
  float k = uFlags.y*smoothstep(430., 1000., p.y)*(.35 + .65*abs(side));
  q.x += k*(uSway + uAmp*(8.*sin(uT*1.25 - p.y*.007 + side*1.6) + 3.*sin(uT*2.1 - p.y*.013 + side*4.)));
  q.y += k*(uLift + uAmp*4.*sin(uT*1.05 + side*3.));
  if (uFlags.z > .5) { float d = length(p - vec2(950., 285.));
    q = turn(q, vec2(950., 285.), smoothstep(20., 380., d)*(uRib + uAmp*.02*sin(uT*1.5 - d*.008))); q.y += .4*uLift*smoothstep(60., 380., d); }
  // the head as a shallow dome: its middle moves most, its outline stays
  vec2 s = (p - vec2(650., 330.))/vec2(370., 330.);
  float par = mix(uPar.x, uPar.y, max(smoothstep(570., 605., p.y), smoothstep(780., 850., p.x)));
  q += par*max(0., 1. - dot(s, s))*uYaw*vec2(24., 15.);
  float h = uFlags.x*(1. - uFlags.y*smoothstep(540., 1000., p.y));
  q = turn(q, vec2(655., 565.), uRoll*h);
  q.y -= uBreath*uAmp*4.*h;
  if (uFlags.w > .5) {
    q.y -= uBreath*uAmp*4.*(1. - smoothstep(590., 960., p.y));
    q.x += (p.x - 655.)*.012*uBreath*uAmp*smoothstep(560., 640., p.y)*(1. - smoothstep(700., 860., p.y));
    float hem = smoothstep(780., 1030., p.y)*smoothstep(.3, 1., abs(p.x - 655.)/300.);
    q.x += hem*(.3*uSway + uAmp*3.*sin(uT*1.25 - 1.2 + side*2.));
  }
  vUv = (p - uBox.xy)/uBox.zw; vP = p; vLid = aLid;
  gl_Position = vec4(dot(uVx, vec3(q, 1.)), dot(uVy, vec3(q, 1.)), 0., 1.);
}`;
const FRAG = `
precision mediump float; varying vec2 vUv; uniform sampler2D uTex;
void main() { gl_FragColor = texture2D(uTex, vUv, -.6); }`;
const FRAG_EYES = `
precision highp float; varying vec2 vUv, vP; varying vec3 vLid;
uniform sampler2D uTex, uIris; uniform vec4 uIrisBox; uniform vec2 uGaze; uniform float uBlink, uSoft;
void main() {
  float top = mix(vLid.x, vLid.z, uBlink), bot = mix(vLid.y, vLid.z, uBlink*uBlink);
  float open = smoothstep(top - uSoft, top + uSoft, vP.y)*(1. - smoothstep(bot - uSoft, bot + uSoft, vP.y))
             * smoothstep(0., 3., bot - top);
  vec4 white = texture2D(uTex, vUv);
  vec2 iuv = (vP - uGaze - uIrisBox.xy)/uIrisBox.zw;
  vec4 iris = texture2D(uIris, iuv, -.6);
  if (iuv.x < 0. || iuv.x > 1. || iuv.y < 0. || iuv.y > 1.) iris = vec4(0.);
  vec3 c = white.rgb*mix(.82, 1., smoothstep(0., 16., vP.y - top));      // shade under the lid
  gl_FragColor = vec4(iris.rgb + c*(1. - iris.a), 1.)*open;
}`;
const VERT_Q = `attribute vec2 aPos; varying vec2 vUv; void main() { vUv = aPos*.5 + .5; gl_Position = vec4(aPos, 0., 1.); }`;
// white border: anything within uR of her (the white gaps between curls are part of the layers)
const FRAG_OUT = `
precision mediump float; varying vec2 vUv; uniform sampler2D uTex; uniform vec2 uR, uPx;
float A(vec2 d) { return texture2D(uTex, vUv + d*uR).a; }
void main() {
  vec4 c = texture2D(uTex, vUv); float o = c.a;
  if (o < .995) {
    for (int i = 0; i < 20; i++) { float a = float(i)*.314159; vec2 d = vec2(cos(a), sin(a));
      o = max(o, max(A(d), max(A(d*.7), A(d*.35)))); }
  }
  // a little sharpening, for what the scaling down softens
  vec4 n = texture2D(uTex, vUv + vec2(uPx.x, 0.)) + texture2D(uTex, vUv - vec2(uPx.x, 0.))
         + texture2D(uTex, vUv + vec2(0., uPx.y)) + texture2D(uTex, vUv - vec2(0., uPx.y));
  if (c.a > .99 && n.a > 3.96) c.rgb = clamp(c.rgb + SHARP*(c.rgb - .25*n.rgb), 0., 1.);
  gl_FragColor = c + vec4(vec3(.99), 1.)*(o - c.a);
}`.replace("SHARP", "0.45");
// two pictures of a clip, mixed; four samples a pixel
const VERT_C = `attribute vec2 aPos; uniform vec4 uBox; uniform vec3 uVx, uVy; varying vec2 vUv;
void main() { vUv = aPos*.5 + .5; vec3 q = vec3(uBox.xy + vUv*uBox.zw, 1.); gl_Position = vec4(dot(uVx, q), dot(uVy, q), 0., 1.); }`;
const FRAG_C = `
precision mediump float; varying vec2 vUv; uniform sampler2D uA, uB; uniform float uMa, uMb; uniform vec4 uD;  // uD: uv per pixel, x and y
vec4 S(sampler2D t) { return .25*(texture2D(t, vUv + .125*uD.xy + .375*uD.zw, -1.2) + texture2D(t, vUv - .125*uD.xy - .375*uD.zw, -1.2)
  + texture2D(t, vUv + .375*uD.xy - .125*uD.zw, -1.2) + texture2D(t, vUv - .375*uD.xy + .125*uD.zw, -1.2)); }
void main() { gl_FragColor = uMa*S(uA) + uMb*S(uB); }`;

// a picture of a pose, or a piece of one, moved as a whole (uX, uY: an affine map in sticker pixels)
const END_SCALE = 0.6;      // pixels of end.webp per sticker pixel (OUT_SCALE in build_clip.py)
const VERT_P = `
attribute vec2 aPos; uniform vec4 uBox; uniform vec3 uVx, uVy, uX, uY; varying vec2 vUv;
void main() {
  vUv = aPos*.5 + .5; vec3 p = vec3(uBox.xy + vUv*uBox.zw, 1.), s = vec3(dot(uX, p), dot(uY, p), 1.);
  gl_Position = vec4(dot(uVx, s), dot(uVy, s), 0., 1.);
}`;

// a layer of a puppet: turned as a whole, hair also sways towards its ends (uSway: px, from height, to height, phase)
const VERT_L = `
attribute vec2 aPos; uniform vec4 uBox, uSway; uniform vec3 uVx, uVy, uX, uY; varying vec2 vUv;
void main() {
  vUv = aPos*.5 + .5; vec3 p = vec3(uBox.xy + vUv*uBox.zw, 1.), s = vec3(dot(uX, p), dot(uY, p), 1.);
  float k = smoothstep(uSway.y, uSway.z, p.y);
  s.x += uSway.x*k*sin(uSway.w - p.y*.006); s.y += .25*uSway.x*k*sin(uSway.w*.8 - p.x*.004);
  gl_Position = vec4(dot(uVx, s), dot(uVy, s), 0., 1.);
}`;

const lerpAt = (xs, ys, x) => {
  if (x <= xs[0]) return ys[0];
  for (let i = 1; i < xs.length; i++) if (x <= xs[i]) return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1]);
  return ys[ys.length - 1];
};

function program(gl, vs, fs) {
  const p = gl.createProgram();
  for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
    const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.bindAttribLocation(p, 0, "aPos"); gl.bindAttribLocation(p, 1, "aLid"); gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(gl.getProgramInfoLog(p));
  const u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) || 0;
  for (let i = 0; i < n; i++) { const a = gl.getActiveUniform(p, i).name; u[a] = gl.getUniformLocation(p, a); }
  return { p, u };
}

// A grid over `box`; lids(x) adds the lid lines for the eye layers.
function grid(gl, [x, y, w, h], step, lids) {
  const nx = Math.ceil(w / step), ny = Math.ceil(h / step), v = [], idx = [];
  for (let j = 0; j <= ny; j++) for (let i = 0; i <= nx; i++) {
    const px = x + (w * i) / nx; v.push(px, y + (h * j) / ny, ...(lids ? lids(px) : [0, 0, 0]));
  }
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const a = j * (nx + 1) + i, b = a + nx + 1; idx.push(a, a + 1, b, a + 1, b + 1, b);
  }
  const vb = gl.createBuffer(), ib = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, vb); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(v), gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(idx), gl.STATIC_DRAW);
  return { vb, ib, n: idx.length };
}

export class Rig {
  // Resolves to a Rig, or rejects when WebGL or the layers are not available.
  static async load(canvas, base) {
    const get = async (n) => { const r = await fetch(base + n); if (!r.ok) throw new Error(`${n}: ${r.status}`); return r; };
    const man = await (await get("rig.json")).json();
    const names = Object.keys(man.layers), img = {};
    await Promise.all(names.map((n) => new Promise((ok, no) => {
      const i = new Image(); i.onload = () => { img[n] = i; ok(); }; i.onerror = () => no(new Error("layer " + n)); i.src = `${base}${n}.webp`;
    })));
    return new Rig(canvas, man, img);
  }

  constructor(canvas, man, img) {
    this.canvas = canvas; this.man = man; this.clips = {}; this.img = img; this.lost = false;
    const o = { alpha: true, premultipliedAlpha: true, antialias: false, depth: false };
    this.gl = canvas.getContext("webgl2", o) || canvas.getContext("webgl", o);
    if (!this.gl) throw new Error("no WebGL");
    canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); this.lost = true; });
    canvas.addEventListener("webglcontextrestored", () => { this.lost = false; this.w = 0; this.setup(); });
    this.setup();
  }

  setup() {
    const gl = this.gl, man = this.man, two = typeof WebGL2RenderingContext !== "undefined" && gl instanceof WebGL2RenderingContext;
    this.pLayer = program(gl, VERT, FRAG); this.pEyes = program(gl, VERT, FRAG_EYES); this.pOut = program(gl, VERT_Q, FRAG_OUT);
    this.pClip = program(gl, VERT_C, FRAG_C); this.pPose = program(gl, VERT_P, FRAG_C); this.pPart = program(gl, VERT_L, FRAG);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    this.tex = {}; this.two = two;
    for (const n in this.img) this.tex[n] = this.texture(this.img[n]);
    for (const n in this.clips) this.clips[n].tex = [];
    const mid = (man.eyes[0].x[man.eyes[0].x.length - 1] + man.eyes[1].x[0]) / 2;
    const lids = (x) => { const e = man.eyes[x < mid ? 0 : 1]; return [lerpAt(e.x, e.top, x), lerpAt(e.bx, e.bot, x), lerpAt(e.bx, e.shut, x)]; };
    this.mesh = {};
    for (const n of ORDER) {
      const eye = n === "eyes" || n === "lash";
      this.mesh[n] = grid(gl, man.layers[n === "eyes" ? "white" : n], eye ? 4 : STEP, eye ? lids : null);
    }
    this.quad = grid(gl, [-1, -1, 2, 2], 2); this.net = grid(gl, [-1, -1, 2, 2], 2 / 24);
    this.fbTex = gl.createTexture(); this.fb = gl.createFramebuffer();
  }

  texture(img) {
    const gl = this.gl, t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    if (this.two) gl.generateMipmap(gl.TEXTURE_2D);        // WebGL 1 has none for these sizes
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, this.two ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    return t;
  }

  // the pictures of a clip (frames, then the sticker) and their box in sticker pixels
  // extra: what she does in the pose (loops.js): { loop, img: { a_left: picture, ... }, box: { e_blink: box, ... } }
  addClip(name, img, box, extra = null) {
    const names = extra ? Object.keys(extra.img) : [];
    this.clips[name] = { img: img.concat(names.map((n) => extra.img[n])), box, end: img.length - 1, extra, at: Object.fromEntries(names.map((n, i) => [n, img.length + i])), tex: [] };
  }

  // Brings a clip into graphics memory, `most` pictures a call so that no frame is held up, and
  // drops the others but the last one used (a clip takes about 20 MB).
  prepare(name, most = 99) {
    const c = this.clips[name];
    if (!c || this.lost) return;
    if (this.recent !== name) {
      for (const n in this.clips) if (n !== name && n !== this.recent) { this.clips[n].tex.forEach((t) => this.gl.deleteTexture(t)); this.clips[n].tex = []; }
      this.recent = name;
    }
    while (c.tex.length < c.img.length && most-- > 0) c.tex.push(this.texture(c.img[c.tex.length]));
  }

  // view: [a, b, c, d, e, f], sticker pixels to window points: X = a x + c y + e, Y = b x + d y + f
  setView(v) {
    this.k = Math.hypot(v[0], v[1]) * this.w / this.cssW;             // canvas pixels per sticker pixel
    this.vx = [2 * v[0] / this.cssW, 2 * v[2] / this.cssW, 2 * v[4] / this.cssW - 1];
    this.vy = [-2 * v[1] / this.cssH, -2 * v[3] / this.cssH, 1 - 2 * v[5] / this.cssH];
  }

  resize(cssW, cssH, dpr) {
    this.cssW = cssW; this.cssH = cssH;
    const w = Math.round(cssW * dpr), h = Math.round(cssH * dpr);
    if (w === this.w && h === this.h) return;
    const gl = this.gl; this.w = w; this.h = h; this.canvas.width = w; this.canvas.height = h;
    this.ss = 1;                                        // the layers are smooth-edged: no need to draw larger
    this.fw = Math.round(w * this.ss); this.fh = Math.round(h * this.ss);
    gl.bindTexture(gl.TEXTURE_2D, this.fbTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, this.fw, this.fh, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    for (const [k, v] of [["WRAP_S", "CLAMP_TO_EDGE"], ["WRAP_T", "CLAMP_TO_EDGE"], ["MIN_FILTER", "LINEAR"], ["MAG_FILTER", "LINEAR"]])
      gl.texParameteri(gl.TEXTURE_2D, gl["TEXTURE_" + k], gl[v]);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.fbTex, 0);
  }

  drawMesh(m) {
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, m.vb); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, m.ib);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 20, 0);
    gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 20, 8);
    gl.drawElements(gl.TRIANGLES, m.n, gl.UNSIGNED_SHORT, 0);
  }

  // m: the numbers from RigMotion.step()
  draw(m) {
    if (this.lost || !this.w) return;
    const gl = this.gl, L = this.man.layers;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fb); gl.viewport(0, 0, this.fw, this.fh);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    for (const n of ORDER) {
      const eyes = n === "eyes", { p, u } = eyes ? this.pEyes : this.pLayer, o = LAYER[n], box = L[eyes ? "white" : n];
      gl.useProgram(p);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.tex[eyes ? "white" : n]); gl.uniform1i(u.uTex, 0);
      gl.uniform3f(u.uVx, ...this.vx); gl.uniform3f(u.uVy, ...this.vy); gl.uniform4f(u.uBox, ...box);
      gl.uniform2f(u.uYaw, m.yaw, m.pitch); gl.uniform2f(u.uPar, o.par || 0, o.parLow ?? o.par ?? 0);
      gl.uniform4f(u.uFlags, o.head || 0, o.hair || 0, o.ribbon || 0, o.body || 0);
      gl.uniform1f(u.uT, m.t); gl.uniform1f(u.uAmp, m.amp); gl.uniform1f(u.uRoll, m.roll); gl.uniform1f(u.uBreath, m.breath);
      gl.uniform1f(u.uSway, m.sway); gl.uniform1f(u.uLift, m.lift); gl.uniform1f(u.uRib, m.ribbon);
      gl.uniform1f(u.uBlink, m.blink); gl.uniform1f(u.uLash, n === "lash" ? 1 : 0);
      if (eyes) {
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, this.tex.iris); gl.uniform1i(u.uIris, 1);
        gl.uniform4f(u.uIrisBox, ...L.iris); gl.uniform2f(u.uGaze, 8 * m.gazeX, 5 * m.gazeY);
        gl.uniform1f(u.uSoft, Math.max(0.8, 0.6 / (this.k * this.ss)));
      }
      this.drawMesh(this.mesh[n]);
    }
    const [W, H] = this.man.size, M = 60;
    this.border([-M, -M, W + M, H + M]);
  }

  // what was drawn into the frame buffer, with the white border, to the window; only inside `area` (sticker pixels)
  border([ax, ay, bx, by]) {
    const gl = this.gl;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, this.w, this.h); gl.disable(gl.BLEND);
    gl.useProgram(this.pOut.p); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.fbTex);
    gl.uniform1i(this.pOut.u.uTex, 0); gl.uniform2f(this.pOut.u.uR, BORDER * this.k / this.w, BORDER * this.k / this.h);
    gl.uniform2f(this.pOut.u.uPx, 1 / this.w, 1 / this.h);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    const xs = [], ys = [];          // only where she can be: the border pass is the costly one
    for (const [x, y] of [[ax, ay], [bx, ay], [ax, by], [bx, by]]) {
      xs.push((this.vx[0] * x + this.vx[1] * y + this.vx[2] + 1) / 2 * this.w); ys.push((this.vy[0] * x + this.vy[1] * y + this.vy[2] + 1) / 2 * this.h);
    }
    const x0 = Math.max(0, Math.floor(Math.min(...xs))), y0 = Math.max(0, Math.floor(Math.min(...ys)));
    gl.enable(gl.SCISSOR_TEST); gl.scissor(x0, y0, Math.max(0, Math.ceil(Math.max(...xs)) - x0), Math.max(0, Math.ceil(Math.max(...ys)) - y0));
    this.drawMesh(this.quad); gl.disable(gl.SCISSOR_TEST);
  }

  // Pictures `from` and `to` of a clip (1 .. frames, then the sticker), `mix` of the later one.
  // from = 0 is the rig: call draw() first, it is mixed in here.
  drawClip(name, { from, to, mix }) {
    const gl = this.gl, c = this.clips[name];
    if (this.lost || !this.w || !c) return;
    this.prepare(name);
    const { p, u } = this.pClip, [, , bw, bh] = c.box, r = 1 / this.k, dx = [this.vx[0], this.vx[1]], n = Math.hypot(...dx);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, this.w, this.h);
    if (from > 0) { gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.disable(gl.BLEND); }
    else { gl.enable(gl.BLEND); gl.blendColor(0, 0, 0, 1 - mix); gl.blendFunc(gl.ONE, gl.CONSTANT_ALPHA); }
    gl.useProgram(p); gl.uniform4f(u.uBox, ...c.box); gl.uniform3f(u.uVx, ...this.vx); gl.uniform3f(u.uVy, ...this.vy);
    const tex = (unit, loc, i) => { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, c.tex[i]); gl.uniform1i(loc, unit); };
    tex(0, u.uA, Math.max(0, from - 1)); tex(1, u.uB, to - 1);
    gl.uniform1f(u.uMa, from > 0 ? 1 - mix : 0); gl.uniform1f(u.uMb, mix);
    // one canvas pixel to the right and down, in the clip's texture (she only turns by a few degrees)
    gl.uniform4f(u.uD, r * dx[0] / n / bw, r * dx[1] / n / bh, -r * dx[1] / n / bw, r * dx[0] / n / bh);
    this.drawMesh(this.quad); gl.disable(gl.BLEND);
  }

  // She stays in the pose of a clip and does what `state` (Play.state() of loops.js) says.
  drawPose(name, state) {
    const gl = this.gl, c = this.clips[name];
    if (this.lost || !this.w || !c) return;
    this.prepare(name);
    const L = c.extra.loop, E = END_SCALE, { p, u } = this.pPose;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, this.w, this.h);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(p); gl.uniform3f(u.uVx, ...this.vx); gl.uniform3f(u.uVy, ...this.vy); gl.uniform1f(u.uMb, 0);
    const a0 = [this.vx[0], this.vx[1]], n = Math.hypot(...a0), px = 1 / this.k;
    // picture i in its box, turned by deg about (cx, cy), scaled, shifted
    const one = (i, box, cx, cy, deg, dx, dy, sx, sy, alpha) => {
      if (alpha < 0.004) return;
      const a = deg * Math.PI / 180, k = Math.cos(a), z = Math.sin(a), A = k * sx, B = z * sx, C = -z * sy, D = k * sy;
      gl.uniform4f(u.uBox, ...box); gl.uniform3f(u.uX, A, C, cx - A * cx - C * cy + dx); gl.uniform3f(u.uY, B, D, cy - B * cx - D * cy + dy);
      for (const [unit, loc] of [[1, u.uB], [0, u.uA]]) { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, c.tex[i]); gl.uniform1i(loc, unit); }
      gl.uniform1f(u.uMa, alpha);
      gl.uniform4f(u.uD, px * a0[0] / n / box[2], px * a0[1] / n / box[3], -px * a0[1] / n / box[2], px * a0[0] / n / box[3]);
      this.drawMesh(this.quad);
    };
    const b = state.body, fx = c.box[0] + L.feet[0] / E, fy = c.box[1] + L.feet[1] / E;
    const her = (i, box) => one(i, box, fx, fy, b.turn, 0, 0, b.sx, b.sy, 1);
    her(state.frame ? c.at["a_" + state.frame] : c.end, c.box);
    for (const k of state.patches) her(c.at["e_" + k], c.extra.box["e_" + k]);
    for (const k in state.pieces) {
      const [dx, dy, deg, alpha] = state.pieces[k], q = c.extra.box["l_" + k];
      one(c.at["l_" + k], q, q[0] + q[2] / 2, q[1] + q[3] / 2, deg, dx / E, dy / E, 1, 1, alpha);
    }
    gl.disable(gl.BLEND);
  }

  // A pose as a puppet: c.extra.puppet = { layers: [{ name, part, box }], neck, wrist, ankle }, back to front.
  drawPuppet(name, { parts, patches, t, amp }) {
    const gl = this.gl, c = this.clips[name];
    if (this.lost || !this.w || !c) return;
    this.prepare(name);
    const P = c.extra.puppet, { p, u } = this.pPart, one = [1, 0, 0, 1, 0, 0];
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fb); gl.viewport(0, 0, this.fw, this.fh);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(p); gl.uniform3f(u.uVx, ...this.vx); gl.uniform3f(u.uVy, ...this.vy); gl.activeTexture(gl.TEXTURE0); gl.uniform1i(u.uTex, 0);
    const turn = (deg, [x, y]) => { const a = deg * Math.PI / 180, k = Math.cos(a), n = Math.sin(a); return [k, n, -n, k, x - k * x + n * y, y - n * x - k * y]; };
    const head = turn(parts.head || 0, P.neck), sway = [6 * amp, P.neck[1] - 60, P.neck[1] + 560, 1.5 * t];
    const M = { back: turn((parts.hair || 0), P.neck), ribbon: head, head, hand: turn(parts.hand || 0, P.wrist), foot: turn(parts.foot || 0, P.ankle) };
    const draw = (i, box, m, s = null) => {
      gl.uniform4f(u.uBox, ...box); gl.uniform3f(u.uX, m[0], m[2], m[4]); gl.uniform3f(u.uY, m[1], m[3], m[5]); gl.uniform4f(u.uSway, ...(s || [0, 0, 1, 0]));
      gl.bindTexture(gl.TEXTURE_2D, c.tex[i]); this.drawMesh(s ? this.net : this.quad);
    };
    for (const l of P.layers) {
      const b = l.box, v = parts[l.name]; let m = M[l.part] || one, s = l.part === "back" ? sway : l.part === "ribbon" ? [5 * amp, b[1] + 60, b[1] + b[3], 1.9 * t + 1] : l.part === "head" ? [5 * amp, P.neck[1] + 20, P.neck[1] + 520, 1.5 * t + 0.5] : null;
      if (Array.isArray(v)) { const x = b[0] + b[2] / 2, y = b[1] + b[3] / 2, k = v[2]; m = [k, 0, 0, k, x - k * x + v[0], y - k * y + v[1]]; }
      else if (l.name.startsWith("spark")) { const k = 1 + 0.14 * amp * Math.sin(2.6 * t + 1.7 * b[0]), x = b[0] + b[2] / 2, y = b[1] + b[3] / 2; m = [k, 0, 0, k, x - k * x, y - k * y]; }
      draw(c.at["p_" + l.name], b, m, s);
      if (l.name === "head") for (const k of patches) draw(c.at["e_" + k], c.extra.box["e_" + k], head);
    }
    this.border([c.box[0] - 40, c.box[1] - 40, c.box[0] + c.box[2] + 40, c.box[1] + c.box[3] + 40]);
  }
}
