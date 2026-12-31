import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import HomePage from "./page";

const DEMO_HINT = /İzleyici 8\. saniyede kaydırır/;

function startDemo(name: RegExp) {
  fireEvent.click(screen.getByRole("button", { name }));
}

describe("HomePage akışı (örnek verilerle)", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
  });

  it("açılışta tanıtım, örnek senaryo seçenekleri ve boş zaman çizelgesi görünür", () => {
    render(<HomePage />);
    expect(screen.getByText("Örneklerle dene")).toBeInTheDocument();
    expect(screen.getByText("İlgi zaman çizelgesi")).toBeInTheDocument();
    expect(screen.getByText("Videonu buraya bırak")).toBeInTheDocument();
    expect(screen.getByText("İzleyici bekliyor")).toBeInTheDocument();
    expect(screen.getAllByText(/gerçek izleyici verisi değil/i).length).toBeGreaterThan(0);
  });

  it("ilgi düşüşü örneği: 8. saniyede kaydırır, ‘yine de izle’ sonrası beğeni oluşmaz", async () => {
    const { container } = render(<HomePage />);
    startDemo(DEMO_HINT);

    expect(screen.getByText("Örnek rapor")).toBeInTheDocument();
    expect(screen.getAllByText("örnek veri").length).toBeGreaterThan(0);
    expect(screen.getByText("İyi")).toBeInTheDocument();

    const startButton = await screen.findByRole("button", { name: "İzleyiciyi başlat" }, { timeout: 4000 });
    fireEvent.click(startButton);

    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "İzleyiciyi başlat" })).not.toBeInTheDocument(),
    );

    const video = container.querySelector("video");
    expect(video).not.toBeNull();
    expect(video).toHaveAttribute("src", "/demo.mp4");

    // Gerçek video yerine jsdom'daki medya zamanını ilerlet.
    video!.currentTime = 8;

    await waitFor(() => expect(screen.getByText("İzleyici kaydırdı")).toBeInTheDocument(), {
      timeout: 3000,
    });
    expect(screen.getByText("8. saniyede geçti")).toBeInTheDocument();
    expect(await screen.findByText("Kaydırıp geçti", {}, { timeout: 3000 })).toBeInTheDocument();

    const rewatch = screen.getByRole("button", { name: /Yine de izle/i });
    fireEvent.click(rewatch);

    await waitFor(() => expect(screen.queryByText("İzleyici kaydırdı")).not.toBeInTheDocument(), {
      timeout: 3000,
    });

    video!.currentTime = 21.99;
    await waitFor(() => expect(screen.getByText("Sonuna kadar izledi")).toBeInTheDocument(), {
      timeout: 3000,
    });
    expect(await screen.findByText("Yine de izledi", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.queryByText("Beğendi")).not.toBeInTheDocument();
  });

  it("güçlü video örneği sonuna kadar izlenir ve beğenilir", async () => {
    const { container } = render(<HomePage />);
    startDemo(/Güçlü video/);

    expect(screen.getByText("Çok güçlü")).toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "İzleyiciyi başlat" }, { timeout: 4000 }));

    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "İzleyiciyi başlat" })).not.toBeInTheDocument(),
    );

    const video = container.querySelector("video");
    expect(video).not.toBeNull();
    video!.currentTime = 21.99;

    await waitFor(
      () => expect(screen.getAllByText("Beğendi").length).toBeGreaterThan(0),
      { timeout: 3000 },
    );
    expect(screen.getByText("Sonuna kadar izledi")).toBeInTheDocument();
  });

  it("rapordaki sorun kartı ile zaman çizelgesindeki işaret birlikte seçilir", async () => {
    const { container } = render(<HomePage />);
    startDemo(DEMO_HINT);

    // Sorun işaretleri: zaman çizelgesindeki aria-pressed düğmeleri.
    const markers = screen
      .getAllByRole("button")
      .filter((button) => (button.getAttribute("aria-label") ?? "").includes("önem."));
    expect(markers.length).toBeGreaterThan(0);
    expect(markers[0]).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(markers[0]);
    await waitFor(() => expect(markers[0]).toHaveAttribute("aria-pressed", "true"));
    expect(container.querySelectorAll('[aria-expanded="true"]').length).toBe(1);
  });

  it("örnek senaryolar arasında geçiş yeni bir oturum başlatır", async () => {
    render(<HomePage />);
    startDemo(DEMO_HINT);
    expect(screen.getByText("İyi")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Güçlü video" }));
    expect(screen.getByText("Çok güçlü")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "İzleyiciyi başlat" }, { timeout: 4000 })).toBeInTheDocument();
  });
});
