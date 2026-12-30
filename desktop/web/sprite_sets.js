// Sticker characters: which picture each state shows. Keys used by sprite_logic.js:
//   calm:      idle, night, offline, strained (context >= 80 % or a plan limit >= 90 %),
//              jobs (only watched background jobs run; without a pool of its own: running)
//   working:   working, thinking, reading, writing, running, web, delegating, compacting, error, asking
//   alerts:    finished, needs_input, job_done, job_failed, handoff
//   reactions: ack (alert dismissed), poke (clicked), greetings, bye
// A key a set lacks falls back (see spriteKey). "@live" is the live rig. Art licenses: see each folder's ATTRIBUTION.txt.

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
    src: (n) => `../chibi/chibi_${n}.webp`,
    widthRatio: 1.0,
    pools: {
      idle: ["tea", "reading_book", "diary", "happy", "head_tilt_cute", "music_headphones", "boba",
        "bubble_blow", "cat_ears", "float_dream", "kite", "pillow_hug", "popcorn", "whale_plush",
        "tea_party", "sing", "star_hold", "noodles", "balloon", "rainbow", "game_controller", "wink_tongue"],
      night: ["good_night", "sleepy", "blanket", "float_dream"],
      offline: ["desk_sleep", "sleepy", "blank_screen", "blanket"],
      strained: ["sweat", "melt", "tired_flop", "soul_leave", "hug_knees"],
      working: ["typing", "writing_quill_fast", "thinking_cloud", "magnifier", "bug_squash", "ganbare", "thumb_press"],
      thinking: ["thinking_cloud", "idea", "stare", "side_eye"],
      reading: ["magnifier", "reading_book", "phone_comments", "diary"],
      writing: ["typing", "writing_quill_fast", "paint"],
      running: ["bug_squash", "thumb_press", "ganbare", "typing"],
      web: ["binoculars", "magnifier", "phone_comments"],
      delegating: ["note_pass", "megaphone", "salute"],
      compacting: ["melt", "soul_leave"],
      error: ["facepalm", "sweat", "tremble", "shocked_drop"],
      asking: ["question", "waiting_clock", "peek", "pointing_viewer"],
      finished: ["cheer", "victory_flag", "peace_jump", "thumbsup", "proud_medal", "ojou_laugh", "sparkle_ojou",
        "dance", "thumbs_both", "crown", "starry_eyes", "clap"],
      needs_input: ["wave_hi", "pointing_viewer", "megaphone", "waiting_clock", "question", "peek"],
      job_done: ["sparkle_thanks", "clap", "gift", "ok_hand", "bow_thanks", "flower_offer", "heart_hands"],
      job_failed: ["panic", "shock_collapse", "cry", "facepalm", "umbrella_rain", "dogeza", "run_away"],
      handoff: ["letter", "diary", "wave_bye"],
      ack: ["nod", "ok_hand", "salute", "thumbsup"],
      poke: ["happy", "head_tilt_cute", "ojou_laugh", "sparkle_ojou", "blush", "shy_fidget", "headpat",
        "finger_heart", "wink_tongue", "pout_cheeks", "hmph"],
      greet_morning: ["good_morning"], greet_day: ["wave_hi"], greet_night: ["good_night"],
      bye: ["wave_bye"],
    },
    greet: (h) => (h >= 5 && h < 11 ? "greet_morning" : h >= 22 || h < 5 ? "greet_night" : "greet_day"),
    seasonal: (d) => {                 // joins the idle pool in its season
      const m = d.getMonth() + 1;
      if (m === 12 || m <= 2) return ["snowman", "scarf_winter"];
      if (m <= 4) return ["spring_petals"];
      if (m >= 6 && m <= 8) return ["fan_summer", "watermelon"];
      if (m >= 9 && m <= 11) return ["autumn_leaf"];
      return [];
    },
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
      working: ["busy_left", "busy_right", "writing", "reading-2"],
      thinking: ["thinking", "thinking-2", "listening"],
      reading: ["reading-2", "searching", "busy_left"],
      writing: ["writing", "busy_right", "busy_left"],
      running: ["running", "busy_left", "busy_right"],
      web: ["searching", "reading-2"],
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
    idle: ["emoji", "emoji", "corkhat", "mariachi", "sushi", "surf", "downunder"],
    night: ["moonlight"],
    offline: ["rain"],
    strained: ["fire", "melting"],
    working: ["emoji", "corkhat", "bugcatcher"],
    thinking: ["9000", "emoji"],
    reading: ["detective", "emoji"],
    writing: ["bugcatcher", "robinhood"],
    running: ["barbie", "bugcatcher"],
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

// The live chibi: one sticker cut into layers and moved like a puppet (rig.js). She is on screen
// whenever nothing special happens. live.clips: stickers with
// in-between frames (chibi_live/clips/, build_clip.py); she moves into those poses and back instead
// of crossfading, so the common states use them. The rest are plain stickers.
SETS.chibi_live = {
  ...SETS.chibi,
  label: "Q版 Claude大小姐, live",
  live: { base: "../chibi_live/", still: "stare", fit: [80, 5, 1235, 1193],
    clips: ["wave_hi", "typing", "magnifier", "bug_squash", "facepalm", "question", "cheer", "happy", "megaphone", "binoculars",
      "thinking_cloud", "side_eye", "idea", "ganbare", "thumb_press", "thumbsup", "clap", "pointing_viewer", "waiting_clock"] },
  pools: {
    ...SETS.chibi.pools,
    idle: ["@live"], night: ["@live"], offline: ["@live"], thinking: ["@live", "thinking_cloud", "side_eye", "idea"], working: ["@live", "thinking_cloud", "ganbare"],
    reading: ["magnifier"], writing: ["typing"], running: ["bug_squash", "ganbare", "thumb_press", "typing"], web: ["binoculars"],
    delegating: ["megaphone"], error: ["facepalm"], asking: ["question"],
    finished: ["cheer", "happy", "thumbsup", "clap"], needs_input: ["wave_hi", "megaphone", "question", "pointing_viewer", "waiting_clock"],
    job_done: ["happy", "thumbsup", "clap"], job_failed: ["facepalm"], ack: ["happy"], poke: ["happy", "wave_hi", "cheer"],
  },
  seasonal: undefined,
};
