FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# FFmpeg/FFprobe + OpenCV/PaddlePaddle için çalışma zamanı kütüphaneleri.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        ca-certificates \
        libgomp1 \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
        libxrender1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home --uid 10001 --shell /bin/false appuser \
    && mkdir -p /app/data \
        /home/appuser/.cache/whisper \
        /home/appuser/.paddlex \
    && chown -R appuser:appuser /app /home/appuser

COPY --chown=appuser:appuser app ./app

USER appuser

ENV DATA_DIR=/app/data \
    WHISPER_CACHE_DIR=/home/appuser/.cache/whisper \
    PADDLE_PDX_CACHE_HOME=/home/appuser/.paddlex

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
