// Draws the live chibi: layers cut from one sticker (../chibi_live/, see build_layers.py there),
// each on a mesh bent in the vertex shader, eyes whose irises move and lids close, and the
// sticker's white border drawn anew around whatever shape she has this frame.
// All positions are pixels of the original sticker, y down.

const ORDER = ["back", "ribbon", "body", "face", "hair", "eyes", "lash", "flower"];
//        parallax: how much the layer follows a turn of the head; head: moves with the head; hair: sways
const LAYER = {
  back: { par: -0.35, parLow: 1.12, head: 1, hair: 1 }, ribbon: { par: 0.9, head: 1, ribbon: 1 },
  body: { body: 1 }, face: { par: 1, head: 1 }, hair: { par: 1.12, head: 1, hair: 1 },
  eyes: { par: 1.04, head: 1 }, lash: { par: 1.06, head: 1 }, flower: { par: 1.45, head: 1 },
};
const STEP = 20;          // mesh cell, px
const BORDER = 17;        // width of the white border, px
export const PAD = 40;    // room around the sticker for movement, px

const VERT = `
attribute vec2 aPos; attribute vec3 aLid;     // for the eyes: the lid lines at this x (top, bottom, closed)
uniform vec2 uSize, uYaw, uPar; uniform vec4 uBox, uFlags;   // flags: head, hair, ribbon, body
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
  gl_Position = vec4((q.x + PAD)/uSize.x*2. - 1., 1. - (q.y + PAD)/uSize.y*2., 0., 1.);
}`.replaceAll("PAD", PAD.toFixed(1));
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
precision mediump float; varying vec2 vUv; uniform sampler2D uTex; uniform vec2 uR;
float A(vec2 d) { return texture2D(uTex, vUv + d*uR).a; }
void main() {
  vec4 c = texture2D(uTex, vUv); float o = c.a;
  if (o < .995) {
    for (int i = 0; i < 20; i++) { float a = float(i)*.314159; vec2 d = vec2(cos(a), sin(a));
      o = max(o, max(A(d), max(A(d*.7), A(d*.35)))); }
  }
  gl_FragColor = c + vec4(vec3(.99), 1.)*(o - c.a);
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
    this.canvas = canvas; this.man = man; this.size = man.size.map((v) => v + 2 * PAD); this.img = img; this.lost = false;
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
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    this.tex = {};
    for (const n in this.img) {
      this.tex[n] = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, this.tex[n]);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, this.img[n]);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      if (two) gl.generateMipmap(gl.TEXTURE_2D);        // WebGL 1 has none for these sizes
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, two ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    }
    const mid = (man.eyes[0].x[man.eyes[0].x.length - 1] + man.eyes[1].x[0]) / 2;
    const lids = (x) => { const e = man.eyes[x < mid ? 0 : 1]; return [lerpAt(e.x, e.top, x), lerpAt(e.bx, e.bot, x), lerpAt(e.bx, e.shut, x)]; };
    this.mesh = {};
    for (const n of ORDER) {
      const eye = n === "eyes" || n === "lash";
      this.mesh[n] = grid(gl, man.layers[n === "eyes" ? "white" : n], eye ? 4 : STEP, eye ? lids : null);
    }
    this.quad = grid(gl, [-1, -1, 2, 2], 2);
    this.fbTex = gl.createTexture(); this.fb = gl.createFramebuffer();
  }

  resize(cssW, cssH, dpr) {
    const w = Math.round(cssW * dpr), h = Math.round(cssH * dpr);
    if (w === this.w && h === this.h) return;
    const gl = this.gl; this.w = w; this.h = h; this.canvas.width = w; this.canvas.height = h;
    this.ss = Math.min(2, 2048 / Math.max(w, h));       // drawn at twice the size, then averaged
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

  clear() {
    const gl = this.gl;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
  }

  // m: the numbers from RigMotion.step()
  draw(m) {
    if (this.lost || !this.w) return;
    const gl = this.gl, [W, H] = this.size, L = this.man.layers;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fb); gl.viewport(0, 0, this.fw, this.fh);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    for (const n of ORDER) {
      const eyes = n === "eyes", { p, u } = eyes ? this.pEyes : this.pLayer, o = LAYER[n], box = L[eyes ? "white" : n];
      gl.useProgram(p);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.tex[eyes ? "white" : n]); gl.uniform1i(u.uTex, 0);
      gl.uniform2f(u.uSize, W, H); gl.uniform4f(u.uBox, ...box);
      gl.uniform2f(u.uYaw, m.yaw, m.pitch); gl.uniform2f(u.uPar, o.par || 0, o.parLow ?? o.par ?? 0);
      gl.uniform4f(u.uFlags, o.head || 0, o.hair || 0, o.ribbon || 0, o.body || 0);
      gl.uniform1f(u.uT, m.t); gl.uniform1f(u.uAmp, m.amp); gl.uniform1f(u.uRoll, m.roll); gl.uniform1f(u.uBreath, m.breath);
      gl.uniform1f(u.uSway, m.sway); gl.uniform1f(u.uLift, m.lift); gl.uniform1f(u.uRib, m.ribbon);
      gl.uniform1f(u.uBlink, m.blink); gl.uniform1f(u.uLash, n === "lash" ? 1 : 0);
      if (eyes) {
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, this.tex.iris); gl.uniform1i(u.uIris, 1);
        gl.uniform4f(u.uIrisBox, ...L.iris); gl.uniform2f(u.uGaze, 8 * m.gazeX, 5 * m.gazeY);
        gl.uniform1f(u.uSoft, Math.max(0.8, (0.6 * W) / this.fw));
      }
      this.drawMesh(this.mesh[n]);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, this.w, this.h); gl.disable(gl.BLEND);
    gl.useProgram(this.pOut.p); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.fbTex);
    gl.uniform1i(this.pOut.u.uTex, 0); gl.uniform2f(this.pOut.u.uR, BORDER / W, BORDER / H);
    this.drawMesh(this.quad);
  }
}
