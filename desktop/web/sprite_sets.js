// Sticker characters: which picture each state shows. Keys used by sprite_logic.js:
//   calm:      idle, night, offline, strained (context >= 80 % or a plan limit >= 90 %)
//   working:   working, thinking, reading, writing, running, web, delegating, compacting, error, asking
//   alerts:    finished, needs_input, job_done, job_failed, handoff
//   reactions: ack (alert dismissed), poke (clicked), greetings, bye
// A key a set lacks falls back (see spriteKey). Art licenses: see each folder's ATTRIBUTION.txt.

function festival(d) {        // CrossPet's festival outfits, on fixed-date holidays only
  const m = d.getMonth() + 1, day = d.getDate();
  if (m === 12 && day >= 20 && day <= 26) return "fest_christmas";
  if ((m === 12 && day === 31) || (m === 1 && day <= 2)) return "fest_newyear";
  if (m === 10 && day >= 28) return "fest_halloween";
  if (m === 10 && day <= 7) return "fest_national";
  return null;
}

export const SETS = {
  chibi: {
    label: "Q版 Claude大小姐",
    src: (n) => `../chibi/chibi_${n}.png`,
    widthRatio: 1.0,
    pools: {
      idle: ["tea", "reading_book", "diary", "happy", "head_tilt_cute", "music_headphones"],
      night: ["good_night", "sleepy"],
      offline: ["desk_sleep", "sleepy", "blank_screen"],
      strained: ["sweat", "melt", "tired_flop"],
      working: ["typing", "writing_quill_fast", "thinking_cloud", "magnifier", "coffee_jitter"],
      thinking: ["thinking_cloud"],
      reading: ["magnifier", "reading_book"],
      writing: ["typing", "writing_quill_fast"],
      running: ["coffee_jitter", "typing"],
      web: ["binoculars", "magnifier"],
      delegating: ["note_pass", "megaphone"],
      compacting: ["melt"],
      error: ["facepalm", "sweat"],
      asking: ["question", "waiting_clock"],
      finished: ["cheer", "victory_flag", "peace_jump", "thumbsup", "proud_medal", "ojou_laugh", "sparkle_ojou"],
      needs_input: ["wave_hi", "pointing_viewer", "megaphone", "waiting_clock", "question", "peek"],
      job_done: ["sparkle_thanks", "clap", "gift", "ok_hand"],
      job_failed: ["panic", "shock_collapse", "cry", "facepalm"],
      handoff: ["letter", "diary"],
      ack: ["nod", "ok_hand"],
      poke: ["happy", "head_tilt_cute", "ojou_laugh", "sparkle_ojou"],
      greet_morning: ["good_morning"], greet_day: ["wave_hi"], greet_night: ["good_night"],
    },
    greet: (h) => (h >= 5 && h < 11 ? "greet_morning" : h >= 22 || h < 5 ? "greet_night" : "greet_day"),
    blink: {},
    linesUrl: null,
  },

  crosspet: {
    label: "CrossPet Claude",
    src: (n) => `../crosspet/${n}.webp`,
    widthRatio: 1.15,                  // some poses are wider than tall
    pools: {
      idle: ["idle", "idle", "idle-2", "idle-3", "hum", "stretch", "clawd"],
      night: ["yawn", "sleeping-2"],
      offline: ["sleeping-2"],
      strained: ["tired", "swamped_left", "swamped_right"],
      working: ["busy_left", "busy_right"],
      thinking: ["thinking", "thinking-2"],
      reading: ["reading-2"],
      writing: ["writing"],
      running: ["running"],
      web: ["searching"],
      delegating: ["delegating"],
      compacting: ["compact"],
      error: ["oops", "dizzy"],
      asking: ["asking", "listening"],
      finished: ["proud", "happy-2"],
      needs_input: ["asking", "listening"],
      job_done: ["proud", "happy-2"],
      job_failed: ["sorry", "oops"],
      handoff: ["update", "tired"],
      ack: ["forgiven", "happy-2"],
      poke: ["pat-2", "coaxed", "surprised", "puffed"],
      greet_dawn: ["greet_dawn"], greet_morning: ["greet_morning"], greet_noon: ["greet_noon"],
      greet_afternoon: ["greet_afternoon"], greet_evening: ["greet_evening"], greet_night: ["greet_night"],
      bye: ["bye"],
    },
    greet: (h) => (h >= 4 && h < 6 ? "greet_dawn" : h < 11 && h >= 6 ? "greet_morning" : h < 13 && h >= 11 ? "greet_noon"
      : h < 17 && h >= 13 ? "greet_afternoon" : h < 22 && h >= 17 ? "greet_evening" : "greet_night"),
    blink: { idle: "idle-blink" },     // her eyes close for a moment now and then
    festival,
    linesUrl: "../crosspet/character.json",
  },
};

// Clawd: ClawdMoji's animated pixel emoji (github.com/afspies/ClawdMoji). The Clawd character
// belongs to Anthropic, so the pictures are not in this repository: mascot_pet.py downloads
// them from ClawdMoji into desktop/clawd/ (git-ignored) on first use.
SETS.clawd = {
  label: "Clawd",
  src: (n) => `../clawd/${n === "emoji" ? "clawd_emoji.png" : "clawd_" + n + ".gif"}`,
  widthRatio: 1.0,
  pixelated: true,                     // crisp pixel art when scaled
  calmPicture: "emoji",                // calm motion: the still Clawd instead of the GIFs
  pools: {
    idle: ["emoji", "emoji", "corkhat", "mariachi", "sushi", "surf"],
    night: ["moonlight"],
    offline: ["rain"],
    strained: ["fire", "melting"],
    working: ["emoji"],
    thinking: ["9000"],
    reading: ["detective"],
    writing: ["bugcatcher"],
    running: ["barbie"],
    web: ["detective"],
    delegating: ["robinhood"],
    compacting: ["melting"],
    error: ["fire"],
    asking: ["unclesam"],
    finished: ["dealwithit", "mariachi", "cakeaboo"],
    needs_input: ["unclesam"],
    job_done: ["cakeaboo", "birthday"],
    job_failed: ["mad", "rain"],
    handoff: ["notclawd"],
    ack: ["love"],
    poke: ["love", "clown"],
    greet: ["love"],
  },
  greet: () => "greet",
  blink: {},
  festival: (d) => (d.getMonth() === 11 && d.getDate() >= 20 && d.getDate() <= 26 ? "santa" : null),
  linesUrl: null,
};

// The character.json line category for a pose ("reading-2" -> "reading", "busy_left" -> "busy").
export function lineKey(pose) {
  return pose.replace(/-\d+$/, "").replace(/_(left|right)$/, "");
}
