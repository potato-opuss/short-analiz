import { describe, expect, it } from "vitest";
import {
  DEFAULT_THRESHOLD,
  computeSkipSecond,
  deriveState,
  interestPointAt,
  predictedRetention,
  scoreTone,
} from "./interest";
import type { CharacterState, InterestPoint } from "./types";

function curve(scores: number[]): InterestPoint[] {
  return scores.map((score, second) => ({
    second,
    start: second,
    end: second + 1,
    score,
    state: deriveState(score, second, [], DEFAULT_THRESHOLD),
    flags: [],
    factors: [],
    reasons: [],
  }));
}

describe("computeSkipSecond", () => {
  it("eşik altı iki ardışık saniyede ikinci saniyeyi döndürür", () => {
    // 0:60, 1:55, 2:50, 3:30, 4:35, 5:70 → 3 ve 4 eşik altı, kaydırma 4. saniye
    expect(computeSkipSecond(curve([60, 55, 50, 30, 35, 70]), 42)).toBe(4);
  });

  it("tek başına eşik altı saniye kaydırmaya yol açmaz", () => {
    expect(computeSkipSecond(curve([60, 41, 45, 43, 30, 80]), 42)).toBeNull();
  });

  it("eşiğe eşit puan eşik altı sayılmaz", () => {
    expect(computeSkipSecond(curve([42, 42, 42]), 42)).toBeNull();
    expect(computeSkipSecond(curve([42, 41, 41]), 42)).toBe(2);
  });

  it("eşik değişince kaydırma noktası değişir", () => {
    const points = curve([60, 50, 50, 40, 40, 90]);
    expect(computeSkipSecond(points, 45)).toBe(4);
    expect(computeSkipSecond(points, 38)).toBeNull();
    expect(computeSkipSecond(points, 55)).toBe(2);
  });

  it("ilk saniye eşik altı olsa bile tek başına kaydırma sayılmaz", () => {
    expect(computeSkipSecond(curve([20, 60, 60]), 42)).toBeNull();
  });

  it("boş veya tek saniyelik eğride kaydırma yoktur", () => {
    expect(computeSkipSecond([], 42)).toBeNull();
    expect(computeSkipSecond(curve([10]), 42)).toBeNull();
  });

  it("ardışık olmayan saniye numaraları eşleşme sayılmaz", () => {
    const gapped: InterestPoint[] = [
      ...curve([20]),
      { ...curve([20])[0], second: 5, start: 5, end: 6 },
    ];
    expect(computeSkipSecond(gapped, 42)).toBeNull();
  });
});

describe("predictedRetention", () => {
  it("kaydırma yoksa %100 döndürür", () => {
    expect(predictedRetention(null, 22)).toBe(100);
  });

  it("kaydırma saniyesini yüzdeye çevirir", () => {
    expect(predictedRetention(8, 22)).toBe(36);
    expect(predictedRetention(4, 22)).toBe(18);
  });

  it("süre sıfırsa %100 döndürür", () => {
    expect(predictedRetention(4, 0)).toBe(100);
  });
});

describe("deriveState", () => {
  const cases: Array<[number, number, CharacterState]> = [
    [90, 0, "curious"],
    [55, 1, "curious"],
    [86, 5, "laughing"],
    [85, 5, "enjoying"],
    [70, 5, "enjoying"],
    [58, 5, "neutral"],
    [57, 5, "bored"],
    [20, 5, "bored"],
    [90, 1, "curious"],
  ];

  it.each(cases)("puan %i, saniye %i → %s", (score, second, expected) => {
    expect(deriveState(score, second, [], 42)).toBe(expected);
  });

  it("ilk iki saniyede eşik altındaysa meraklı olmaz", () => {
    expect(deriveState(59, 0, [], 60)).toBe("neutral");
    expect(deriveState(55, 0, [], 60)).toBe("bored");
  });

  it("eşik altında kafa karışıklığı ve sinir bayraklarını önceliklendirir", () => {
    expect(deriveState(30, 5, ["confusion"], 42)).toBe("confused");
    expect(deriveState(30, 5, ["anger"], 42)).toBe("angry");
    expect(deriveState(30, 5, ["confusion", "anger"], 42)).toBe("confused");
  });

  it("eşiğin üstündeyse bayraklar durumu değiştirmez", () => {
    expect(deriveState(58, 5, ["confusion", "anger"], 42)).toBe("neutral");
  });
});

describe("interestPointAt", () => {
  const points = curve([10, 20, 30]);

  it("saniye indeksine göre nokta seçer", () => {
    expect(interestPointAt(points, 0)?.score).toBe(10);
    expect(interestPointAt(points, 1.99)?.score).toBe(20);
  });

  it("sınır dışındaki zamanı en yakın uca sabitler", () => {
    expect(interestPointAt(points, -5)?.score).toBe(10);
    expect(interestPointAt(points, 99)?.score).toBe(30);
  });

  it("boş eğride null döner", () => {
    expect(interestPointAt([], 3)).toBeNull();
  });
});

describe("scoreTone", () => {
  it("puana göre renk döndürür", () => {
    expect(scoreTone(null)).toBe("#8f8b84");
    expect(scoreTone(90)).toBe("#ff9a5c");
    expect(scoreTone(72)).toBe("#f5b942");
    expect(scoreTone(60)).toBe("#63d8b6");
    expect(scoreTone(30)).toBe("#ff6d6d");
  });
});
