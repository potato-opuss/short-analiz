"""Kullanıcıya gösterilebilecek, anlaşılır hata nesneleri."""

from __future__ import annotations

from .schemas import ApiError


def api_error(code: str, title: str, message: str, hint: str | None = None) -> ApiError:
    return ApiError(code=code, title=title, message=message, hint=hint)


class ShortAnalizError(Exception):
    """Gövdesi istemciye `{"error": {...}}` olarak dönecek uygulama hatası."""

    def __init__(self, error: ApiError, status_code: int = 400):
        super().__init__(error.message)
        self.error = error
        self.status_code = status_code


ERRORS: dict[str, tuple[int, ApiError]] = {
    "provider_unknown": (
        400,
        api_error(
            "provider_unknown",
            "Bilinmeyen sağlayıcı",
            "Seçilen sağlayıcı desteklenmiyor.",
            "OpenAI, Anthropic veya Google sağlayıcılarından birini seç.",
        ),
    ),
    "model_required": (
        400,
        api_error(
            "model_required",
            "Model seçilmedi",
            "Yapay zeka yorumu için sağlayıcı ve model adı gerekli.",
            "Ayarlar penceresinden anahtarını girip model listesini getir.",
        ),
    ),
    "provider_key_missing": (
        401,
        api_error(
            "provider_key_missing",
            "API anahtarı eksik",
            "Sağlayıcı isteği için X-Provider-Key başlığında bir anahtar gönderilmedi.",
            "Ayarlar penceresine anahtarını gir. Anahtar yalnızca istek süresince kullanılır.",
        ),
    ),
    "provider_key_invalid": (
        401,
        api_error(
            "provider_key_invalid",
            "API anahtarı reddedildi",
            "Sağlayıcı gönderilen anahtarı kabul etmedi.",
            "Anahtarın doğru kopyalandığından ve seçilen sağlayıcıya ait olduğundan emin ol.",
        ),
    ),
    "file_missing": (
        400,
        api_error(
            "file_missing",
            "Video bulunamadı",
            "İstekte 'video' adlı bir dosya alanı yok.",
            "Video dosyasını seçip tekrar yükle.",
        ),
    ),
    "file_empty": (
        400,
        api_error(
            "file_empty",
            "Dosya boş",
            "Yüklenen video dosyası boş görünüyor.",
            "Başka bir video seçip tekrar dene.",
        ),
    ),
    "file_too_large": (
        413,
        api_error(
            "file_too_large",
            "Dosya çok büyük",
            "Video izin verilen 250 MB sınırını aşıyor.",
            "Videoyu kısaltıp veya sıkıştırıp tekrar yükle.",
        ),
    ),
    "file_type_unsupported": (
        400,
        api_error(
            "file_type_unsupported",
            "Desteklenmeyen dosya türü",
            "Bu dosya türü işlenemiyor.",
            "MP4, MOV, M4V, WEBM veya MKV biçimlerinden birini yükle.",
        ),
    ),
    "invalid_video": (
        422,
        api_error(
            "invalid_video",
            "Video okunamadı",
            "FFprobe bu dosyada geçerli bir video akışı bulamadı.",
            "Dosyanın bozuk olmadığından ve bir video içerdiğinden emin ol.",
        ),
    ),
    "media_tool_error": (
        500,
        api_error(
            "media_tool_error",
            "Medya araçları çalıştırılamadı",
            "FFmpeg veya FFprobe sunucuda başlatılamadı ya da işlemi zaman aşımına uğradı.",
            "Sunucuda FFmpeg/FFprobe kurulu ve PATH'te erişilebilir olmalı; Docker imajı bunları içerir.",
        ),
    ),
    "validation_error": (
        422,
        api_error(
            "validation_error",
            "İstek doğrulanamadı",
            "Gönderilen bilgilerden biri eksik veya beklenen biçimde değil.",
            "Seçili sağlayıcı, model ve video dosyasını kontrol edip tekrar dene.",
        ),
    ),
    "job_not_found": (
        404,
        api_error(
            "job_not_found",
            "Analiz bulunamadı",
            "Bu kimliğe ait bir analiz kaydı yok. Sunucu yeniden başladıysa veya süre dolduysa kayıt silinmiş olabilir.",
            "Videoyu yeniden yükleyebilirsin.",
        ),
    ),
    "job_not_ready": (
        409,
        api_error(
            "job_not_ready",
            "Analiz henüz hazır değil",
            "AI yorumu, ölçümler tamamlandıktan sonra istenebilir.",
            "Analiz bitene kadar bekle.",
        ),
    ),
    "ai_not_configured": (
        400,
        api_error(
            "ai_not_configured",
            "Yapay zeka yapılandırılmadı",
            "Bu analiz için sağlayıcı veya model seçilmemiş.",
            "Ayarlar penceresinden sağlayıcı, anahtar ve model seçip tekrar dene.",
        ),
    ),
    "ai_provider_auth": (
        401,
        api_error(
            "ai_provider_auth",
            "API anahtarı kabul edilmedi",
            "Sağlayıcı bu anahtarı reddetti (401/403).",
            "Anahtarın doğru ve ilgili sağlayıcıya ait olduğundan emin ol; model erişimini kontrol et.",
        ),
    ),
    "ai_provider_rate_limit": (
        429,
        api_error(
            "ai_provider_rate_limit",
            "Sağlayıcı istek sınırına ulaşıldı",
            "Sağlayıcı kısa sürede çok fazla istek aldığı için yorumu reddetti.",
            "Biraz bekleyip tekrar dene veya sağlayıcı kotanı kontrol et.",
        ),
    ),
    "ai_provider_model": (
        400,
        api_error(
            "ai_provider_model",
            "Model kullanılamadı",
            "Seçilen model bu anahtarla kullanılamıyor veya artık mevcut değil.",
            "Model listesini yenileyip başka bir model seç.",
        ),
    ),
    "ai_provider_error": (
        502,
        api_error(
            "ai_provider_error",
            "Sağlayıcıdan geçerli yanıt alınamadı",
            "Sağlayıcı isteği yanıtladı ama beklenen biçimde geçerli bir yorum döndürmedi.",
            "Tekrar dene veya sağlayıcıyı/modeli değiştir.",
        ),
    ),
    "ai_provider_timeout": (
        504,
        api_error(
            "ai_provider_timeout",
            "Sağlayıcı zaman aşımına uğradı",
            "Sağlayıcı isteği beklenen süre içinde yanıtlamadı.",
            "Tekrar dene veya daha küçük bir video/model seç.",
        ),
    ),
    "ai_provider_unreachable": (
        503,
        api_error(
            "ai_provider_unreachable",
            "Sağlayıcıya ulaşılamadı",
            "Sağlayıcı API'sine ağ bağlantısı kurulamadı.",
            "İnternet bağlantını kontrol edip tekrar dene.",
        ),
    ),
    "internal_error": (
        500,
        api_error(
            "internal_error",
            "Beklenmeyen bir sunucu hatası",
            "İşlem sırasında beklenmeyen bir sorun oluştu.",
            "Birkaç saniye sonra tekrar denemek genellikle yeterlidir.",
        ),
    ),
}


def get_error(key: str) -> ShortAnalizError:
    status, error = ERRORS.get(key, ERRORS["internal_error"])
    return ShortAnalizError(error.copy(deep=True), status)
