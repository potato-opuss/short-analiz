import { describe, expect, it } from "vitest";
import { clientFileProblem, MAX_UPLOAD_BYTES, normalizeApiError } from "./api";

describe("normalizeApiError", () => {
  it("yapılandırılmış hata gövdesini Türkçe alanlarla döndürür", () => {
    const error = normalizeApiError(
      {
        error: {
          code: "provider_auth",
          title: "API anahtarı reddedildi",
          message: "Sağlayıcı 401 döndürdü.",
          hint: "Anahtarı kontrol et.",
        },
      },
      401,
    );
    expect(error).toEqual({
      code: "provider_auth",
      title: "API anahtarı reddedildi",
      message: "Sağlayıcı 401 döndürdü.",
      hint: "Anahtarı kontrol et.",
    });
  });

  it("FastAPI detail metnini kullanır", () => {
    const error = normalizeApiError({ detail: "Dosya çok büyük" }, 413);
    expect(error.message).toBe("Dosya çok büyük");
    expect(error.title).toBe("Dosya çok büyük");
    expect(error.hint).toBeTruthy();
  });

  it("doğrulama hatası dizisindeki ilk mesajı alır", () => {
    const error = normalizeApiError(
      { detail: [{ loc: ["body", "provider"], msg: "Geçersiz sağlayıcı", type: "literal_error" }] },
      422,
    );
    expect(error.message).toBe("Geçersiz sağlayıcı");
    expect(error.code).toBe("http_422");
  });

  it("bilinmeyen gövde ve durum için anlaşılır varsayılan üretir", () => {
    const error = normalizeApiError("<html>", 500);
    expect(error.code).toBe("http_500");
    expect(error.title).toBe("Sunucu hatası");
    expect(error.message).toMatch(/beklenmeyen/);
    expect(error.hint).toBeTruthy();
  });

  it("ağ hatası olmayan durumlarda da boş gövdeyi yönetir", () => {
    const error = normalizeApiError(null, 429);
    expect(error.title).toBe("İstek sınırına ulaşıldı");
  });
});

describe("clientFileProblem", () => {
  function fakeFile(name: string, size: number): File {
    const file = new File(["x"], name, { type: "video/mp4" });
    Object.defineProperty(file, "size", { value: size });
    return file;
  }

  it("desteklenen uzantı ve boyuttaki dosyayı kabul eder", () => {
    expect(clientFileProblem(fakeFile("video.mp4", 1024))).toBeNull();
    expect(clientFileProblem(fakeFile("KLIP.MOV", 1024))).toBeNull();
    expect(clientFileProblem(fakeFile("klip.webm", 1024))).toBeNull();
  });

  it("desteklenmeyen türü reddeder", () => {
    expect(clientFileProblem(fakeFile("foto.jpg", 1024))).toMatch(/desteklenmiyor/);
    expect(clientFileProblem(fakeFile("senaryo.pdf", 1024))).toMatch(/desteklenmiyor/);
  });

  it("boş dosyayı reddeder", () => {
    expect(clientFileProblem(fakeFile("bos.mp4", 0))).toMatch(/boş/);
  });

  it("250 MB üzeri dosyayı reddeder", () => {
    expect(clientFileProblem(fakeFile("dev.mp4", MAX_UPLOAD_BYTES + 1))).toMatch(/çok büyük/);
  });
});
