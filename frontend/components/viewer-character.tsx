"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useId, useState } from "react";
import type { CharacterState } from "@/lib/types";

type MouthKind = "smallSmile" | "line" | "smile" | "grin" | "laugh" | "o" | "wavy" | "frown" | "meh";
type ThumbMode = "none" | "slow" | "medium" | "fast" | "hover" | "swipe";
type BounceMode = "none" | "soft" | "laugh" | "sway";

interface EyeCfg {
  open: number;
  opacity: number;
  arc: number;
  lookX: number;
  lookY: number;
}

interface BrowCfg {
  y: number;
  rot: number;
}

interface CharacterCfg {
  headRotate: number;
  headX: number;
  headY: number;
  bounce: BounceMode;
  browL: BrowCfg;
  browR: BrowCfg;
  eyeL: EyeCfg;
  eyeR: EyeCfg;
  mouth: MouthKind;
  mouthRotate: number;
  mouthScale: number;
  blush: number;
  blushColor: string;
  phoneX: number;
  phoneY: number;
  phoneRotate: number;
  thumb: ThumbMode;
  thumbX: number;
  thumbY: number;
  thumbRotate: number;
}

const openEye = (overrides: Partial<EyeCfg> = {}): EyeCfg => ({
  open: 1,
  opacity: 1,
  arc: 0,
  lookX: 0,
  lookY: 0,
  ...overrides,
});

const CONFIG: Record<CharacterState, CharacterCfg> = {
  waiting: {
    headRotate: -2,
    headX: 0,
    headY: 0,
    bounce: "none",
    browL: { y: 0, rot: -2 },
    browR: { y: 0, rot: 2 },
    eyeL: openEye({ open: 0.94, lookX: 5, lookY: 5 }),
    eyeR: openEye({ open: 0.94, lookX: 5, lookY: 5 }),
    mouth: "smallSmile",
    mouthRotate: 0,
    mouthScale: 1,
    blush: 0.22,
    blushColor: "#f18a70",
    phoneX: 0,
    phoneY: 0,
    phoneRotate: 6,
    thumb: "slow",
    thumbX: 0,
    thumbY: 0,
    thumbRotate: -14,
  },
  curious: {
    headRotate: 6,
    headX: 0,
    headY: -2,
    bounce: "soft",
    browL: { y: -8, rot: -7 },
    browR: { y: -5, rot: 5 },
    eyeL: openEye({ open: 1.1, lookX: 2, lookY: -2 }),
    eyeR: openEye({ open: 1.1, lookX: 2, lookY: -2 }),
    mouth: "o",
    mouthRotate: 0,
    mouthScale: 1,
    blush: 0.26,
    blushColor: "#f18a70",
    phoneX: 0,
    phoneY: 0,
    phoneRotate: 3,
    thumb: "hover",
    thumbX: 0,
    thumbY: 0,
    thumbRotate: -14,
  },
  enjoying: {
    headRotate: 4,
    headX: 0,
    headY: -1,
    bounce: "soft",
    browL: { y: -4, rot: -5 },
    browR: { y: -4, rot: 5 },
    eyeL: openEye({ open: 0.96, lookX: 0, lookY: 0 }),
    eyeR: openEye({ open: 0.96, lookX: 0, lookY: 0 }),
    mouth: "grin",
    mouthRotate: 0,
    mouthScale: 1,
    blush: 0.48,
    blushColor: "#f18a70",
    phoneX: 0,
    phoneY: 0,
    phoneRotate: 7,
    thumb: "medium",
    thumbX: 0,
    thumbY: 0,
    thumbRotate: -14,
  },
  laughing: {
    headRotate: -4,
    headX: 0,
    headY: -2,
    bounce: "laugh",
    browL: { y: -10, rot: -9 },
    browR: { y: -10, rot: 9 },
    eyeL: openEye({ open: 1, opacity: 0, arc: 1, lookX: 0, lookY: 0 }),
    eyeR: openEye({ open: 1, opacity: 0, arc: 1, lookX: 0, lookY: 0 }),
    mouth: "laugh",
    mouthRotate: 0,
    mouthScale: 1.04,
    blush: 0.68,
    blushColor: "#f47b62",
    phoneX: 0,
    phoneY: 0,
    phoneRotate: 10,
    thumb: "fast",
    thumbX: 0,
    thumbY: 0,
    thumbRotate: -14,
  },
  neutral: {
    headRotate: 0,
    headX: 0,
    headY: 0,
    bounce: "none",
    browL: { y: 0, rot: 0 },
    browR: { y: 0, rot: 0 },
    eyeL: openEye({ lookX: 1, lookY: 1 }),
    eyeR: openEye({ lookX: 1, lookY: 1 }),
    mouth: "line",
    mouthRotate: 0,
    mouthScale: 1,
    blush: 0.18,
    blushColor: "#f18a70",
    phoneX: 0,
    phoneY: 0,
    phoneRotate: 5,
    thumb: "none",
    thumbX: 0,
    thumbY: 0,
    thumbRotate: -14,
  },
  bored: {
    headRotate: -8,
    headX: -2,
    headY: 3,
    bounce: "none",
    browL: { y: 4, rot: 3 },
    browR: { y: 4, rot: -3 },
    eyeL: openEye({ open: 0.54, lookX: 4, lookY: 6 }),
    eyeR: openEye({ open: 0.54, lookX: 4, lookY: 6 }),
    mouth: "meh",
    mouthRotate: 5,
    mouthScale: 0.95,
    blush: 0.12,
    blushColor: "#e7a18e",
    phoneX: 2,
    phoneY: 3,
    phoneRotate: 11,
    thumb: "slow",
    thumbX: 0,
    thumbY: 0,
    thumbRotate: -20,
  },
  confused: {
    headRotate: 7,
    headX: 1,
    headY: 0,
    bounce: "none",
    browL: { y: -10, rot: -11 },
    browR: { y: 2, rot: 9 },
    eyeL: openEye({ open: 0.94, lookX: 5, lookY: -3 }),
    eyeR: openEye({ open: 0.55, lookX: -2, lookY: 1 }),
    mouth: "wavy",
    mouthRotate: -5,
    mouthScale: 0.95,
    blush: 0.2,
    blushColor: "#f18a70",
    phoneX: 1,
    phoneY: 0,
    phoneRotate: 2,
    thumb: "hover",
    thumbX: 0,
    thumbY: 0,
    thumbRotate: -14,
  },
  angry: {
    headRotate: -3,
    headX: 0,
    headY: 1,
    bounce: "sway",
    browL: { y: 6, rot: 17 },
    browR: { y: 6, rot: -17 },
    eyeL: openEye({ open: 0.56, lookX: 2, lookY: 1 }),
    eyeR: openEye({ open: 0.56, lookX: 2, lookY: 1 }),
    mouth: "frown",
    mouthRotate: 0,
    mouthScale: 1.14,
    blush: 0.58,
    blushColor: "#ff6a6a",
    phoneX: 0,
    phoneY: 1,
    phoneRotate: 9,
    thumb: "fast",
    thumbX: 0,
    thumbY: 0,
    thumbRotate: -14,
  },
  swiping: {
    headRotate: -9,
    headX: -3,
    headY: 0,
    bounce: "none",
    browL: { y: -5, rot: -8 },
    browR: { y: -5, rot: 8 },
    eyeL: openEye({ open: 1.06, lookX: -6, lookY: 3 }),
    eyeR: openEye({ open: 1.06, lookX: -6, lookY: 3 }),
    mouth: "meh",
    mouthRotate: -8,
    mouthScale: 0.96,
    blush: 0.16,
    blushColor: "#f18a70",
    phoneX: 3,
    phoneY: -1,
    phoneRotate: -2,
    thumb: "swipe",
    thumbX: 0,
    thumbY: 0,
    thumbRotate: -12,
  },
};

const MOUTHS: MouthKind[] = ["smallSmile", "line", "smile", "grin", "laugh", "o", "wavy", "frown", "meh"];

function MouthShape({ kind }: { kind: MouthKind }) {
  const stroke = "#3b2528";
  switch (kind) {
    case "line":
      return <path d="M -12 0 Q 0 2.5 12 0" fill="none" stroke={stroke} strokeWidth={5} strokeLinecap="round" />;
    case "smallSmile":
      return <path d="M -8 0 Q 0 7 8 0" fill="none" stroke={stroke} strokeWidth={4.6} strokeLinecap="round" />;
    case "smile":
      return <path d="M -18 0 Q 0 16 18 0" fill="none" stroke={stroke} strokeWidth={5} strokeLinecap="round" />;
    case "grin":
      return (
        <g>
          <path d="M -20 0 Q 0 -3 20 0 Q 18 19 0 20 Q -18 19 -20 0 Z" fill="#2a1b20" />
          <path d="M -16 2 Q 0 0 16 2 Q 14 13 0 14.5 Q -14 13 -16 2 Z" fill="#fff8ee" />
          <path d="M 0 1.5 V 9" stroke="#e6d6cc" strokeWidth={1.4} opacity={0.7} />
        </g>
      );
    case "laugh":
      return (
        <g>
          <path d="M -24 -2 Q 0 -8 24 -2 Q 22 26 0 31 Q -22 26 -24 -2 Z" fill="#2a1720" />
          <path d="M -19 1 Q 0 -4 19 1 L 17 9 Q 0 6 -17 9 Z" fill="#fff8ee" />
          <ellipse cx={0} cy={22.5} rx={11.5} ry={6.5} fill="#ff7e7e" />
        </g>
      );
    case "o":
      return (
        <g>
          <ellipse cx={0} cy={3} rx={6.5} ry={8.5} fill="#3a2026" />
          <ellipse cx={0} cy={7} rx={3.5} ry={3.5} fill="#ff8a82" opacity={0.75} />
        </g>
      );
    case "wavy":
      return (
        <path
          d="M -16 2 Q -9 -6 0 1 Q 8 8 16 0"
          fill="none"
          stroke={stroke}
          strokeWidth={4.8}
          strokeLinecap="round"
        />
      );
    case "frown":
      return (
        <path
          d="M -17 5 Q 0 -13 17 5"
          fill="none"
          stroke={stroke}
          strokeWidth={5.4}
          strokeLinecap="round"
        />
      );
    case "meh":
      return (
        <path
          d="M -14 1 Q 0 6 15 -2"
          fill="none"
          stroke={stroke}
          strokeWidth={4.8}
          strokeLinecap="round"
        />
      );
    default:
      return null;
  }
}

function Floating({ state, reduce }: { state: CharacterState; reduce: boolean }) {
  if (state === "waiting" || state === "neutral") return null;

  const bob = reduce
    ? {}
    : { y: [0, -4, 0] };
  const bobTransition = reduce
    ? { duration: 0.2 }
    : { duration: 2.6, repeat: Infinity, ease: "easeInOut" as const };

  let content: React.ReactNode = null;

  if (state === "curious" || state === "enjoying") {
    content = (
      <>
        <path
          d="M 274 70 L 278 82 L 290 86 L 278 90 L 274 102 L 270 90 L 258 86 L 270 82 Z"
          fill={state === "curious" ? "#63d8b6" : "#f5b942"}
          opacity={0.95}
        />
        <path d="M 84 96 L 87 104 L 95 107 L 87 110 L 84 118 L 81 110 L 73 107 L 81 104 Z" fill="#f5b942" opacity={0.85} />
        <circle cx={296} cy={118} r={3.5} fill="#ff9a5c" />
        {state === "enjoying" && (
          <path d="M 292 56 C 283 46 286 38 293 43 C 300 38 303 46 294 56 Z" fill="#ff7a70" transform="rotate(10 292 48)" />
        )}
      </>
    );
  } else if (state === "laughing") {
    content = (
      <>
        <path d="M 70 82 C 58 68 62 56 72 62 C 82 56 86 68 74 82 Z" fill="#ff7a70" transform="rotate(-14 72 70)" />
        <path d="M 262 62 C 250 48 254 36 264 42 C 274 36 278 48 266 62 Z" fill="#ff9a5c" transform="rotate(18 264 50)" />
        <path d="M 250 92 C 243 82 246 74 253 78 C 260 74 263 82 255 92 Z" fill="#f5b942" transform="rotate(-8 253 84)" />
        <path d="M 92 62 L 95 70 L 103 73 L 95 76 L 92 84 L 89 76 L 81 73 L 89 70 Z" fill="#fff3c4" />
        <circle cx={286} cy={108} r={4} fill="#63d8b6" />
      </>
    );
  } else if (state === "bored") {
    content = (
      <>
        <rect x={224} y={52} width={58} height={34} rx={17} fill="#1b1c22" stroke="rgba(255,255,255,0.16)" strokeWidth={1.5} />
        <path d="M 240 84 L 236 94 L 250 86 Z" fill="#1b1c22" />
        <circle cx={241} cy={69} r={3.2} fill="#9b9488" />
        <circle cx={253} cy={69} r={3.2} fill="#c9c2b4" />
        <circle cx={265} cy={69} r={3.2} fill="#9b9488" />
      </>
    );
  } else if (state === "confused") {
    content = (
      <>
        <circle cx={264} cy={72} r={25} fill="#1e1b2b" stroke="#b39bff" strokeWidth={2} />
        <path d="M 255 64 C 255 54 273 52 273 63 C 273 70 265 70 265 78" fill="none" stroke="#d9ccff" strokeWidth={6} strokeLinecap="round" />
        <circle cx={265} cy={86.5} r={3.8} fill="#d9ccff" />
        <path d="M 74 88 L 77 96 L 85 99 L 77 102 L 74 110 L 71 102 L 63 99 L 71 96 Z" fill="#b39bff" opacity={0.8} />
      </>
    );
  } else if (state === "angry") {
    content = (
      <>
        <path d="M 70 98 C 62 86 72 78 79 85 C 85 76 97 82 91 93 C 100 98 94 108 85 104 C 80 114 68 110 70 98 Z" fill="#2b2225" stroke="#ff7a6d" strokeWidth={2} />
        <path d="M 96 78 L 104 68 M 106 86 L 118 82" stroke="#ff7a6d" strokeWidth={3.5} strokeLinecap="round" opacity={0.85} />
        <path d="M 281 108 C 296 112 300 126 285 130" fill="none" stroke="#ff6d6d" strokeWidth={5} strokeLinecap="round" />
        <path d="M 284 140 C 296 144 296 154 284 158" fill="none" stroke="#ff6d6d" strokeWidth={4} strokeLinecap="round" opacity={0.65} />
      </>
    );
  } else if (state === "swiping") {
    content = (
      <>
        <path d="M 52 194 L 78 180 L 78 190 L 104 190 L 104 198 L 78 198 L 78 208 Z" fill="#ff7a6d" />
        <path d="M 34 222 L 60 208 L 60 218 L 80 218 L 80 226 L 60 226 L 60 236 Z" fill="#ff7a6d" opacity={0.7} />
        <path d="M 62 250 L 88 236 L 88 246 L 112 246 L 112 254 L 88 254 L 88 264 Z" fill="#ff9a5c" opacity={0.55} />
        <path d="M 294 150 C 310 168 310 190 296 214" fill="none" stroke="#ff9a5c" strokeWidth={4} strokeDasharray="3 9" strokeLinecap="round" opacity={0.8} />
      </>
    );
  }

  return (
    <motion.g
      key={state}
      initial={{ opacity: 0, scale: 0.7 }}
      animate={{ opacity: 1, scale: 1, ...bob }}
      exit={{ opacity: 0, scale: 0.7 }}
      transition={{
        opacity: { duration: 0.22 },
        scale: { type: "spring", stiffness: 240, damping: 18 },
        ...(reduce ? {} : { y: bobTransition }),
      }}
      style={{ transformBox: "fill-box", transformOrigin: "center" }}
    >
      {content}
    </motion.g>
  );
}

export function ViewerCharacter({
  state,
  className,
  ariaLabel,
}: {
  state: CharacterState;
  className?: string;
  ariaLabel?: string;
}) {
  const reduce = useReducedMotion() ?? false;
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const id = (name: string) => `${uid}-${name}`;
  const cfg = CONFIG[state];
  const [blink, setBlink] = useState(false);

  useEffect(() => {
    let scheduleId: ReturnType<typeof setTimeout>;
    let closeId: ReturnType<typeof setTimeout>;
    const schedule = () => {
      scheduleId = setTimeout(() => {
        setBlink(true);
        closeId = setTimeout(() => {
          setBlink(false);
          schedule();
        }, 130);
      }, 2300 + Math.random() * 2300);
    };
    schedule();
    return () => {
      clearTimeout(scheduleId);
      clearTimeout(closeId);
    };
  }, [state]);

  const bounce =
    reduce || cfg.bounce === "none"
      ? { y: 0, rotate: 0 }
      : cfg.bounce === "laugh"
        ? { y: [0, -8, 0], rotate: [0, -1.3, 1.3, 0] }
        : cfg.bounce === "soft"
          ? { y: [0, -2.4, 0], rotate: 0 }
          : { y: 0, rotate: [0, -1.4, 0] };
  const bounceTransition =
    reduce || cfg.bounce === "none"
      ? { duration: 0.2 }
      : cfg.bounce === "laugh"
        ? { duration: 0.58, repeat: Infinity, ease: "easeInOut" as const }
        : cfg.bounce === "soft"
          ? { duration: 1.8, repeat: Infinity, ease: "easeInOut" as const }
          : { duration: 2.4, repeat: Infinity, ease: "easeInOut" as const };

  const headAnimate =
    state === "laughing" && !reduce
      ? { rotate: [cfg.headRotate - 3, cfg.headRotate + 3, cfg.headRotate - 3], x: cfg.headX, y: [cfg.headY, cfg.headY - 3, cfg.headY] }
      : { rotate: cfg.headRotate, x: cfg.headX, y: cfg.headY };
  const headTransition =
    state === "laughing" && !reduce
      ? { duration: 0.58, repeat: Infinity, ease: "easeInOut" as const }
      : { type: "spring" as const, stiffness: 170, damping: 18 };

  const phoneAnimate =
    state === "swiping" && !reduce
      ? { x: [cfg.phoneX + 4, cfg.phoneX - 3, cfg.phoneX + 4], y: cfg.phoneY, rotate: [cfg.phoneRotate, cfg.phoneRotate - 5, cfg.phoneRotate] }
      : { x: cfg.phoneX, y: cfg.phoneY, rotate: cfg.phoneRotate };
  const phoneTransition =
    state === "swiping" && !reduce
      ? { duration: 0.72, repeat: Infinity, ease: "easeInOut" as const }
      : { type: "spring" as const, stiffness: 150, damping: 17 };

  let thumbAnimate: Record<string, number | number[]> = { x: cfg.thumbX, y: cfg.thumbY, rotate: cfg.thumbRotate };
  let thumbTransition: Record<string, unknown> = { type: "spring", stiffness: 240, damping: 22 };
  if (!reduce) {
    if (cfg.thumb === "slow") {
      thumbAnimate = { x: cfg.thumbX, y: [cfg.thumbY, cfg.thumbY - 3, cfg.thumbY], rotate: cfg.thumbRotate };
      thumbTransition = { duration: 2.2, repeat: Infinity, ease: "easeInOut" };
    } else if (cfg.thumb === "medium") {
      thumbAnimate = { x: cfg.thumbX, y: [cfg.thumbY, cfg.thumbY - 4, cfg.thumbY], rotate: cfg.thumbRotate };
      thumbTransition = { duration: 1.05, repeat: Infinity, ease: "easeInOut" };
    } else if (cfg.thumb === "fast") {
      thumbAnimate = { x: cfg.thumbX, y: [cfg.thumbY, cfg.thumbY - 4.5, cfg.thumbY], rotate: cfg.thumbRotate };
      thumbTransition = { duration: 0.34, repeat: Infinity, ease: "easeInOut" };
    } else if (cfg.thumb === "hover") {
      thumbAnimate = { x: [cfg.thumbX - 2, cfg.thumbX + 2, cfg.thumbX - 2], y: cfg.thumbY, rotate: cfg.thumbRotate };
      thumbTransition = { duration: 2.8, repeat: Infinity, ease: "easeInOut" };
    } else if (cfg.thumb === "swipe") {
      thumbAnimate = {
        x: [cfg.thumbX + 13, cfg.thumbX - 15, cfg.thumbX + 13],
        y: [cfg.thumbY - 2, cfg.thumbY - 7, cfg.thumbY - 2],
        rotate: [cfg.thumbRotate + 5, cfg.thumbRotate - 5, cfg.thumbRotate + 5],
      };
      thumbTransition = { duration: 0.62, repeat: Infinity, ease: "easeInOut" };
    }
  }

  const blinkScaleL = blink && cfg.eyeL.opacity > 0.5 ? 0.08 : cfg.eyeL.open;
  const blinkScaleR = blink && cfg.eyeR.opacity > 0.5 ? 0.08 : cfg.eyeR.open;

  const eyeTransition = { type: "spring" as const, stiffness: 250, damping: 22 };

  return (
    <svg
      viewBox="0 0 320 372"
      role="img"
      aria-label={ariaLabel ?? `İzleyici karakter: ${state}`}
      className={className}
      style={{ overflow: "visible" }}
    >
      <defs>
        <radialGradient id={id("halo")} cx="50%" cy="52%" r="50%">
          <stop offset="0%" stopColor="#ff8a5c" stopOpacity="0.3" />
          <stop offset="55%" stopColor="#f5b942" stopOpacity="0.12" />
          <stop offset="100%" stopColor="#f5b942" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={id("hoodie")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#f7bd62" />
          <stop offset="55%" stopColor="#eba044" />
          <stop offset="100%" stopColor="#cf7c34" />
        </linearGradient>
        <linearGradient id={id("sleeve")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#d98a3d" />
          <stop offset="100%" stopColor="#c47430" />
        </linearGradient>
        <linearGradient id={id("skin")} x1="0.2" y1="0" x2="0.8" y2="1">
          <stop offset="0%" stopColor="#fad6b4" />
          <stop offset="60%" stopColor="#f1bd92" />
          <stop offset="100%" stopColor="#e3a67c" />
        </linearGradient>
        <linearGradient id={id("neck")} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#dfa279" />
          <stop offset="100%" stopColor="#efb991" />
        </linearGradient>
        <linearGradient id={id("phoneBody")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#4a4856" />
          <stop offset="40%" stopColor="#23222b" />
          <stop offset="100%" stopColor="#121218" />
        </linearGradient>
        <linearGradient id={id("phoneScreen")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#0c3b3b" />
          <stop offset="45%" stopColor="#1b6b60" />
          <stop offset="100%" stopColor="#e89a50" />
        </linearGradient>
        <radialGradient id={id("screenGlow")} cx="30%" cy="22%" r="80%">
          <stop offset="0%" stopColor="#8ff5df" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#8ff5df" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={id("thumb")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#f8ceaa" />
          <stop offset="100%" stopColor="#e7ab81" />
        </linearGradient>
        <linearGradient id={id("hair")} x1="0.1" y1="0" x2="0.9" y2="1">
          <stop offset="0%" stopColor="#32303e" />
          <stop offset="100%" stopColor="#1a1922" />
        </linearGradient>
      </defs>

      {/* İzleyicinin arkasındaki sıcak ışık halkası */}
      <circle cx="160" cy="188" r="146" fill={`url(#${id("halo")})`} />
      <circle cx="160" cy="188" r="122" fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="1.2" strokeDasharray="2 9" />
      <motion.circle
        cx="160"
        cy="64"
        r="3.2"
        fill="#f5b942"
        animate={reduce ? {} : { rotate: 360 }}
        transition={reduce ? {} : { duration: 38, repeat: Infinity, ease: "linear" }}
        style={{ transformOrigin: "160px 188px" }}
      />

      <g transform="translate(160 372)">
        <motion.g animate={bounce} transition={bounceTransition}>
          <g transform="translate(-160 -372)">
            {/* Boyun */}
            <rect x="145" y="222" width="30" height="42" rx="12" fill={`url(#${id("neck")})`} />

            {/* Gövde: oversize kapüşonlu */}
            <path
              d="M 56 372 C 56 313 91 270 136 257 C 147 266 173 266 184 257 C 229 270 264 313 264 372 Z"
              fill={`url(#${id("hoodie")})`}
            />
            <path
              d="M 131 257 C 140 283 180 283 189 257 C 183 250 171 247 160 247 C 149 247 137 250 131 257 Z"
              fill="#c97834"
            />
            <path d="M 58 344 C 73 330 92 321 108 319" fill="none" stroke="rgba(255,255,255,0.13)" strokeWidth="4" strokeLinecap="round" />
            <path d="M 124 339 C 142 331 178 331 196 339" fill="none" stroke="#c97834" strokeWidth="4" strokeLinecap="round" opacity="0.85" />
            <path d="M 149 273 C 147 288 146 301 147 316" fill="none" stroke="#fde4ba" strokeWidth="4" strokeLinecap="round" />
            <path d="M 172 273 C 175 288 175 299 173 310" fill="none" stroke="#fde4ba" strokeWidth="4" strokeLinecap="round" />
            <circle cx="147" cy="320" r="3.4" fill="#fde4ba" />
            <circle cx="173" cy="314" r="3.4" fill="#fde4ba" />

            {/* Telefonu tutan kol */}
            <path
              d="M 220 306 C 252 308 284 286 286 251"
              fill="none"
              stroke={`url(#${id("sleeve")})`}
              strokeWidth="37"
              strokeLinecap="round"
            />
            <path
              d="M 226 302 C 252 303 275 287 279 261"
              fill="none"
              stroke="rgba(255,255,255,0.1)"
              strokeWidth="9"
              strokeLinecap="round"
            />
            <ellipse cx="284" cy="249" rx="18" ry="16" fill="#eda148" />
            <ellipse cx="284" cy="249" rx="13" ry="11" fill="#c97834" opacity="0.55" />

            {/* Kafa */}
            <g transform="translate(160 236)">
              <motion.g animate={headAnimate} transition={headTransition} style={{ transformBox: "fill-box", transformOrigin: "center bottom" }}>
                <g transform="translate(-160 -236)">
                  {/* Saç arkası / tepe */}
                  <path
                    d="M 92 140 C 84 99 111 65 160 62 C 200 60 229 83 232 124 C 218 111 206 99 191 92 C 177 113 146 119 121 108 C 108 114 99 125 92 140 Z"
                    fill={`url(#${id("hair")})`}
                  />
                  <path
                    d="M 150 66 C 158 44 179 40 194 51 C 180 55 170 63 166 76 Z"
                    fill={`url(#${id("hair")})`}
                  />
                  <path
                    d="M 122 86 C 140 72 172 68 198 80"
                    fill="none"
                    stroke="rgba(255,255,255,0.12)"
                    strokeWidth="5"
                    strokeLinecap="round"
                  />

                  {/* Kulak */}
                  <ellipse cx="93" cy="162" rx="11" ry="15" fill="#efb78e" />
                  <path d="M 90 157 C 96 160 96 166 91 169" fill="none" stroke="#cf8e68" strokeWidth="3" strokeLinecap="round" />

                  {/* Yüz */}
                  <path
                    d="M 160 76 C 204 76 228 104 228 150 C 228 196 203 228 160 228 C 117 228 92 196 92 150 C 92 104 116 76 160 76 Z"
                    fill={`url(#${id("skin")})`}
                  />
                  {/* Yüz gölgesi (hafif hacim) */}
                  <path
                    d="M 214 184 C 222 164 222 128 210 104 C 224 118 228 136 228 150 C 228 188 212 214 186 225 C 201 216 210 202 214 184 Z"
                    fill="rgba(170, 94, 60, 0.14)"
                  />

                  {/* Saç perçemi (yüzün üstünde) */}
                  <path
                    d="M 100 132 C 103 112 120 98 145 94 C 136 102 130 111 127 122 C 117 125 107 129 100 132 Z"
                    fill="#22212b"
                  />
                  <path
                    d="M 174 91 C 190 92 206 104 218 122 C 202 115 188 114 174 111 C 176 104 176 97 174 91 Z"
                    fill="#22212b"
                  />
                  <path
                    d="M 77 132 C 80 104 98 86 122 79 C 107 91 99 109 98 137 C 93 141 86 141 80 139 Z"
                    fill="#22212b"
                  />

                  {/* Allık */}
                  <motion.ellipse
                    cx="111"
                    cy="191"
                    rx="16"
                    ry="9"
                    animate={{ opacity: cfg.blush, fill: cfg.blushColor }}
                    transition={{ duration: 0.3 }}
                  />
                  <motion.ellipse
                    cx="209"
                    cy="191"
                    rx="16"
                    ry="9"
                    animate={{ opacity: cfg.blush * 0.9, fill: cfg.blushColor }}
                    transition={{ duration: 0.3 }}
                  />

                  {/* Kaşlar (ayrı ayrı) */}
                  {(["L", "R"] as const).map((side) => {
                    const brow = side === "L" ? cfg.browL : cfg.browR;
                    const cx = side === "L" ? 131 : 189;
                    return (
                      <g key={side} transform={`translate(${cx} 137)`}>
                        <motion.rect
                          x={-15}
                          y={-2.5}
                          width={30}
                          height={5.4}
                          rx={2.7}
                          fill="#27232e"
                          animate={{ y: brow.y, rotate: brow.rot }}
                          transition={{ type: "spring", stiffness: 280, damping: 20 }}
                          style={{ transformBox: "fill-box", transformOrigin: "center" }}
                        />
                      </g>
                    );
                  })}

                  {/* Gözler (her biri ayrı) */}
                  {(["L", "R"] as const).map((side) => {
                    const eye = side === "L" ? cfg.eyeL : cfg.eyeR;
                    const scaleY = side === "L" ? blinkScaleL : blinkScaleR;
                    const cx = side === "L" ? 131 : 189;
                    return (
                      <g key={side} transform={`translate(${cx} 163)`}>
                        {/* Açık göz */}
                        <motion.g
                          animate={{ opacity: eye.opacity, scaleY, scaleX: 1 }}
                          transition={eyeTransition}
                          style={{ transformBox: "fill-box", transformOrigin: "center" }}
                        >
                          <ellipse cx={0} cy={0} rx={15.5} ry={18.5} fill="#fffaf2" />
                          <motion.g
                            animate={{ x: eye.lookX, y: eye.lookY }}
                            transition={{ type: "spring", stiffness: 200, damping: 20 }}
                          >
                            <ellipse cx={0} cy={0} rx={8.4} ry={9.8} fill="#1d1b25" />
                            <circle cx={-3.2} cy={-4.2} r={3.3} fill="#fffaf2" />
                            <circle cx={3.4} cy={2.8} r={1.6} fill="#fffaf2" opacity={0.7} />
                          </motion.g>
                          <path
                            d="M -15 -11 Q 0 -21 15 -11"
                            fill="none"
                            stroke="#3a2a2e"
                            strokeWidth={2.6}
                            strokeLinecap="round"
                            opacity={0.55}
                          />
                        </motion.g>

                        {/* Gülümseme / kıkırdama gözü (kapalı yay) */}
                        <motion.path
                          d="M -15 4 Q 0 -15 15 4"
                          fill="none"
                          stroke="#27232e"
                          strokeWidth={5.6}
                          strokeLinecap="round"
                          animate={{ opacity: eye.arc, scaleX: eye.arc > 0.5 ? 1 : 0.85, scaleY: eye.arc > 0.5 ? 1 : 0.8 }}
                          transition={eyeTransition}
                          style={{ transformBox: "fill-box", transformOrigin: "center" }}
                        />
                      </g>
                    );
                  })}

                  {/* Burun */}
                  <path
                    d="M 156 177 Q 161 183 167 177"
                    fill="none"
                    stroke="#c98c68"
                    strokeWidth={3.8}
                    strokeLinecap="round"
                  />

                  {/* Ağız: tüm biçimler yumuşak geçişle çapraz sönümlenir */}
                  <g transform="translate(160 200)">
                    <motion.g
                      animate={{ rotate: cfg.mouthRotate, scale: cfg.mouthScale }}
                      transition={{ type: "spring", stiffness: 220, damping: 20 }}
                      style={{ transformBox: "fill-box", transformOrigin: "center" }}
                    >
                      {MOUTHS.map((kind) => (
                        <motion.g
                          key={kind}
                          animate={{
                            opacity: cfg.mouth === kind ? 1 : 0,
                            scale: cfg.mouth === kind ? 1 : 0.82,
                          }}
                          transition={{ duration: 0.22, ease: "easeOut" }}
                          style={{ transformBox: "fill-box", transformOrigin: "center" }}
                        >
                          <MouthShape kind={kind} />
                        </motion.g>
                      ))}
                    </motion.g>
                  </g>
                </g>
              </motion.g>
            </g>

            {/* Avuç içi (telefonun arkasında) */}
            <ellipse cx="272" cy="243" rx="20" ry="19" fill="#efb88f" />
            <path d="M 255 252 C 262 262 280 262 288 250" fill="none" stroke="#d79c74" strokeWidth="3.5" strokeLinecap="round" />

            {/* Telefon + başparmak + kavrayan parmaklar */}
            <g transform="translate(266 200)">
              <motion.g animate={phoneAnimate} transition={phoneTransition}>
                <g transform="translate(-266 -200)">
                  <rect x="236" y="148" width="60" height="104" rx="12" fill={`url(#${id("phoneBody")})`} />
                  <rect x="238.5" y="150.5" width="55" height="99" rx="10" fill="none" stroke="rgba(255,255,255,0.16)" strokeWidth="1.2" />
                  <rect x="241" y="154" width="50" height="86" rx="7" fill={`url(#${id("phoneScreen")})`} />
                  <rect x="241" y="154" width="50" height="86" rx="7" fill={`url(#${id("screenGlow")})`} />
                  <rect x="258" y="158" width="16" height="4" rx="2" fill="#0b0b0f" opacity="0.85" />
                  {/* Ekranda küçük oynatma çizgisi */}
                  <rect x="247" y="174" width="26" height="4" rx="2" fill="rgba(255,255,255,0.65)" />
                  <rect x="247" y="182" width="17" height="3" rx="1.5" fill="rgba(255,255,255,0.35)" />
                  <circle cx="270" cy="228" r="8" fill="rgba(8,8,12,0.35)" />
                  <path d="M 267 223 L 274 228 L 267 233 Z" fill="rgba(255,255,255,0.82)" />
                  {/* Sağ kenarı kavrayan parmak uçları */}
                  <g transform="rotate(6 294 210)">
                    <ellipse cx="294" cy="190" rx="6.5" ry="9.5" fill="#efb88f" />
                    <ellipse cx="295" cy="205" rx="6.5" ry="9.5" fill="#f2bf98" />
                    <ellipse cx="294" cy="220" rx="6.2" ry="9" fill="#efb88f" />
                  </g>
                </g>

                {/* Başparmak: ayrı hareket eder */}
                <g transform="translate(-9 22)">
                  <motion.g animate={thumbAnimate} transition={thumbTransition}>
                    <rect x="-15" y="-5.25" width="30" height="10.5" rx="5.25" fill={`url(#${id("thumb")})`} />
                    <ellipse cx="6.5" cy="-1.4" rx="4.2" ry="2.2" fill="#fff3e3" opacity={0.45} />
                  </motion.g>
                </g>
              </motion.g>
            </g>
          </g>
        </motion.g>
      </g>

      <AnimatePresence>
        {state !== "waiting" && state !== "neutral" ? <Floating key={state} state={state} reduce={reduce} /> : null}
      </AnimatePresence>
    </svg>
  );
}
