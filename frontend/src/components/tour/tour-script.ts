import type { Lang } from "@/lib/types";

/**
 * The product tour, as data. One shared list of steps; per language only the video, the subtitle lines and
 * (once the video exists) when each line is spoken. The engine in product-tour.tsx never changes per language.
 *
 * Subtitle lines are display text: no nikud, numbers as digits, brand names in English letters. They follow what
 * was actually recorded, which differs slightly from the HeyGen scripts in docs/product-tour.md.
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

/** A subtitle line: [start, end, text], in seconds of that language's video. */
type Line = [number, number, string];

interface Track {
  video: string;
  /** Step i plays from cut[i] to cut[i + 1]. Every cut sits inside a silence, so the avatar stops between sentences. */
  cut: number[];
  lines: Record<StepId, Line[]>;
}

/*
 * Timings measured from the delivered recordings (HeyGen, 720p): speech stretches from silence detection
 * (ffmpeg silencedetect at -35 dB, cuts checked at -50 dB) and the words from a transcript of each stretch.
 */
export const TRACKS: Record<Lang, Track> = {
  en: {
    video: "/tour/tour-en.mp4",
    cut: [0, 8.06, 15.3, 22.84, 28.86, 33.85, 43.01],
    lines: {
      intro: [
        [0.38, 1.87, "Hey Moveo and Wonderful teams!"],
        [2.29, 6.66, "I'm Yuval Boker, and I'd love to give you a quick tour of StormIQ, the platform I've built."],
        [7.14, 7.83, "Let's get started!"],
      ],
      map: [
        [8.27, 10.49, "This map tracks 40 US distribution hubs."],
        [11.12, 15.14, "Switch between Long-term exposure and the Next 72 hours, or click any hub."],
      ],
      ask: [
        [15.68, 17.49, "Ask anything here, typed or spoken."],
        [18.04, 20.12, "Every figure is checked against the source data."],
        [20.7, 22.45, "We leave the guessing to weather forecasters."],
      ],
      weights: [
        [23.5, 25.25, "Care more about hurricanes than heat waves?"],
        [25.82, 28.7, "Open Weights, and all 40 hubs re-rank instantly."],
      ],
      alerts: [
        [29.23, 31.72, "And when a hub's risk changes, Alerts lets you know."],
        [32.29, 33.54, "Ideally before your trucks do."],
      ],
      outro: [
        [34.5, 35.38, "That's StormIQ!"],
        [36.25, 38.17, "Thank you for your time and for the opportunity."],
        [38.75, 42.04, "I hope you enjoy exploring the platform as much as I enjoyed building it."],
      ],
    },
  },
  he: {
    video: "/tour/tour-he.mp4",
    cut: [0, 12.31, 21.61, 29.72, 36.33, 42.0, 49.8],
    lines: {
      intro: [
        [0.36, 2.75, "היי לצוות של Moveo ולצוות של Wonderful!"],
        [3.35, 6.61, "אני יובל בוקר, ותסלחו לי מראש, העברית שלי קצת חלשה."],
        [7.03, 10.6, "היום אני אציג לכם את StormIQ, המערכת שבניתי."],
        [10.99, 12.01, "יאללה, בואו נתחיל!"],
      ],
      map: [
        [12.59, 15.31, "המפה מציגה 40 מרכזי הפצה בארצות הברית."],
        [15.61, 18.9, "אפשר לראות את הסיכונים לטווח ארוך, את ההתרעות העדכניות,"],
        [18.9, 21.26, "או ללחוץ על כל מרכז לקבלת מידע נוסף."],
      ],
      ask: [
        [22.22, 24.66, "בצ'אט תוכלו לשאול שאלות בכתב או בקול."],
        [25.27, 27.0, "הנתונים נבדקים מול מקורות המידע."],
        [27.62, 29.37, "את הניחושים נשאיר לחזאים."],
      ],
      weights: [
        [30.31, 32.34, "הוריקנים מדאיגים אתכם יותר מגלי חום?"],
        [32.93, 35.92, "תוכלו לשנות את משקלי הסיכון ולראות איך הדירוג משתנה."],
      ],
      alerts: [
        [36.9, 39.23, "כשרמת הסיכון משתנה, תקבלו התרעה."],
        [39.71, 41.72, "רצוי לפני שהמשאיות שלכם ישימו לב."],
      ],
      outro: [
        [42.36, 44.23, "וזהו, זה StormIQ!"],
        [44.65, 46.17, "תודה רבה על הזמן ועל ההזדמנות."],
        [46.5, 49.53, "מקווה שתיהנו לחקור את המערכת כמו שאני נהניתי לבנות אותה."],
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
    skip: "דילוג",
    close: "סגירת הסיור",
    play: "הפעלה",
    pause: "השהיה",
    noVideo: "הסרטון יתווסף בקרוב",
  },
};

export interface Cue {
  step: number;
  start: number;
  end: number;
  text: string;
}

/** Every subtitle line of a language, in order, tagged with its step. */
export function cuesFor(lang: Lang): Cue[] {
  return STEPS.flatMap((s, step) => TRACKS[lang].lines[s.id].map(([start, end, text]) => ({ step, start, end, text })));
}

/** Where each step plays, [start, end] in seconds. */
export function segmentsFor(lang: Lang): [number, number][] {
  const { cut } = TRACKS[lang];
  return STEPS.map((_, i) => [cut[i], cut[i + 1]]);
}
