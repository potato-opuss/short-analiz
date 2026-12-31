import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ViewerCharacter } from "./viewer-character";
import { STATE_LABELS } from "@/lib/interest";
import type { CharacterState } from "@/lib/types";

const STATES: CharacterState[] = [
  "waiting",
  "curious",
  "enjoying",
  "laughing",
  "neutral",
  "bored",
  "confused",
  "angry",
  "swiping",
];

describe("ViewerCharacter", () => {
  it.each(STATES)("%s durumu için erişilebilir SVG çizer", (state) => {
    render(<ViewerCharacter state={state} ariaLabel={`İzleyici: ${STATE_LABELS[state]}`} />);
    const svg = screen.getByRole("img", { name: `İzleyici: ${STATE_LABELS[state]}` });
    expect(svg.tagName.toLowerCase()).toBe("svg");
    expect(svg).toHaveAttribute("viewBox", "0 0 320 372");
  });

  it("dokuz durumun tamamı benzersiz etiketlere sahiptir", () => {
    expect(new Set(STATES.map((state) => STATE_LABELS[state])).size).toBe(9);
  });

  it("varsayılan etiket durum adını içerir", () => {
    render(<ViewerCharacter state="swiping" />);
    expect(screen.getByRole("img", { name: /swiping/ })).toBeInTheDocument();
  });
});
