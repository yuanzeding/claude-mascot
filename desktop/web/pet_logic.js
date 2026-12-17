// Pure state -> animation decisions for the Live2D mascot (no DOM, testable in node).
//
// The Python side sends a state object about once a second:
//   {mood: "idle"|"working"|"alert"|"offline", alert: {id, kind, title, text} | null,
//    lines: [line1, line2], ctx: 0..1, pending: n, night: bool, ctxHigh: bool}
// plan(prev, state) says what the character should do on that update.

// Expressions of the model: smile, sad, angry, surprised, shy, sleepy, gloom.
// ("angry" is avoided: the model's author notes it breaks easily.)
export const EXPRESSION = {
  idle: null,
  working: null,
  finished: "smile",
  needs_input: "surprised",
  job_done: "smile",
  job_failed: "sad",
  offline: "sleepy",
  ctx_high: "gloom",
  night: "sleepy",
  ack: "smile",
  handoff: "shy",
};

// One-shot clips (Idle, Blink, Nod, Shake, Talk) played when an alert arrives.
export const CLIP = {
  finished: "nod",
  needs_input: null,
  job_done: "nod",
  job_failed: "shake",
  handoff: "nod",
};

export function stateKey(s) {
  if (s.alert) return s.alert.kind;
  if (s.mood === "offline") return "offline";
  if (s.ctxHigh) return "ctx_high";
  if (s.mood === "idle" && s.night) return "night";
  return s.mood;
}

// How long she "says" the bubble line (lip sync), in ms.
export function talkMs(text) {
  return Math.min(3500, 900 + 45 * [...(text || "")].length);
}

export function plan(prev, s) {
  const key = stateKey(s);
  const prevKey = prev ? stateKey(prev) : null;
  const newAlert = !!s.alert && (!prev || !prev.alert || prev.alert.id !== s.alert.id);
  return {
    key,
    changed: key !== prevKey,
    expression: Object.prototype.hasOwnProperty.call(EXPRESSION, key) ? EXPRESSION[key] : null,
    clip: newAlert ? (CLIP[key] ?? null) : null,
    talk: newAlert ? talkMs((s.lines || []).join(" ")) : 0,
    hop: newAlert,
    // while Claude works she looks down as if reading; otherwise her eyes follow the mouse
    gaze: key === "working" ? "down" : (key === "offline" || key === "night" ? "rest" : "mouse"),
  };
}

// Gaze from a cursor offset in px (screen, y down) to player.lookAt units,
// limited because the model is drawn from the front only.
export function gazeFromOffset(dx, dy) {
  const clamp = (v, m) => Math.max(-m, Math.min(m, v));
  return [clamp(dx / 700, 0.45), clamp(-dy / 500, 0.28)];
}
