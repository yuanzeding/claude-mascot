// Sticker character (Q版 chibi, or CrossPet's Claude) for the desktop mascot.
// Python (pywebview) calls window.mascot.update(state) about once a second,
// window.mascot.look(dx, dy) ~10x a second with the cursor offset from her, and
// window.mascot.settings(o) when Settings change. She follows what Claude is doing,
// breathes, sways, leans toward the mouse, hops on alerts and crossfades between stickers.
import { SETS, lineKey } from "./sprite_sets.js";
import { spriteKey, poolFor, choose, maySwitch, motionKind, motion, leanFromOffset, rotateMs, ALERTS }
  from "./sprite_logic.js";
import { Rig } from "./rig.js";
import { RigMotion, Transit, Carry, lookFromOffset } from "./rig_logic.js";
import { LOOPS, Play } from "./loops.js";
import { Neutral } from "./neutral.js";

const $ = (id) => document.getElementById(id);
const api = () => (window.pywebview && window.pywebview.api) || null;
const q = new URLSearchParams(location.search);
const set = SETS[q.get("set")] || SETS.chibi;
const size = parseInt(q.get("size") || "160", 10);
document.documentElement.style.setProperty("--h", size + "px");
document.documentElement.style.setProperty("--w", Math.round(size * set.widthRatio) + "px");
if (set.pixelated) document.documentElement.classList.add("pixelated");

let state = null;
const opt = { quietBubble: false, hops: true, calm: false, lines: true };
let react = null;                         // {key, until, hopFrom}
let curKey = null, keySince = -1e9, curName = null, changedAt = -1e9, nextRotate = 0;
let alertSince = 0, alertId = null, sayUntil = 0, nextBlink = 0;
const recent = [];                        // last pictures shown, newest last
let lean = 0, leanTarget = 0, lastLook = 0;
let front = $("imgA"), back = $("imgB");
// the live rig ("@live" in a set's pools): drawn on a canvas in place of a sticker
const LIVE = "@live";
let neutral = null;                       // her neutral stance as a model with physics; without it the rig draws it
let rig = null, rigMotion = null, look = [0, 0], lastFrame = 0;
const density = () => Math.max(2, window.devicePixelRatio || 1);   // canvas pixels per screen point
// stickers she moves into through in-between frames (set.live.clips), (see rig.js)
const clips = {}, transit = new Transit(clips),     // clips: name -> { frames, pace }
   carry = new Carry(), play = new Play();              // play: what she does while in a pose (loops.js)
let target = null, sticker = null, arrived = -1e9;   // sticker: a plain one, up or waiting for her to be neutral
let lines = {};

// preload every sticker (and blink frames) so crossfades never wait for the disk
const all = new Set(Object.values(set.pools).flat().concat(Object.values(set.blink)));
if (set.festival) for (const m of [1, 10, 12]) for (const d of [1, 2, 6, 24, 30, 31]) {
  const f = set.festival(new Date(2026, m - 1, d)); if (f) all.add(f);
}
all.delete(LIVE);
if (set.live) all.add(set.live.still);
for (const n of all) { const i = new Image(); i.src = set.src(n); }
if (set.live) {
  Rig.load($("live"), set.live.base).then((r) => {
    rigMotion = new RigMotion(); rig = r;
    if (curName === LIVE) { curName = null; show(LIVE); }
    for (const n of set.live.clips || []) loadClip(r, n).catch((e) => console.warn("clip", n, e));     // until then the plain stickers
  }).catch((e) => console.warn("live rig not available, showing stickers:", e));
  Neutral.load(set.live.base).then((n) => { neutral = n; }).catch((e) => console.warn("neutral model not available:", e));
}
if (set.linesUrl) fetch(set.linesUrl).then((r) => r.json()).then((j) => { lines = j.lines || {}; }).catch(() => {});

async function loadClip(r, name) {
  const base = `${set.live.base}clips/${name}/`, a = await fetch(base + "clip.json");
  if (!a.ok) throw new Error("clip.json " + a.status);
  const { box, frames, pace } = await a.json();
  const img = await Promise.all([...Array(frames).keys()].map((i) => i + 1).concat("end").map(async (n) => {
    const i = new Image(); i.src = `${base}${n}.webp`; await i.decode(); return i;
  }));
  const loop = LOOPS[name]; let extra = null;
  if (loop) {                                             // the pictures of what she does there
    const json = async (f) => (await fetch(base + f)).json(), eyes = loop.patches.length ? (await json("loop.json")).patches : {};
    extra = { img: {}, box: {}, puppet: await json("puppet.json") };
    for (const l of extra.puppet.layers) extra.box["p_" + l.name] = l.box;
    for (const n of loop.patches) extra.box["e_" + n] = eyes[n];
    await Promise.all(Object.keys(extra.box).map(async (n) => {
      const i = extra.img[n] = new Image(); i.src = `${base}${n}.webp`; await i.decode();
    }));
  }
  r.addClip(name, img, box, extra); clips[name] = { frames, pace };
}

// Sticker pixels to window points: her feet at the stickers' place, as large as the stickers, which
// are cropped to the figure (`fit` is that box in the neutral one), then the body's motion m, which
// turns and stretches her about the feet, like #body's transform.
function view(m) {
  const [fx, fy, fr, fb] = set.live.fit, k = Math.min(size * set.widthRatio / (fr - fx), size / (fb - fy));
  const ox = innerWidth / 2, oy = innerHeight - 10, cx = (fx + fr) / 2, a = m.rot * Math.PI / 180, c = Math.cos(a), n = Math.sin(a);
  const A = c * m.sx * k, B = n * m.sx * k, C = -n * m.sy * k, D = c * m.sy * k;
  return [A, B, C, D, ox - A * cx - C * fb, oy + m.y - B * cx - D * fb];
}

function lineFor(pose) {
  const l = lines[lineKey(pose)];
  return Array.isArray(l) && l.length ? l[Math.floor(Math.random() * l.length)] : null;
}

function say(text, ms = 3500) {
  if (!text || !opt.lines) return;
  sayUntil = performance.now() + ms;
  $("bubble").classList.remove("hidden");
  $("bubble").classList.add("say");
  $("l1").textContent = text;
  setTimeout(() => { if (performance.now() >= sayUntil && state) render(state); }, ms + 50);
}

function show(name) {
  if (name === curName) return;
  curName = name; changedAt = performance.now();
  recent.push(name); if (recent.length > 8) recent.shift();
  if (rig && (name === LIVE || clips[name])) {
    target = name === LIVE ? null : name;
    if ($("actor").style.opacity !== "1") transit.jump(target);     // from a plain sticker: a crossfade
    sticker = null;
    $("actor").style.opacity = 1; front.style.opacity = back.style.opacity = 0;
    back.onload = null;                              // a sticker still loading must not come up over her
    return;
  }
  sticker = name; target = null;
  if (!rig || !transit.clip) showSticker();          // else when she is back to neutral
}

function showSticker() {
  const name = sticker, b = back;
  $("actor").style.opacity = 0; changedAt = performance.now();
  b.onload = () => { b.style.opacity = 1; front.style.opacity = 0; back = front; front = b; };
  b.src = set.src(name === LIVE ? set.live.still : name);
}

function effectiveKey(now) {
  if (react && now < react.until) return react.key;
  react = null;
  return spriteKey(state, set.pools);
}

// calm motion with a set that has a still picture: show it, except for alerts
const poolOf = (key) => (opt.calm && set.calmPicture && !ALERTS.has(key) ? [set.calmPicture] : poolFor(set, key));

function pickSticker(now) {
  const key = effectiveKey(now);
  if (curKey === null || (key !== curKey && maySwitch(curKey, key, now - keySince))) {
    curKey = key; keySince = now;
    show(choose(poolOf(key), recent));
    nextRotate = now + rotateMs(key) * (0.8 + 0.4 * Math.random());
    if (react && react.say) say(lineFor(curName));
  } else if (key === curKey && now >= nextRotate) {
    show(choose(poolOf(key), recent));
    nextRotate = now + rotateMs(key) * (0.8 + 0.4 * Math.random());
    if (key === "idle" && Math.random() < 0.25) say(lineFor(curName));   // a little idle chatter
  }
  // blink: some poses have a closed-eyes frame
  const blink = set.blink[curName];
  if (blink && now >= nextBlink && now - changedAt > 500) {
    const name = curName;
    front.src = set.src(blink);
    setTimeout(() => { if (curName === name) front.src = set.src(name); }, 140);
    nextBlink = now + 2500 + 3500 * Math.random();
  }
  return curKey;
}

function render(s) {
  document.body.className = s.mood;
  if (performance.now() < sayUntil) return;               // a line is being said
  $("bubble").classList.remove("say");
  $("l1").textContent = s.lines[0]; $("l2").textContent = s.lines[1];
  const pct = Math.round(100 * s.ctx);
  $("ctxfill").style.width = pct + "%";
  $("ctxfill").style.background = s.ctx < 0.5 ? "#4caf50" : s.ctx < 0.8 ? "#ffa000" : "#e53935";
  $("ctxtxt").textContent = "ctx " + pct + "%";
  $("badge").style.display = s.pending > 1 ? "block" : "none";
  $("badge").textContent = s.pending;
  $("bubble").classList.toggle("hidden", opt.quietBubble && !s.alert && s.mood !== "offline");
}

function setReact(key, ms, { hop = false, talk = false } = {}) {
  if (!set.pools[key]) return;
  const now = performance.now();
  react = { key, until: now + ms, hopFrom: hop ? now : null, say: talk };
}

let lookMoved = -1e9;
function setLook(dx, dy) {
  leanTarget = leanFromOffset(dx);
  const l = lookFromOffset(dx, dy);
  if (Math.abs(l[0] - look[0]) + Math.abs(l[1] - look[1]) > 0.01) lookMoved = performance.now();
  look = l;
}

window.mascot = {
  update(s) {
    state = s;
    render(s);
    const id = s.alert ? s.alert.id : null;
    if (id !== null && id !== alertId) { alertSince = performance.now(); react = null; }   // new alert: at once
    alertId = id;
  },
  look(dx, dy) { setLook(dx, dy); lastLook = performance.now(); },
  ack() { setReact("ack", 1800, { hop: true, talk: true }); },
  settings(o) {
    const calmChanged = !!o.calm !== opt.calm;
    Object.assign(opt, o);
    if (calmChanged && set.calmPicture) curKey = null;   // re-pick: animated <-> still
    if (state) render(state);
  },
};

// --- click vs drag (pywebview drags the window from the drag regions)
let down = null;
addEventListener("pointerdown", (e) => { if (e.button === 0) down = [e.screenX, e.screenY]; });
addEventListener("pointerup", (e) => {
  if (e.button !== 0 || !down) return;
  const moved = Math.abs(e.screenX - down[0]) + Math.abs(e.screenY - down[1]);
  down = null;
  if (moved > 5 || $("menu").contains(e.target)) return;
  hideMenu();
  if (state && state.pending > 0 && api() && $("bubble").contains(e.target)) {
    api().open_message();                                  // read it in full first; dismiss from there
  } else if (state && state.pending > 0 && api()) {
    api().click().then((s) => { if (s) { window.mascot.ack(); window.mascot.update(s); } });
  } else if ($("stage").contains(e.target)) {
    setReact("poke", 2400, { hop: true, talk: true });   // she is happy to be noticed
  } else if (api()) {
    api().details();
  }
});

// --- right-click menu
const MENU = [
  ["Sessions…", "details"], ["Acknowledge all", "ack_all"], ["Refresh now", "refresh"], null,
  ["Settings…", "settings"], ["About the art…", "about"], null, ["Quit", "quit"],
];
function hideMenu() { $("menu").style.display = "none"; }
function run(method) {
  if (!api()) return;
  if (method === "quit" && set.pools.bye) {            // wave goodbye first
    setReact("bye", 1500, { talk: true });
    setTimeout(() => api().quit(), 1100);
    return;
  }
  api()[method]().then((r) => { if (method === "ack_all" && r) { window.mascot.ack(); window.mascot.update(r); } });
}
addEventListener("contextmenu", (e) => {
  e.preventDefault();
  const m = $("menu"); m.innerHTML = "";
  for (const item of MENU) {
    if (!item) { m.appendChild(document.createElement("hr")); continue; }
    const d = document.createElement("div"); d.textContent = item[0];
    d.onclick = () => { hideMenu(); run(item[1]); };
    m.appendChild(d);
  }
  m.style.display = "block";
  m.style.left = Math.max(2, Math.min(e.clientX, innerWidth - m.offsetWidth - 2)) + "px";
  m.style.top = Math.max(2, Math.min(e.clientY, innerHeight - m.offsetHeight - 2)) + "px";
});
addEventListener("keydown", (e) => { if (e.key === "Escape") hideMenu(); });

// fallback lean when Python cannot read the global cursor: follow it inside the window
addEventListener("pointermove", (e) => {
  if (performance.now() - lastLook < 2000) return;
  setLook(e.clientX - innerWidth / 2, e.clientY - innerHeight * 0.55);
});

// --- per frame
const t0 = performance.now();
function frame(now) {
  const key = pickSticker(now);
  let moves = null, kind = motionKind(key), age = (now - alertSince) / 1000;
  if (kind === "alert" && !opt.hops) kind = "calm";      // hops switched off
  if (react && react.hopFrom !== null && now - react.hopFrom < 800) { kind = "alert"; age = (now - react.hopFrom) / 1000; }
  if (rig) {                                             // hops wait until she has arrived in the pose
    const was = transit.clip;
    const dt = (now - lastFrame) / 1000, there = transit.clip && transit.p >= transit.end && LOOPS[transit.clip];
    play.step(dt, there ? transit.clip : null, transit.clip === target && !opt.calm);
    if (!play.busy || transit.clip === target) transit.step(dt, target);      // first back to the pose as it is, then away
    if (kind === "working" && (!target || LOOPS[target])) moves = "calm";     // no bobbing where she does something herself
    if (was && !transit.clip && sticker) showSticker();
    if (transit.moving(target)) arrived = now;
    if (kind === "alert") {
      const since = (now - arrived) / 1000;
      if (since < 0.05) kind = "calm"; else age = Math.min(age, since);
    }
  }
  lean += (leanTarget - lean) * 0.06;
  let m = motion(moves || kind, (now - t0) / 1000, age, kind === "sleepy" ? lean * 0.3 : lean, opt.calm);
  if (rig) m = carry.step((now - lastFrame) / 1000, moves || kind, m);
  const f = (now - changedAt) / 300, pop = !opt.calm && f < 1 && (!rig || sticker) ? 1 + 0.06 * Math.sin(Math.PI * f) : 1;
  $("body").style.transform =
    `translateY(${m.y.toFixed(2)}px) rotate(${m.rot.toFixed(2)}deg) scale(${(m.sx * pop).toFixed(4)}, ${(m.sy * pop).toFixed(4)})`;
  if (rig && (!sticker || transit.clip || now - changedAt < 400)) {     // also while she fades out
    rig.resize(innerWidth, innerHeight, density());
    const pose = rigMotion.step((now - lastFrame) / 1000, {
      look: now - lookMoved < 6000 ? look : null,                  // a resting mouse: she looks around
      mode: kind, lean: m.rot, hop: m.y * rig.man.size[1] / size * 0.6, still: opt.calm, rest: transit.rest });
    rig.setView(view(m));
    if (!transit.clip || transit.p < 1) {
      if (neutral && !neutral.lost) rig.drawModel(neutral.draw((now - lastFrame) / 1000, pose, rig.k), neutral.box); else rig.draw(pose);
    }
    if (target && target !== transit.clip && !transit.clip) rig.prepare(target, 2);     // while she settles
    if (transit.clip && play.busy) rig.drawPuppet(transit.clip, play.state());
    else if (transit.clip) rig.drawClip(transit.clip, transit.blend);
  }
  lastFrame = now;
  const lift = Math.min(1, -m.y / 30);
  $("shadow").style.transform = `scale(${(1 - 0.35 * lift).toFixed(3)})`;
  $("shadow").style.opacity = (1 - 0.5 * lift).toFixed(3);
  requestAnimationFrame(frame);
}
setReact(set.greet(new Date().getHours()), 5000, { talk: true });
requestAnimationFrame(frame);

const announce = () => api() && api().ready(`screen density ${window.devicePixelRatio}, size ${size}` + (set.live ? `, live canvas ${innerWidth * density()}x${innerHeight * density()}` : "")).then((o) => {
  window.mascot.settings(o.settings || {});
  if (o.state) window.mascot.update(o.state);
});
if (api()) announce(); else window.addEventListener("pywebviewready", announce);
