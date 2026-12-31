"use client";

import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import {
  initialViewerState,
  viewerReducer,
  type ViewerEvent,
  type ViewerMachineState,
} from "./viewer-machine";

interface PlaybackOptions {
  videoRef: RefObject<HTMLVideoElement | null>;
  /** Video veya analiz oturumu değiştiğinde izleyiciyi sıfırlar. */
  sessionKey: string | null;
  duration: number;
  skipSecond: number | null;
}

interface PlaybackApi {
  machine: ViewerMachineState;
  currentTime: number;
  play: () => void;
  pause: () => void;
  toggle: () => void;
  seek: (time: number) => void;
  rewatch: () => void;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

/**
 * Videoyu "izleyici" kurallarıyla oynatır:
 * - eşik altı iki saniye üst üste gelince `skipSecond` anında duraklar,
 * - "yine de izle" video kaldığı yerden devam eder,
 * - kaydırma olmadan sona ulaşırsa beğenir.
 */
export function useViewerPlayback({
  videoRef,
  sessionKey,
  duration,
  skipSecond,
}: PlaybackOptions): PlaybackApi {
  const [machine, setMachine] = useState<ViewerMachineState>(initialViewerState);
  const [currentTime, setCurrentTime] = useState(0);

  const machineRef = useRef<ViewerMachineState>(initialViewerState);
  const skipRef = useRef<number | null>(skipSecond);
  const durationRef = useRef(duration);
  const skippedAtRef = useRef<number | null>(null);
  const lastPaintRef = useRef(0);

  const send = useCallback((event: ViewerEvent): ViewerMachineState => {
    const next = viewerReducer(machineRef.current, event);
    machineRef.current = next;
    setMachine(next);
    return next;
  }, []);

  useEffect(() => {
    skipRef.current = skipSecond;
  }, [skipSecond]);

  useEffect(() => {
    durationRef.current = duration;
  }, [duration]);

  // Yeni video / yeni analiz oturumu: her şeyi sıfırla.
  useEffect(() => {
    machineRef.current = initialViewerState;
    setMachine(initialViewerState);
    setCurrentTime(0);
    skippedAtRef.current = null;
    const video = videoRef.current;
    if (video) {
      video.pause();
      try {
        video.currentTime = 0;
      } catch {
        // Meta veri henüz yüklenmediyse currentTime ataması hata verebilir.
      }
    }
  }, [sessionKey, videoRef]);

  // Eşik değişince kaydırma noktası değişir: gösterimdeki kaydırma geçersizse devam et.
  useEffect(() => {
    if (machineRef.current.phase !== "skipped") return;
    if (skipSecond === skippedAtRef.current) return;
    skippedAtRef.current = null;
    send({ type: "REWATCH" });
    const video = videoRef.current;
    if (video) {
      void video.play().catch(() => {
        if (machineRef.current.phase === "playing") send({ type: "PAUSE" });
      });
    }
  }, [skipSecond, send, videoRef]);

  // Oynatma döngüsü: kaydırma sınırını ve videonun sonunu rAF ile izler.
  useEffect(() => {
    if (machine.phase !== "playing") return;
    let raf = 0;

    const tick = () => {
      const video = videoRef.current;
      if (!video) return;
      const t = video.currentTime;
      // Ekranı saniyede ~20 kez güncellemek yeterli; ağır rapor panelini her karede yeniden çizmeyelim.
      const now = performance.now();
      if (now - lastPaintRef.current >= 50) {
        lastPaintRef.current = now;
        setCurrentTime(t);
      }

      const skip = skipRef.current;
      if (
        machineRef.current.phase === "playing" &&
        skip !== null &&
        !machineRef.current.rewatched &&
        t >= skip - 0.002
      ) {
        skippedAtRef.current = skip;
        video.pause();
        try {
          video.currentTime = skip;
        } catch {
          // yoksay
        }
        setCurrentTime(skip);
        send({ type: "FOUND_SKIP" });
        return;
      }

      const total =
        Number.isFinite(video.duration) && video.duration > 0
          ? video.duration
          : durationRef.current;

      if (video.ended || (total > 0 && t >= total - 0.04)) {
        setCurrentTime(total > 0 ? total : t);
        send({ type: "REACHED_END", skipSecond: skipRef.current });
        return;
      }

      raf = requestAnimationFrame(tick);
    };

    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [machine.phase, send, videoRef]);

  const pause = useCallback(() => {
    const video = videoRef.current;
    video?.pause();
    send({ type: "PAUSE" });
  }, [send, videoRef]);

  const play = useCallback(() => {
    const video = videoRef.current;
    if (!video) return;
    const phase = machineRef.current.phase;

    if (phase === "skipped") {
      send({ type: "REWATCH" });
      void video.play().catch(() => {
        if (machineRef.current.phase === "playing") send({ type: "PAUSE" });
      });
      return;
    }

    if (phase === "ended") {
      try {
        video.currentTime = 0;
      } catch {
        // yoksay
      }
      setCurrentTime(0);
    }

    send({ type: "PLAY" });
    void video.play().catch(() => {
      if (machineRef.current.phase === "playing") send({ type: "PAUSE" });
    });
  }, [send, videoRef]);

  const toggle = useCallback(() => {
    if (machineRef.current.phase === "playing") pause();
    else play();
  }, [pause, play]);

  const rewatch = useCallback(() => {
    if (machineRef.current.phase !== "skipped") return;
    const video = videoRef.current;
    skippedAtRef.current = null;
    send({ type: "REWATCH" });
    if (video) {
      void video.play().catch(() => {
        if (machineRef.current.phase === "playing") send({ type: "PAUSE" });
      });
    }
  }, [send, videoRef]);

  const seek = useCallback(
    (time: number) => {
      const video = videoRef.current;
      if (!video) return;
      const total = durationRef.current > 0 ? durationRef.current : time;
      const target = clamp(time, 0, Math.max(0, total - 0.06));
      const wasSkipped = machineRef.current.phase === "skipped";
      try {
        video.currentTime = target;
      } catch {
        // yoksay
      }
      setCurrentTime(target);
      skippedAtRef.current = null;
      const next = send({ type: "SEEK", target, skipSecond: skipRef.current });
      if (wasSkipped) {
        video.pause();
      } else if (next.phase === "playing") {
        void video.play().catch(() => {
          if (machineRef.current.phase === "playing") send({ type: "PAUSE" });
        });
      }
    },
    [send, videoRef],
  );

  return { machine, currentTime, play, pause, toggle, seek, rewatch };
}
