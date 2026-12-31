"""FFprobe / FFmpeg sarmalayıcıları.

Tüm medya çözme işleri (kare örnekleme, ses çözme, altyazı karesi çıkarma)
FFmpeg alt süreci üzerinden yapılır. OpenCV yalnızca isteğe bağlı yüz tespiti
için kullanılır; temel görüntü ölçümleri numpy ile hesaplanır.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Iterator, Optional

import numpy as np

from ..config import Settings
from ..errors import ShortAnalizError, get_error
from ..schemas import VideoMeta


class MediaToolError(RuntimeError):
    """FFmpeg/FFprobe çağrısı başarısız olduğunda fırlatılır."""


def run_command(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise MediaToolError(
            f"'{args[0]}' bulunamadı. FFmpeg kurulu değil veya PATH'te yok."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaToolError(
            f"'{Path(args[0]).name}' işlemi {int(timeout)} saniyede tamamlanmadı."
        ) from exc


def _parse_rate(raw: object) -> Optional[float]:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text in {"0/0", "N/A"}:
        return None
    try:
        if "/" in text:
            value = float(Fraction(text))
        else:
            value = float(text)
    except (ValueError, ZeroDivisionError):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return value


def _to_float(raw: object) -> Optional[float]:
    try:
        value = float(str(raw))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _rotation_of(stream: dict) -> int:
    for side in stream.get("side_data_list") or []:
        rot = _to_float(side.get("rotation"))
        if rot is not None:
            return int(round(rot))
    tags = stream.get("tags") or {}
    rot = _to_float(tags.get("rotate"))
    return int(round(rot)) if rot is not None else 0


def probe_video(path: Path, settings: Settings) -> VideoMeta:
    """FFprobe ile video meta verisini çıkarır; geçerli video akışı yoksa hata verir."""
    result = run_command(
        [
            settings.ffprobe_bin,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        timeout=60,
    )
    if result.returncode != 0:
        raise get_error("invalid_video")
    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise get_error("invalid_video") from exc

    streams = payload.get("streams") or []
    fmt = payload.get("format") or {}
    video_stream = next(
        (
            stream
            for stream in streams
            if stream.get("codec_type") == "video"
            and (stream.get("disposition") or {}).get("attached_pic", 0) != 1
        ),
        None,
    )
    if video_stream is None:
        raise get_error("invalid_video")

    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)
    rotation = _rotation_of(video_stream)
    if abs(rotation) % 180 == 90:
        width, height = height, width
    if width <= 0 or height <= 0:
        raise get_error("invalid_video")

    duration = _to_float(fmt.get("duration")) or _to_float(video_stream.get("duration"))
    if duration is None or duration <= 0:
        raise get_error("invalid_video")

    audio_stream = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    fps = _parse_rate(video_stream.get("avg_frame_rate")) or _parse_rate(
        video_stream.get("r_frame_rate")
    )
    size_bytes = int(_to_float(fmt.get("size")) or path.stat().st_size)
    bitrate = _to_float(fmt.get("bit_rate"))
    if bitrate is None and duration > 0:
        bitrate = size_bytes * 8 / duration

    return VideoMeta(
        duration=round(duration, 3),
        width=width,
        height=height,
        fps=round(fps, 3) if fps else None,
        aspect_ratio=round(width / height, 4) if height else None,
        is_vertical=height > width,
        has_audio=audio_stream is not None,
        video_codec=video_stream.get("codec_name"),
        audio_codec=audio_stream.get("codec_name") if audio_stream else None,
        size_bytes=size_bytes,
        bitrate_kbps=round(bitrate / 1000, 1) if bitrate else None,
    )


def extract_audio_wav(src: Path, dest: Path, settings: Settings) -> None:
    """Konuşma tanıma için 16 kHz mono PCM WAV çıkarır."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    result = run_command(
        [
            settings.ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(dest),
        ],
        timeout=settings.ffmpeg_timeout_seconds,
    )
    if result.returncode != 0 or not dest.exists() or dest.stat().st_size < 44:
        raise MediaToolError(
            "Ses parçası ayrılamadı: "
            + (result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "bilinmeyen FFmpeg hatası")
        )


def decode_audio_pcm(src: Path, settings: Settings, sample_rate: int = 16000) -> np.ndarray:
    """Ses akışını float32 mono PCM dizisine çözer ([-1, 1] aralığı)."""
    proc = subprocess.Popen(
        [
            settings.ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "pipe:1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = proc.communicate(timeout=settings.ffmpeg_timeout_seconds)
    if proc.returncode != 0:
        detail = stderr.decode("utf-8", "ignore").strip().splitlines()
        raise MediaToolError("Ses çözülemedi: " + (detail[-1] if detail else "FFmpeg hatası"))
    if not stdout:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(stdout, dtype=np.int16).astype(np.float32) / 32768.0


@dataclass
class SampledFrame:
    time: float
    rgb: np.ndarray  # (H, W, 3) uint8


def _even(value: int) -> int:
    return max(2, value - (value % 2))


def _scaled_height(src_w: int, src_h: int, target_w: int) -> int:
    return _even(int(round(src_h * target_w / src_w)))


def effective_sample_fps(base_fps: float, duration: float, max_frames: int) -> float:
    """Kare sayısını sınırlamak için örnekleme hızını gerekiyorsa düşürür."""
    if duration <= 0:
        return base_fps
    needed = base_fps
    if (duration + 1.0) * needed > max_frames:
        needed = max(0.5, max_frames / duration)
    return round(needed, 3)


def iter_sampled_frames(
    src: Path,
    video: VideoMeta,
    *,
    fps: float,
    max_frames: int,
    target_width: int,
    settings: Settings,
) -> Iterator[SampledFrame]:
    """FFmpeg çıktısını RGB kareler olarak akıtır; bellekte tüm videoyu tutmaz."""
    out_w = _even(min(target_width, max(16, video.width)))
    out_h = _scaled_height(video.width, video.height, out_w)
    frame_bytes = out_w * out_h * 3
    proc = subprocess.Popen(
        [
            settings.ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(src),
            "-an",
            "-vf",
            f"fps={fps:g},scale={out_w}:{out_h}",
            "-frames:v",
            str(max_frames),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "pipe:1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdout is not None
    index = 0
    try:
        while index < max_frames:
            chunk = proc.stdout.read(frame_bytes)
            if len(chunk) < frame_bytes:
                break
            rgb = np.frombuffer(chunk, dtype=np.uint8).reshape(out_h, out_w, 3)
            yield SampledFrame(time=round(index / fps, 4), rgb=rgb)
            index += 1
    finally:
        try:
            proc.stdout.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        if proc.stderr is not None:
            try:
                proc.stderr.close()
            except Exception:
                pass


@dataclass
class OcrFrameFile:
    time: float
    path: Path
    width: int
    height: int


def extract_ocr_frames(
    src: Path,
    video: VideoMeta,
    workdir: Path,
    *,
    fps: float,
    max_frames: int,
    target_width: int,
    settings: Settings,
) -> list[OcrFrameFile]:
    """PaddleOCR'a verilecek JPEG karelerini diske çıkarır."""
    out_dir = workdir / "ocr_frames"
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_w = _even(min(target_width, max(16, video.width)))
    out_h = _scaled_height(video.width, video.height, out_w)
    result = run_command(
        [
            settings.ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-i",
            str(src),
            "-an",
            "-vf",
            f"fps={fps:g},scale={out_w}:{out_h}",
            "-frames:v",
            str(max_frames),
            "-q:v",
            "3",
            str(out_dir / "f_%05d.jpg"),
        ],
        timeout=settings.ffmpeg_timeout_seconds,
    )
    if result.returncode != 0:
        raise MediaToolError(
            "OCR kareleri çıkarılamadı: "
            + (result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "FFmpeg hatası")
        )
    files = sorted(out_dir.glob("f_*.jpg"))
    frames: list[OcrFrameFile] = []
    for index, path in enumerate(files[:max_frames]):
        frames.append(OcrFrameFile(time=round(index / fps, 4), path=path, width=out_w, height=out_h))
    return frames


def make_temp_dir(prefix: str = "short-analiz-") -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))
