# short analiz

Dikey kısa videonu kodla çizilmiş sanal bir izleyiciye izletir. İzleyici sıkılırsa kaydırıp geçer; yapay zekâ da ölçümlerle birlikte nerede, neden koptuğunu saniye saniye anlatır.

Türkçe arayüz, koyu tema, Next.js ön yüz ve FastAPI arka uçtan oluşur. Ölçümler kodla yapılır; yapay zekâ yalnızca yorumlar ve önceliklendirir.

## Hızlı başlangıç

Gereken tek şey Docker ve Docker Compose'dur.

```bash
cp .env.example .env   # isteğe bağlı; varsayılanlarla da çalışır
docker compose up --build
```

- Uygulama: http://localhost:3000
- API sağlık kontrolü: http://localhost:8000/health
- API belgeleri: http://localhost:8000/docs

İlk analizde Whisper ve PaddleOCR modelleri indirilir. Bu yüzden ilk video birkaç dakika sürebilir; sonrakiler hızlıdır. Modeller Docker volume'larında (`model_cache`, `paddlex_cache`) saklanır. Örnek videoyla hemen denemek için arayüzdeki **Örnek senaryolar** düğmelerini kullanabilirsin; bunlar sahte veriyle çalışır ve API çağrısı yapmaz.

Durdurmak için `Ctrl+C`, temizlemek için `docker compose down`; indirilen modelleri de silmek için `docker compose down -v`.

> İpucu: İlk denemede daha hızlı sonuç için `.env` içinde `WHISPER_MODEL=tiny` veya `base` seçilebilir. Varsayılan `small`, Türkçe için daha dengelidir. CPU'da rahat çalışma için en az 6 GB boş RAM önerilir.

## Android APK

Depoda `android/` altında küçük bir Android kabuğu vardır. Bu APK analizi kendi içinde yapmaz; arayüzü WebView içinde açar ve sunucuda çalışan uygulamaya bağlanır. Analiz için Whisper, PaddleOCR ve FFmpeg gerektiğinden arka uç telefonda değil, Docker çalışan bir bilgisayarda veya sunucuda çalışmalıdır.

APK'yı GitHub'daki **Releases** bölümünden indirebilir (`short-analiz.apk`) veya kendin derleyebilirsin:

```bash
cd android
./gradlew :app:assembleDebug
# Çıktı: app/build/outputs/apk/debug/app-debug.apk
```

Kullanım:

1. Bilgisayarda `docker compose up --build` çalıştır.
2. Telefon ile bilgisayar aynı ağda olsun.
3. APK'yı aç, sunucu adresini gir: `http://<bilgisayarın-ip-adresi>:3000` (örnek: `http://192.168.1.10:3000`).
4. Videoyu seçmek için telefonun dosya/galeri seçicisi açılır. **Sunucu** düğmesiyle adresi sonradan değiştirebilirsin.

Adres telefonda saklanır; sağlayıcı API anahtarları yalnızca oturum boyunca WebView içinde tutulur, APK'da gömülü anahtar yoktur.

## Nasıl çalışır?

1. Videoyu yükle veya örnek senaryoyu aç. Analiz sürerken her aşama (FFprobe, ses ayırma, konuşma tanıma, sahne kesme, OCR, ölçümler, sentez, yapay zekâ) ayrı ayrı gösterilir.
2. Sol üstteki SVG izleyici karakteri videoyu izler. Gözleri, kaşları, ağzı, başı ve parmağı ayrı ayrı hareket eder; durumu saniyelik ilgi tahminine göre değişir.
3. İki ardışık saniye eşiğin altında kalırsa izleyici kaydırır, video o saniyede durur ve kaydırma anı gösterilir. **Yine de izle** ile kalanı izlenebilir. Video sonuna kadar izlenirse izleyici beğenir.
4. Alttaki zaman çizelgesinde ilgi grafiği, tıklanabilir hata işaretleri ve eşik ayarı bulunur. Bir işarete tıklamak videoyu o ana götürür.
5. Sağdaki raporda genel puan, alt puanlar, her sorun için saniye aralığı / ne yanlış / neden sıkar / nasıl düzeltilir / önem derecesi ve öncelikli 5 düzeltme yer alır.

### Ölçülenler

| Alan | Ölçüm |
| --- | --- |
| Seslendirme–altyazı gecikmesi | faster-whisper kelime zaman damgaları ile OCR satırları kelime kelime eşleştirilir; gecikme milisaniye cinsinden raporlanır. |
| Altyazı | Satır uzunluğu, ekranda kalma süresi, okuma hızı (karakter/sn), yazım denetimi, kenara taşma, arayüz alanının altına taşma. |
| Kanca | İlk 3 saniyedeki konuşma başlangıcı, kelime sayısı, soru/rakam, ekran yazısı, kesme ve hareket. |
| Ses | EBU R128 ses yüksekliği (LUFS), true peak, sessizlikler, konuşma hızı, dolgu kelimeler, müzik dengesi (sezgisel tahmin). |
| Görüntü ve sahne | Netlik (Laplacian varyansı), parlaklık, aşırı pozlama, hareket, durgunluk, kadraj güvenliği, PySceneDetect sahne kesmeleri. |
| İçerik | Tekrar eden ifadeler, kapanış, çağrı cümlesi (CTA), sondaki sessizlik. |
| Yorum | Sağlayıcıdan gelen hikâye akışı, kanca uyumu ve kapanış yorumu; ölçülen puanı değiştirmez. |

Her sorun için `start`–`end` saniye aralığı, `what`, `why`, `how_to_fix`, `evidence` ve önem derecesi (`critical` / `high` / `medium` / `low`) üretilir.

## API anahtarları ve sağlayıcılar

- Kullanıcı kendi OpenAI, Anthropic veya Google API anahtarını arayüzdeki **AI anahtarı** penceresine girer.
- Model adları koda gömülü değildir; anahtar girilince sağlayıcının model listesi canlı olarak API'den çekilir.
- Anahtar yalnızca tarayıcının o sekmesinin `sessionStorage` alanında tutulur. İsteklerde `X-Provider-Key` başlığıyla taşınır; arka uç anahtarı diske yazmaz, veritabanına kaydetmez ve loglamaz. Hata gövdelerindeki anahtar da maskelenir.
- OpenAI ve Anthropic'e örnek kareler + metin gönderilir. Google'a video 13 MB sınırının altındaysa doğrudan video, ayrıca kareler + metin gönderilir; model videoyu reddederse karelerle devam edilir.
- Konuşmayı yazıya dökme işi her zaman yerel faster-whisper ile yapılır; ses dosyası yapay zekâ sağlayıcısına gönderilmez.
- Anahtar girilmezse veya sağlayıcı hata verirse ölçüm raporu yine de çıkar; yapay zekâ bölümünde hata açıkça yazılır ve tekrar denenebilir.

Anahtar girmeden de tüm ölçümleri ve örnek senaryoları kullanabilirsin.

## Ölçümlerin sınırları

- **İlgi puanı ve izlenme oranı tahmindir.** Gerçek izleyici telemetrisi değildir; ölçümlerden türetilmiş bir puandır. Bu uyarı arayüzde, raporda ve API yanıtındaki notlarda yer alır.
- Ölçülemeyen bir değer uydurulmaz; ilgili alan `null` ve açıklama **"tespit edilemedi"** olur. Örneğin ses akışı yoksa ses ölçümleri, konuşma yoksa altyazı gecikmesi hesaplanmaz.
- Altyazı gecikmesi milisaniye cinsinden hesaplanır; ancak OCR saniyede belirli sayıda kare örnekler. Varsayılan 2 fps'te zamanlama çözünürlüğü 500 ms'dir ve yanıtta `resolution_ms` olarak belirtilir. Daha ince çözünürlük için `.env` içinde `OCR_SAMPLE_FPS` artırılabilir (daha yavaş analiz).
- Müzik dengesi kaynak ayrıştırma değildir: konuşma aralarındaki artık enerji fon/müzik yatağı kabul edilir.
- Görüntü eşikleri (netlik, karanlık, aşırı pozlama, kadraj) sezgiseldir. Yüz bulunamazsa özne konumu gradyan merkezinden tahmin edilir.
- PySceneDetect kurulu değilse sahne kesmeleri kare farkı sıçramalarından tahmin edilir ve bu durum raporda belirtilir. Docker imajında PySceneDetect, faster-whisper ve PaddleOCR kuruludur.
- Yapay zekâ yorumu ölçüm değildir; raporda ayrı işaretlenir ve genel puana dahil edilmez.

## Ayarlar

`.env.example` dosyasını `.env` olarak kopyalayıp düzenleyebilirsin. API anahtarı bu dosyaya yazılmaz.

| Değişken | Varsayılan | Açıklama |
| --- | --- | --- |
| `MAX_UPLOAD_MB` | `250` | Arka uçta en büyük video dosyası (MB). Ön yüz istemcisi 250 MB üzerini yüklemeden engeller. |
| `MAX_WORKERS` | `2` | Aynı anda işlenecek analiz sayısı. |
| `JOB_TTL_SECONDS` | `3600` | Tamamlanan işlerin ve geçici dosyaların saklanma süresi. |
| `WHISPER_MODEL` | `small` | faster-whisper modeli (`tiny`, `base`, `small`, `medium`, ...). |
| `WHISPER_DEVICE` | `cpu` | `cpu`, `cuda` veya `auto`. |
| `WHISPER_COMPUTE_TYPE` | `int8` | CPU için `int8`; GPU için `float16` uygun olabilir. |
| `WHISPER_LANGUAGE` | boş | Boşsa dil otomatik algılanır; Türkçe için `tr`. |
| `OCR_LANG` | `latin` | PaddleOCR dil kodu. |
| `OCR_SAMPLE_FPS` | `2.0` | Saniyede OCR örneklenen kare sayısı. |
| `OCR_MAX_FRAMES` | `180` | OCR için en fazla kare sayısı. |
| `AI_TIMEOUT_SECONDS` | `120` | Yapay zekâ isteği zaman aşımı. |
| `AI_MAX_FRAMES` | `12` | Sağlayıcıya gönderilen en fazla örnek kare. |
| `GOOGLE_VIDEO_MAX_MB` | `13` | Google'a doğrudan video gönderme sınırı (MB). |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Virgülle ayrılmış izinli kaynaklar. |

## API özeti

| Yöntem | Adres | Açıklama |
| --- | --- | --- |
| `GET` | `/health` | Sağlık durumu ve hangi ölçüm modüllerinin kullanılabilir olduğu. |
| `GET` | `/api/providers` | Desteklenen sağlayıcılar ve girdi özetleri. |
| `GET` | `/api/providers/{provider}/models` | Canlı model listesi. `X-Provider-Key` başlığı gerekir. |
| `POST` | `/api/analyses` | `multipart/form-data`: `video` (zorunlu), `threshold` (30–60), isteğe bağlı `provider`, `model` ve `X-Provider-Key`. `202` ile iş kaydı döner. |
| `GET` | `/api/analyses/{job_id}` | İş durumu, aşama ilerlemesi ve tamamlanınca rapor. |
| `POST` | `/api/analyses/{job_id}/commentary` | Tamamlanmış analize yapay zekâ yorumu ekler/yeniler. Gövde: `{"provider": "...", "model": "..."}`, başlık: `X-Provider-Key`. |

Hatalar her zaman anlaşılır Türkçe bir zarf döner:

```json
{
  "error": {
    "code": "file_too_large",
    "title": "Dosya çok büyük",
    "message": "Video izin verilen 250 MB sınırını aşıyor.",
    "hint": "Videoyu kısaltıp veya sıkıştırıp tekrar yükle."
  }
}
```

İşler bellek içinde tutulur; sunucu yeniden başlarsa yarım kalan işler kaybolur ve geçici klasörler temizlenir.

## Geliştirme

Docker olmadan çalıştırmak için:

```bash
# Arka uç (Python 3.11 veya 3.12 önerilir; FFmpeg/FFprobe kurulu olmalı)
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Ön yüz (başka bir terminalde; Node 20.9+)
cd frontend
npm ci
BACKEND_URL=http://localhost:8000 npm run dev
```

Hızlı ön yüz geliştirmesi için ağır makine öğrenmesi paketlerini kurmadan yalnızca temel paketlerle de arka uç açılabilir: `pip install fastapi uvicorn python-multipart httpx pydantic numpy`. Bu durumda Whisper, OCR ve PySceneDetect bulunamazsa analiz çökmez; ilgili ölçümler "tespit edilemedi" olarak raporlanır.

### Testler

```bash
cd backend
.venv/bin/python -m pytest

cd ../frontend
npm test
npm run typecheck
npm run build
```

Arka uç testleri sahte HTTP taşıyıcıları ve elle kurulmuş ölçüm sonuçlarıyla çalışır; gerçek API anahtarı veya internet gerekmez. Ön yüz testleri sahte veriyle izleyici makinesini, karakteri, zaman çizelgesini, ayar penceresini ve raporu doğrular.

## Proje yapısı

```text
short-analiz/
├─ docker-compose.yml
├─ .env.example
├─ backend/
│  ├─ Dockerfile
│  ├─ requirements.txt
│  ├─ app/
│  │  ├─ main.py            # FastAPI uç noktaları, hata zarfları
│  │  ├─ jobs.py            # İş kuyruğu, aşamalar, TTL temizliği
│  │  ├─ schemas.py         # Ön yüzle aynı API sözleşmesi
│  │  ├─ pipeline/          # medya, ses, transkript, OCR, sahne, görüntü, sentez
│  │  └─ providers/         # ortak sağlayıcı arayüzü + OpenAI/Anthropic/Google
│  └─ tests/
├─ android/                # WebView tabanlı APK kabuğu (Kotlin, Gradle)
└─ frontend/
   ├─ Dockerfile
   ├─ app/                  # sayfa, düzen, /api proxy rotası
   ├─ components/           # izleyici karakteri, telefon sahnesi, zaman çizelgesi, rapor
   ├─ lib/                  # ilgi kuralları, izleyici makinesi, demo verisi, API istemcisi
   ├─ public/demo.mp4       # örnek senaryo videosu
   └─ scripts/              # örnek videoyu yeniden üretme betiği
```

## Sorun giderme

- **"Arka uç servisine bağlanılamadı"** — `docker compose ps` ile servislerin ayakta olduğunu kontrol et. Ön yüz `/api/*` isteklerini `BACKEND_URL` adresine aktarır; Compose bunu `http://backend:8000` yapar.
- **İlk analiz çok yavaş** — Modeller indiriliyor olabilir. Terminalde `docker compose logs -f backend` ilerlemeyi gösterir. Daha küçük model için `.env` içinde `WHISPER_MODEL=tiny` kullan.
- **Bellek yetersiz** — `WHISPER_MODEL=base` veya `tiny` seç ve `MAX_WORKERS=1` yap.
- **"Video okunamadı"** — Dosya bozuk olabilir veya FFprobe geçerli bir video akışı bulamadı. Başka bir MP4/MOV/WEBM dene.
- **Yapay zekâ yorumu gelmedi** — Sağlayıcı anahtarını, model listesini ve kotayı kontrol et; arayüzdeki hata mesajı ve öneri nedenini belirtir. Ölçüm raporu her durumda korunur.
- **Sağlık kontrolünde modüller `false` görünüyor** — Docker imajı yeniden derlenmemiş olabilir: `docker compose build --no-cache backend`.
