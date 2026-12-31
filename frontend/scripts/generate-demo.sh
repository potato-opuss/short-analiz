#!/usr/bin/env bash
# 22 saniyelik 1080x1920 örnek video üretir: frontend/public/demo.mp4
# İçerik, lib/demo.ts içindeki "kahve" örnek senaryosuyla aynıdır:
# 7 sahne, altyazılar ve konuşma dökümüyle uyumlu zaman aralıkları.
# Kullanım: bash scripts/generate-demo.sh [font-dosyası]
# Gereksinim: ffmpeg (drawtext, gradients, aac).
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p public

FONT="${1:-}"
if [ -z "$FONT" ]; then
  for candidate in \
    /system/fonts/DroidSans.ttf \
    /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf \
    /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf \
    /usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf \
    /usr/share/fonts/truetype/noto/NotoSans-Bold.ttf; do
    if [ -f "$candidate" ]; then FONT="$candidate"; break; fi
  done
fi
if [ -z "$FONT" ] || [ ! -f "$FONT" ]; then
  echo "Uygun bir TTF yazı tipi bulunamadı. Kullanım: $0 /yol/font.ttf" >&2
  exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Başlıklar (iki satır olabilir)
cat > "$TMP/h1.txt" <<'EOF'
ACILIK
nereden gelir?
EOF
cat > "$TMP/h2.txt" <<'EOF'
YANLIŞ
SICAKLIK
EOF
cat > "$TMP/h3.txt" <<'EOF'
96°C
çekirdek yanıyor
EOF
cat > "$TMP/h4.txt" <<'EOF'
92°C
ne oluyor?
EOF
cat > "$TMP/h5.txt" <<'EOF'
TATLILIK
acılık kayboluyor
EOF
cat > "$TMP/h6.txt" <<'EOF'
SABIR
bir dakika bekle
EOF
cat > "$TMP/h7.txt" <<'EOF'
KAYDET
yarın dene
EOF

# Altyazılar (demo.ts OCR satırlarıyla aynı içerik)
cat > "$TMP/c1.txt" <<'EOF'
Kahvenin acı olmasının tek sebebi
pahalı çekirdekler değil
EOF
cat > "$TMP/c2.txt" <<'EOF'
Yanlış sıcaklıkla demliyorsun
EOF
cat > "$TMP/c3.txt" <<'EOF'
Su 96 dereceye geldiğinde
çekirdeği yakmaya başlıyorsun
EOF
cat > "$TMP/c4.txt" <<'EOF'
92 dereceye düştüğünde
ne oluyor biliyor musun?
EOF
cat > "$TMP/c5.txt" <<'EOF'
Acılık kayboluyor,
tatlılık ortaya çıkıyor
EOF
cat > "$TMP/c6.txt" <<'EOF'
Şimdi bir dakika bekle.
Sabırlı olan kazanıyor.
EOF
cat > "$TMP/c7.txt" <<'EOF'
Üçüncü adımda sonucu göreceksin.
Kaydet, yarın dene.
EOF

printf 'short analiz · örnek video' > "$TMP/brand.txt"

HEADLINE="fontfile=${FONT}:fontsize=118:fontcolor=white:line_spacing=10:x=(w-text_w)/2:y=(h-text_h)/2-360:shadowcolor=black@0.4:shadowx=0:shadowy=10:alpha='if(lt(t,0.35),t/0.35,1)'"
CAPTION="fontfile=${FONT}:fontsize=56:fontcolor=white:line_spacing=16:x=(w-text_w)/2:y=1390:box=1:boxcolor=black@0.42:boxborderw=24:alpha='if(lt(t,0.25),t/0.25,1)'"
BRAND="fontfile=${FONT}:fontsize=30:fontcolor=white@0.62:x=(w-text_w)/2:y=300"

D=":d=0"
ffmpeg -y -hide_banner -loglevel error \
  -filter_complex "
    gradients=s=1080x1920:c0=0x1a0d08:c1=0x7a451f:c2=0xd18a4a:c3=0x140b08:nb_colors=4:x0=820:y0=300:x1=180:y1=1600:duration=3.4:speed=0.02:rate=30[g1];
    [g1]drawtext=${HEADLINE}:textfile=${TMP}/h1.txt,drawtext=${CAPTION}:textfile=${TMP}/c1.txt,drawtext=${BRAND}:textfile=${TMP}/brand.txt,format=yuv420p[v1];

    gradients=s=1080x1920:c0=0x1c0a09:c1=0x8a2f1c:c2=0x3e1a12:c3=0x0f0706:nb_colors=4:x0=200:y0=1600:x1=900:y1=360:duration=3.0:speed=0.02:rate=30[g2];
    [g2]drawtext=${HEADLINE}:textfile=${TMP}/h2.txt,drawtext=${CAPTION}:textfile=${TMP}/c2.txt,drawtext=${BRAND}:textfile=${TMP}/brand.txt,format=yuv420p[v2];

    gradients=s=1080x1920:c0=0x2a0e06:c1=0xff8a3d:c2=0x5a1e0d:c3=0x100806:nb_colors=4:x0=860:y0=280:x1=200:y1=1650:duration=3.5:speed=0.012:rate=30[g3];
    [g3]drawtext=${HEADLINE}:textfile=${TMP}/h3.txt,drawtext=${CAPTION}:textfile=${TMP}/c3.txt,drawtext=${BRAND}:textfile=${TMP}/brand.txt,format=yuv420p[v3];

    gradients=s=1080x1920:c0=0x071317:c1=0x136c7c:c2=0x0d3947:c3=0x080d12:nb_colors=4:x0=220:y0=320:x1=880:y1=1620:duration=3.3:speed=0.02:rate=30[g4];
    [g4]drawtext=${HEADLINE}:textfile=${TMP}/h4.txt,drawtext=${CAPTION}:textfile=${TMP}/c4.txt,drawtext=${BRAND}:textfile=${TMP}/brand.txt,format=yuv420p[v4];

    gradients=s=1080x1920:c0=0x2a1a08:c1=0xf5b942:c2=0xb06a2c:c3=0x140d08:nb_colors=4:x0=140:y0=1500:x1=920:y1=320:duration=3.0:speed=0.022:rate=30[g5];
    [g5]drawtext=${HEADLINE}:textfile=${TMP}/h5.txt,drawtext=${CAPTION}:textfile=${TMP}/c5.txt,drawtext=${BRAND}:textfile=${TMP}/brand.txt,format=yuv420p[v5];

    gradients=s=1080x1920:c0=0x171019:c1=0x6b4a5a:c2=0x2a1a2a:c3=0x0c090d:nb_colors=4:x0=760:y0=320:x1=260:y1=1600:duration=2.5:speed=0.02:rate=30[g6];
    [g6]drawtext=${HEADLINE}:textfile=${TMP}/h6.txt,drawtext=${CAPTION}:textfile=${TMP}/c6.txt,drawtext=${BRAND}:textfile=${TMP}/brand.txt,format=yuv420p[v6];

    gradients=s=1080x1920:c0=0x1c1005:c1=0xe0a23a:c2=0x7a4a1a:c3=0x100b06:nb_colors=4:x0=860:y0=300:x1=180:y1=1650:duration=3.3:speed=0.022:rate=30[g7];
    [g7]drawtext=${HEADLINE}:textfile=${TMP}/h7.txt,drawtext=${CAPTION}:textfile=${TMP}/c7.txt,drawtext=${BRAND}:textfile=${TMP}/brand.txt,format=yuv420p[v7];

    [v1][v2][v3][v4][v5][v6][v7]concat=n=7:v=1:a=0[vout];
    aevalsrc='0.05*sin(2*PI*220*t)+0.04*sin(2*PI*277.18*t)+0.035*sin(2*PI*329.63*t)*(0.55+0.45*sin(2*PI*0.25*t))+0.028*sin(2*PI*164.81*t)':s=44100:d=22,afade=t=in:st=0:d=1.0,afade=t=out:st=20.4:d=1.6[aout]
  " \
  -map "[vout]" -map "[aout]" \
  -c:v libx264 -preset veryfast -crf 24 -pix_fmt yuv420p -profile:v high -movflags +faststart \
  -c:a aac -b:a 128k -ar 44100 -ac 2 -shortest \
  -metadata title="short analiz — kahve örneği" \
  public/demo.mp4

ffprobe -v error -select_streams v:0 -show_entries stream=width,height,duration,r_frame_rate -of default=nw=1 public/demo.mp4
ls -lh public/demo.mp4
