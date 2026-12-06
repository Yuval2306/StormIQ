import type { Lang } from "@/lib/types";

/**
 * The product tour, as data. One shared list of steps; per language only the video, the subtitle lines and
 * (once the video exists) when each line is spoken. The engine in product-tour.tsx never changes per language.
 *
 * Subtitle lines are display text: no nikud, numbers as digits. The HeyGen scripts (with nikud, numbers as words
 * and phonetic brand names) live in docs/product-tour.md.
 */

export type StepId = "intro" | "map" | "ask" | "weights" | "alerts" | "outro";

export interface Step {
  id: StepId;
  /** `data-tour` value of the element to highlight; null = no highlight (the avatar takes centre stage). */
  target: string | null;
  /** Spotlight padding and corner radius around the target, in px. */
  pad: number;
  radius: number;
}

export const STEPS: Step[] = [
  { id: "intro", target: null, pad: 0, radius: 0 },
  { id: "map", target: "map", pad: 0, radius: 28 },
  { id: "ask", target: "composer", pad: 6, radius: 32 },
  { id: "weights", target: "weights", pad: 6, radius: 999 },
  { id: "alerts", target: "alerts", pad: 6, radius: 999 },
  { id: "outro", target: null, pad: 0, radius: 0 },
];

/** [start, end] in seconds for every subtitle line, in order. null until measured from the delivered video. */
type Timing = [number, number][] | null;

interface Track {
  video: string;
  lines: Record<StepId, string[]>;
  timing: Timing;
}

export const TRACKS: Record<Lang, Track> = {
  en: {
    video: "/tour/tour-en.mp4",
    timing: null,
    lines: {
      intro: [
        "Hey Moveo and Wonderful teams!",
        "I'm Yuval Boker, and I'd love to give you a quick tour of StormIQ, the platform I've built.",
        "Let's get started!",
      ],
      map: [
        "This map tracks 40 US distribution hubs.",
        "Switch between Long-term exposure and the Next 72 hours, or click any hub.",
      ],
      ask: [
        "Ask anything here, typed or spoken.",
        "Every figure is checked against the source data. We leave the guessing to weather forecasters.",
      ],
      weights: ["Care more about hurricanes than heat waves?", "Open Weights, and all 40 hubs re-rank instantly."],
      alerts: ["And when a hub's risk changes, Alerts lets you know.", "Ideally before your trucks do."],
      outro: [
        "That's StormIQ! Thank you for your time and for the opportunity.",
        "I hope you enjoy exploring the platform as much as I enjoyed building it.",
      ],
    },
  },
  he: {
    video: "/tour/tour-he.mp4",
    timing: null,
    lines: {
      intro: [
        "היי, צוותי Moveo ו-Wonderful!",
        "אני יובל בוקר, ואשמח לעשות לכם סיור קצר ב-StormIQ, הפלטפורמה שבניתי.",
        "בואו נתחיל!",
      ],
      map: [
        "המפה מציגה 40 מרכזי הפצה בארצות הברית.",
        "עברו בין חשיפה לטווח ארוך ל-72 השעות הקרובות, או לחצו על כל מרכז.",
      ],
      ask: [
        "שאלו כאן כל שאלה, בכתב או בקול.",
        "כל נתון נבדק מול מקור המידע. את הניחושים נשאיר לחזאים.",
      ],
      weights: ["הוריקנים מדאיגים אתכם יותר מגלי חום?", "פתחו את המשקלים, והדירוג של כל 40 המרכזים יתעדכן מיד."],
      alerts: ["וכשהסיכון במרכז משתנה, ההתרעות יעדכנו אתכם.", "רצוי לפני שהמשאיות ישימו לב."],
      outro: [
        "זה StormIQ! תודה רבה על הזמן ועל ההזדמנות.",
        "אשמח אם תיהנו לחקור את הפלטפורמה כמו שנהניתי לבנות אותה.",
      ],
    },
  },
};

export const TOUR_UI: Record<Lang, Record<StepId | "back" | "next" | "finish" | "skip" | "close" | "play" | "pause" | "label" | "noVideo", string>> = {
  en: {
    label: "Product tour",
    intro: "Welcome",
    map: "The map",
    ask: "Ask StormIQ",
    weights: "Weights",
    alerts: "Alerts",
    outro: "Thank you",
    back: "Back",
    next: "Next",
    finish: "Finish",
    skip: "Skip tour",
    close: "Close tour",
    play: "Play",
    pause: "Pause",
    noVideo: "Video coming soon",
  },
  he: {
    label: "סיור במוצר",
    intro: "ברוכים הבאים",
    map: "המפה",
    ask: "שאלו את StormIQ",
    weights: "משקלים",
    alerts: "התרעות",
    outro: "תודה",
    back: "הקודם",
    next: "הבא",
    finish: "סיום",
    skip: "דילוג על הסיור",
    close: "סגירת הסיור",
    play: "הפעלה",
    pause: "השהיה",
    noVideo: "הסרטון יתווסף בקרוב",
  },
};

/** Silence inserted between steps in the videos (HeyGen pause), and the speaking rate used until real timings exist. */
const PAUSE = 0.7;
const WORDS_PER_SECOND = 2.5;

export interface Cue {
  step: number;
  start: number;
  end: number;
  text: string;
}

/** Every subtitle line with its time, using the measured timing when present and an estimate otherwise. */
export function cuesFor(lang: Lang): Cue[] {
  const track = TRACKS[lang];
  const cues: Cue[] = [];
  let t = 0;
  STEPS.forEach((s, step) => {
    track.lines[s.id].forEach((text) => {
      const measured = track.timing?.[cues.length];
      const words = text.split(/\s+/).length;
      const [start, end] = measured ?? [t, t + Math.max(1.4, words / WORDS_PER_SECOND)];
      cues.push({ step, start, end, text });
      t = end + 0.15;
    });
    t += PAUSE;
  });
  return cues;
}

/**
 * Where each step plays: from its first line to the middle of the silence after its last line, so a coarse
 * `timeupdate` never clips a word and the avatar stops with its mouth closed.
 */
export function segmentsFor(cues: Cue[]): [number, number][] {
  return STEPS.map((_, i) => {
    const own = cues.filter((c) => c.step === i);
    const next = cues.find((c) => c.step === i + 1);
    const lastEnd = own[own.length - 1].end;
    const start = i === 0 ? 0 : own[0].start - 0.05;
    return [Math.max(0, start), next ? (lastEnd + next.start) / 2 : lastEnd + 0.4];
  });
}
