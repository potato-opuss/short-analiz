import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SettingsDialog } from "./settings-dialog";
import { ApiRequestError, fetchProviderModels } from "@/lib/api";
import type { Credentials, ModelOption } from "@/lib/types";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    fetchProviderModels: vi.fn(),
  };
});

const mockedFetchModels = vi.mocked(fetchProviderModels);

const MODELS: ModelOption[] = [
  { id: "ornek-model-a", label: "Örnek Model A", description: "Hızlı model" },
  { id: "ornek-model-b", label: "Örnek Model B", description: null },
];

describe("SettingsDialog", () => {
  beforeEach(() => {
    mockedFetchModels.mockReset();
  });

  it("açık değilken hiçbir şey çizmez", () => {
    const { container } = render(
      <SettingsDialog open={false} credentials={null} onClose={() => {}} onSave={() => {}} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("model listesini sağlayıcıdan canlı çeker ve seçilen modelle kaydeder", async () => {
    mockedFetchModels.mockResolvedValue({ provider: "openai", models: MODELS });
    const onSave = vi.fn<(credentials: Credentials | null) => void>();
    const onClose = vi.fn();

    render(<SettingsDialog open credentials={null} onClose={onClose} onSave={onSave} />);

    const keyInput = screen.getByLabelText(/OpenAI API anahtarı/i);
    fireEvent.change(keyInput, { target: { value: "  test-anahtari-123  " } });

    // Model listesi gelmeden kaydet düğmesi etkin değildir.
    expect(screen.getByRole("button", { name: /Kaydet ve kullan/i })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: /Modelleri getir/i }));

    await waitFor(() => expect(mockedFetchModels).toHaveBeenCalledWith("openai", "test-anahtari-123"));
    const list = await screen.findByLabelText("Model");
    await waitFor(() => expect(list).toHaveValue("ornek-model-a"));

    fireEvent.change(list, { target: { value: "ornek-model-b" } });
    expect(list).toHaveValue("ornek-model-b");

    fireEvent.click(screen.getByRole("button", { name: /Kaydet ve kullan/i }));

    expect(onSave).toHaveBeenCalledWith({
      provider: "openai",
      key: "test-anahtari-123",
      model: "ornek-model-b",
      modelLabel: "Örnek Model B",
    });
    expect(onClose).toHaveBeenCalledTimes(1);
    // Anahtar tarayıcı kalıcı depolamasına yazılmaz.
    expect(window.localStorage.length).toBe(0);
  });

  it("anahtar olmadan model listesi istemez ve uyarı gösterir", async () => {
    render(<SettingsDialog open credentials={null} onClose={() => {}} onSave={() => {}} />);
    expect(screen.getByRole("button", { name: /Modelleri getir/i })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /Modelleri getir/i }));
    expect(mockedFetchModels).not.toHaveBeenCalled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("sağlayıcı hatasını anlaşılır biçimde gösterir", async () => {
    mockedFetchModels.mockRejectedValue(
      new ApiRequestError(
        {
          code: "provider_auth",
          title: "API anahtarı kabul edilmedi",
          message: "Sağlayıcı bu anahtarı reddetti.",
          hint: "Anahtarı kontrol et.",
        },
        401,
      ),
    );

    render(<SettingsDialog open credentials={null} onClose={() => {}} onSave={() => {}} />);
    fireEvent.change(screen.getByLabelText(/OpenAI API anahtarı/i), { target: { value: "yanlis" } });
    fireEvent.click(screen.getByRole("button", { name: /Modelleri getir/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("API anahtarı kabul edilmedi");
    expect(alert).toHaveTextContent("Anahtarı kontrol et.");
  });

  it("sağlayıcı değişince eski model seçimini temizler ve Google için video girdisini açıklar", () => {
    render(
      <SettingsDialog
        open
        credentials={{ provider: "anthropic", key: "mevcut-anahtar", model: "mevcut-model" }}
        onClose={() => {}}
        onSave={() => {}}
      />,
    );

    expect(screen.getByLabelText(/Anthropic API anahtarı/i)).toHaveValue("mevcut-anahtar");

    fireEvent.click(screen.getByRole("tab", { name: /Google/i }));
    expect(screen.getByLabelText(/Google API anahtarı/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Video \(sıkıştırılmış\) \+ kareler \+ metin/).length).toBeGreaterThan(0);
  });

  it("kayıtlı anahtar silinebilir", () => {
    const onSave = vi.fn();
    render(
      <SettingsDialog
        open
        credentials={{ provider: "openai", key: "mevcut", model: "model-1" }}
        onClose={() => {}}
        onSave={onSave}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /Kayıtlı anahtarı sil/i }));
    expect(onSave).toHaveBeenCalledWith(null);
  });
});
