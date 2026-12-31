import { describe, expect, it } from "vitest";
import {
  buildDemoResult,
  cloneDemoResult,
  DEMO_DURATION,
  DEMO_STATE_TOUR,
  DEMO_VIDEO_URL,
} from "./demo";
import { DEFAULT_THRESHOLD, computeSkipSecond, deriveState } from "./interest";
import type { CharacterState } from "./types";

describe("demo senaryoları", () => {
  it("örnek video yolu ve süresi tanımlıdır", () => {
    expect(DEMO_VIDEO_URL).toBe("/demo.mp4");
    expect(DEMO_DURATION).toBe(22);
  });

  it("ilgi düşüşü senaryosu 8. saniyede kaydırır ve örnek veri olarak işaretlenir", () => {
    const demo = buildDemoResult("skip");
    expect(demo.demo).toBe(true);
    expect(demo.skip_second).toBe(8);
    expect(computeSkipSecond(demo.interest_curve, DEFAULT_THRESHOLD)).toBe(8);
    expect(demo.predicted_retention).toBe(36);
    expect(demo.duration).toBe(DEMO_DURATION);
    expect(demo.interest_curve).toHaveLength(DEMO_DURATION);
    expect(demo.ai.status).toBe("ok");
    expect(demo.ai.provider).toBe("google");
    expect(demo.notes.join(" ")).toContain("örnek");
  });

  it("güçlü senaryoda kaydırma yoktur ve beğeni yolu açıktır", () => {
    const demo = buildDemoResult("strong");
    expect(demo.skip_second).toBeNull();
    expect(computeSkipSecond(demo.interest_curve, DEFAULT_THRESHOLD)).toBeNull();
    expect(demo.predicted_retention).toBe(100);
    expect(Math.min(...demo.interest_curve.map((point) => point.score))).toBeGreaterThanOrEqual(
      DEFAULT_THRESHOLD,
    );
  });

  it("ilgi düşüşü senaryosunda tüm izleyici durumları erişilebilir", () => {
    const demo = buildDemoResult("skip");
    const reachable = new Set<CharacterState>(
      demo.interest_curve.map((point) =>
        deriveState(point.score, point.second, point.flags, DEFAULT_THRESHOLD),
      ),
    );
    reachable.add("waiting");
    reachable.add("swiping");

    for (const state of DEMO_STATE_TOUR) {
      expect(reachable.has(state), `durum eksik: ${state}`).toBe(true);
    }
    expect(reachable.size).toBe(9);
  });

  it("klonlanan sonuç ayrı bir nesnedir", () => {
    const first = cloneDemoResult("skip");
    const second = cloneDemoResult("skip");
    expect(first).not.toBe(second);
    expect(first.interest_curve).not.toBe(second.interest_curve);
    first.issues.pop();
    expect(second.issues.length).toBe(buildDemoResult("skip").issues.length);
  });

  it("her sorun zorunlu alanları taşır", () => {
    for (const variant of ["skip", "strong"] as const) {
      const demo = buildDemoResult(variant);
      expect(demo.issues.length).toBeGreaterThan(0);
      const ids = new Set<string>();
      for (const issue of demo.issues) {
        expect(ids.has(issue.id)).toBe(false);
        ids.add(issue.id);
        expect(issue.end).toBeGreaterThanOrEqual(issue.start);
        expect(issue.start).toBeGreaterThanOrEqual(0);
        expect(issue.end).toBeLessThanOrEqual(DEMO_DURATION);
        expect(issue.what.length).toBeGreaterThan(10);
        expect(issue.why.length).toBeGreaterThan(10);
        expect(issue.how_to_fix.length).toBeGreaterThan(10);
        expect(issue.evidence.length).toBeGreaterThan(5);
      }
      expect(demo.priority_fixes.length).toBeGreaterThan(0);
      expect(demo.priority_fixes.length).toBeLessThanOrEqual(5);
      for (const fix of demo.priority_fixes) {
        expect(fix.issue_ids.some((id) => ids.has(id))).toBe(true);
      }
    }
  });
});
