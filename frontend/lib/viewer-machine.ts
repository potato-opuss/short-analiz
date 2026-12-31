export type ViewerPhase = "idle" | "playing" | "paused" | "skipped" | "ended";

export interface ViewerMachineState {
  phase: ViewerPhase;
  skippedOnce: boolean;
  rewatched: boolean;
  liked: boolean;
}

export const initialViewerState: ViewerMachineState = {
  phase: "idle",
  skippedOnce: false,
  rewatched: false,
  liked: false,
};

export type ViewerEvent =
  | { type: "PLAY" }
  | { type: "PAUSE" }
  | { type: "FOUND_SKIP" }
  | { type: "REWATCH" }
  | { type: "REACHED_END"; skipSecond: number | null }
  | { type: "SEEK"; target: number; skipSecond: number | null }
  | { type: "RESET" };

export function viewerReducer(
  state: ViewerMachineState,
  event: ViewerEvent,
): ViewerMachineState {
  switch (event.type) {
    case "RESET":
      return initialViewerState;

    case "PLAY": {
      if (state.phase === "skipped") {
        return { ...state, phase: "playing", rewatched: true };
      }
      if (state.phase === "ended") {
        return { phase: "playing", skippedOnce: false, rewatched: false, liked: false };
      }
      return { ...state, phase: "playing" };
    }

    case "PAUSE":
      return state.phase === "playing" ? { ...state, phase: "paused" } : state;

    case "FOUND_SKIP":
      if (state.phase !== "playing" || state.rewatched) return state;
      return { ...state, phase: "skipped", skippedOnce: true, liked: false };

    case "REWATCH":
      if (state.phase !== "skipped") return state;
      return { ...state, phase: "playing", rewatched: true };

    case "REACHED_END": {
      if (state.phase === "skipped") return state;
      return {
        ...state,
        phase: "ended",
        liked: event.skipSecond === null,
      };
    }

    case "SEEK": {
      const { target, skipSecond } = event;
      if (state.phase === "idle" && target <= 0.001) {
        return initialViewerState;
      }
      const bypassesSkip = skipSecond !== null && target >= skipSecond;
      let rewatched = state.rewatched;
      let skippedOnce = state.skippedOnce;

      // Kullanıcı kaydırma noktasının ötesine elle atladıysa otomatik kaydırma devre dışı kalır.
      if (bypassesSkip && !state.rewatched) {
        rewatched = true;
      }
      // Kaydırma noktasından önceye dönüldüyse otomatik kaydırma yeniden geçerli olur.
      if (!bypassesSkip && skipSecond !== null && !state.rewatched) {
        skippedOnce = false;
      }

      return {
        phase: state.phase === "playing" ? "playing" : "paused",
        skippedOnce,
        rewatched,
        liked: false,
      };
    }

    default:
      return state;
  }
}
