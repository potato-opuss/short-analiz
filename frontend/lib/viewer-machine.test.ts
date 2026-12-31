import { describe, expect, it } from "vitest";
import {
  initialViewerState,
  viewerReducer,
  type ViewerEvent,
  type ViewerMachineState,
} from "./viewer-machine";

function run(events: ViewerEvent[], start: ViewerMachineState = initialViewerState): ViewerMachineState {
  return events.reduce(viewerReducer, start);
}

describe("viewerReducer", () => {
  it("başlangıçta bekler", () => {
    expect(initialViewerState).toEqual({
      phase: "idle",
      skippedOnce: false,
      rewatched: false,
      liked: false,
    });
  });

  it("oynatma ve duraklatma arasında geçiş yapar", () => {
    expect(run([{ type: "PLAY" }]).phase).toBe("playing");
    expect(run([{ type: "PLAY" }, { type: "PAUSE" }]).phase).toBe("paused");
    // Duraklatılmışken gelen PAUSE yoksayılır.
    expect(run([{ type: "PAUSE" }]).phase).toBe("idle");
  });

  it("eşik altına düşünce kaydırır ve beğenmez", () => {
    const state = run([{ type: "PLAY" }, { type: "FOUND_SKIP" }]);
    expect(state).toEqual({
      phase: "skipped",
      skippedOnce: true,
      rewatched: false,
      liked: false,
    });
  });

  it("bekleyen veya duraklatılmış izleyici kendiliğinden kaydırmaz", () => {
    expect(run([{ type: "FOUND_SKIP" }]).phase).toBe("idle");
    expect(run([{ type: "PLAY" }, { type: "PAUSE" }, { type: "FOUND_SKIP" }]).phase).toBe("paused");
  });

  it("“yine de izle” kaydırmayı bir kez devre dışı bırakır", () => {
    const state = run([
      { type: "PLAY" },
      { type: "FOUND_SKIP" },
      { type: "REWATCH" },
      { type: "FOUND_SKIP" },
    ]);
    expect(state.phase).toBe("playing");
    expect(state.rewatched).toBe(true);
    expect(state.skippedOnce).toBe(true);
  });

  it("kaydırmadan sona ulaşan video beğenilir", () => {
    const state = run([
      { type: "PLAY" },
      { type: "REACHED_END", skipSecond: null },
    ]);
    expect(state.phase).toBe("ended");
    expect(state.liked).toBe(true);
  });

  it("kaydırdıktan sonra yine de izleyip bitiren beğenmez", () => {
    const state = run([
      { type: "PLAY" },
      { type: "FOUND_SKIP" },
      { type: "REWATCH" },
      { type: "REACHED_END", skipSecond: 8 },
    ]);
    expect(state.phase).toBe("ended");
    expect(state.liked).toBe(false);
  });

  it("kaydırma ekranındayken bitiş olayı durumu bozmaz", () => {
    const skipped = run([{ type: "PLAY" }, { type: "FOUND_SKIP" }]);
    expect(viewerReducer(skipped, { type: "REACHED_END", skipSecond: 8 })).toBe(skipped);
  });

  it("bittikten sonra tekrar oynatmak videoyu sıfırlar", () => {
    const state = run([
      { type: "PLAY" },
      { type: "REACHED_END", skipSecond: null },
      { type: "PLAY" },
    ]);
    expect(state).toEqual({
      phase: "playing",
      skippedOnce: false,
      rewatched: false,
      liked: false,
    });
  });

  it("kaydırma noktasının ötesine elle atlamak kaydırmayı devre dışı bırakır", () => {
    const state = run([
      { type: "PLAY" },
      { type: "SEEK", target: 10, skipSecond: 8 },
    ]);
    expect(state.phase).toBe("playing");
    expect(state.rewatched).toBe(true);
    expect(state.liked).toBe(false);
    // Bu izlemede artık otomatik kaydırma tetiklenmez.
    expect(viewerReducer(state, { type: "FOUND_SKIP" }).phase).toBe("playing");
  });

  it("kaydırma noktasından önceye dönmek otomatik kaydırmayı yeniden etkinleştirir", () => {
    const state = run([
      { type: "PLAY" },
      { type: "SEEK", target: 3, skipSecond: 8 },
    ]);
    expect(state.rewatched).toBe(false);
    expect(state.skippedOnce).toBe(false);
    expect(viewerReducer(state, { type: "FOUND_SKIP" }).phase).toBe("skipped");
  });

  it("bekleyen durumda ileri sarmak duraklatılmış izleme başlatır", () => {
    const state = viewerReducer(initialViewerState, { type: "SEEK", target: 4, skipSecond: 8 });
    expect(state.phase).toBe("paused");
    expect(state.rewatched).toBe(false);
    expect(state.liked).toBe(false);
  });

  it("bekleyen durumda başa sarmak ilk durumu korur", () => {
    expect(viewerReducer(initialViewerState, { type: "SEEK", target: 0, skipSecond: 8 })).toEqual(
      initialViewerState,
    );
  });

  it("kaydırdıktan sonra kaydırma noktasının önüne dönmek otomatik kaydırmayı yeniden kurar", () => {
    const skipped = run([{ type: "PLAY" }, { type: "FOUND_SKIP" }]);
    const paused = viewerReducer(skipped, { type: "SEEK", target: 2, skipSecond: 8 });
    expect(paused.phase).toBe("paused");
    expect(paused.rewatched).toBe(false);
    expect(paused.skippedOnce).toBe(false);
    expect(paused.liked).toBe(false);
    // Devam edince 8. saniyede yeniden kaydırır.
    const resumed = viewerReducer(paused, { type: "PLAY" });
    expect(viewerReducer(resumed, { type: "FOUND_SKIP" }).phase).toBe("skipped");
  });

  it("RESET her şeyi sıfırlar", () => {
    const ended = run([{ type: "PLAY" }, { type: "REACHED_END", skipSecond: null }]);
    expect(viewerReducer(ended, { type: "RESET" })).toEqual(initialViewerState);
  });
});
