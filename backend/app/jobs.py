"""Bellek içi analiz işleri, aşama ilerlemesi ve arka plan işçi Havuzu."""

from __future__ import annotations

import logging
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Union

from .config import Settings
from .errors import ShortAnalizError, get_error
from .pipeline.orchestrator import run_pipeline
from .schemas import (
    AnalysisJob,
    AnalysisResult,
    ApiError,
    StageInfo,
    StageStatus,
)

logger = logging.getLogger(__name__)

# Frontend'deki PIPELINE_STAGES ile aynı kimlik, sıra ve etiketler.
STAGE_DEFS: list[tuple[str, str, float]] = [
    ("probe", "Video bilgisi okunuyor (FFprobe)", 4.0),
    ("audio_extract", "Ses parçası ayrılıyor (FFmpeg)", 4.0),
    ("transcribe", "Konuşma yazıya dökülüyor (faster-whisper)", 20.0),
    ("scene", "Sahne kesmeleri bulunuyor (PySceneDetect)", 14.0),
    ("ocr", "Ekrandaki yazılar okunuyor (PaddleOCR)", 16.0),
    ("audio_metrics", "Ses, sessizlik ve konuşma hızı ölçülüyor", 8.0),
    ("subtitle_metrics", "Altyazı gecikmesi, hızı ve yazımı ölçülüyor", 6.0),
    ("synthesize", "Görüntü, kanca ve ilgi eğrisi hesaplanıyor", 12.0),
    ("ai", "Yapay zeka yorumu hazırlanıyor", 14.0),
    ("finalize", "Rapor ve öncelikli düzeltmeler tamamlanıyor", 2.0),
]
_STAGE_WEIGHTS = {stage_id: weight for stage_id, _label, weight in STAGE_DEFS}
_TERMINAL_STATUSES = {"done", "skipped", "warning", "error"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _compute_progress(stages: list[StageInfo]) -> float:
    total = sum(_STAGE_WEIGHTS.values()) or 1.0
    earned = 0.0
    for stage in stages:
        weight = _STAGE_WEIGHTS.get(stage.id, 1.0)
        if stage.status in _TERMINAL_STATUSES:
            earned += weight
        elif stage.status == "running":
            fraction = 0.5
            if stage.progress is not None:
                fraction = max(0.05, min(0.95, stage.progress / 100.0 * 0.5 + 0.25))
            earned += weight * fraction
    return round(max(0.0, min(100.0, earned / total * 100.0)), 1)


class JobRecord:
    """Tek bir analizin iş parçacığı güvenli kaydı. API anahtarı burada tutulmaz."""

    def __init__(
        self,
        *,
        job_id: str,
        workdir: Path,
        video_path: Path,
        provider: Optional[str],
        model: Optional[str],
        threshold: int,
        created_at: str,
    ):
        self.id = job_id
        self.workdir = workdir
        self.video_path = video_path
        self.provider = provider
        self.model = model
        self.threshold = threshold
        self.created_at = created_at
        self.created_ts = time.time()
        self.finished_ts: Optional[float] = None
        self.lock = threading.RLock()
        self.ai_lock = threading.Lock()
        self.result: Optional[AnalysisResult] = None
        self.job = AnalysisJob(
            id=job_id,
            status="queued",
            progress=0.0,
            stages=[
                StageInfo(id=stage_id, label=label, status="pending")
                for stage_id, label, _weight in STAGE_DEFS
            ],
            result=None,
            error=None,
            created_at=created_at,
            finished_at=None,
        )

    # ---- aşama ve durum güncellemeleri ----

    def set_stage(
        self,
        stage_id: str,
        status: StageStatus,
        *,
        detail: Optional[str] = None,
        progress: Optional[float] = None,
    ) -> None:
        with self.lock:
            for stage in self.job.stages:
                if stage.id == stage_id:
                    stage.status = status
                    stage.detail = detail
                    stage.progress = progress if status == "running" else None
                    break
            if status == "running" and self.job.status == "queued":
                self.job.status = "processing"
            self.job.progress = _compute_progress(self.job.stages)

    def update_ai_stage(self, status: StageStatus, detail: Optional[str] = None) -> None:
        with self.lock:
            for stage in self.job.stages:
                if stage.id == "ai":
                    stage.status = status
                    stage.detail = detail
                    stage.progress = None
                    break

    def finish(self, result: AnalysisResult) -> None:
        with self.lock:
            self.result = result
            self.job.result = result
            self.job.status = "done"
            self.job.error = None
            self.job.progress = 100.0
            finished = _now_iso()
            self.job.finished_at = finished
            self.finished_ts = time.time()
            for stage in self.job.stages:
                if stage.id == "finalize":
                    stage.status = "done"
                    stage.detail = "Rapor hazır"
                    stage.progress = None
                elif stage.status in ("pending", "running"):
                    # Güvenlik ağı: hiçbir aşama askıda kalmasın.
                    stage.status = "skipped" if stage.status == "pending" else "warning"
                    stage.progress = None

    def fail(self, error: ApiError) -> None:
        with self.lock:
            self.job.status = "error"
            self.job.error = error
            self.job.finished_at = _now_iso()
            self.finished_ts = time.time()
            for stage in self.job.stages:
                if stage.status == "running":
                    stage.status = "error"
                    stage.detail = error.message
            self.job.progress = _compute_progress(self.job.stages)

    def set_result(self, result: AnalysisResult) -> None:
        """AI yorumu eklendikten/yenilendikten sonra sonucu kayda yazar."""
        with self.lock:
            self.result = result
            self.job.result = result
            self.job.error = None
            if self.job.status == "done":
                self.job.progress = 100.0

    def snapshot(self) -> AnalysisJob:
        with self.lock:
            return self.job.copy(deep=True)

    def to_record_dict(self) -> AnalysisResult:
        with self.lock:
            assert self.result is not None
            return self.result


class JobStore:
    """Bellek içi iş kayıtları; TTL dolunca geçici dosyaları temizler."""

    def __init__(self, settings: Settings, executor: Optional[ThreadPoolExecutor] = None):
        self.settings = settings
        self.jobs_dir = settings.jobs_dir
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._jobs: dict[str, JobRecord] = {}
        self._executor = executor or ThreadPoolExecutor(
            max_workers=max(1, settings.max_workers),
            thread_name_prefix="short-analiz",
        )
        self._owns_executor = executor is None
        self._purge_orphan_dirs()

    def _purge_orphan_dirs(self) -> None:
        """Önceki çalışmadan kalan geçici klasörleri temizler (bellek kaydı yok)."""
        try:
            for child in self.jobs_dir.iterdir():
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                elif child.is_file():
                    try:
                        child.unlink()
                    except OSError:
                        pass
        except OSError:
            pass

    def new_job_dir(self) -> tuple[str, Path]:
        job_id = uuid.uuid4().hex[:24]
        workdir = self.jobs_dir / job_id
        workdir.mkdir(parents=True, exist_ok=True)
        return job_id, workdir

    def register(
        self,
        *,
        job_id: str,
        workdir: Path,
        video_path: Path,
        provider: Optional[str],
        model: Optional[str],
        threshold: int,
    ) -> JobRecord:
        created_at = _now_iso()
        record = JobRecord(
            job_id=job_id,
            workdir=workdir,
            video_path=video_path,
            provider=provider,
            model=model,
            threshold=threshold,
            created_at=created_at,
        )
        with self._lock:
            self._cleanup_locked()
            self._jobs[job_id] = record
        return record

    def submit(self, record: JobRecord, api_key: Optional[str]) -> None:
        """Analizi işçi havuzuna teslim eder. Anahtar yalnızca bu çağrı süresince kullanılır."""
        self._executor.submit(self._run_job, record, api_key)

    def _run_job(self, record: JobRecord, api_key: Optional[str]) -> None:
        try:
            with record.lock:
                record.job.status = "processing"
            run_pipeline(record, api_key, self.settings)
        except ShortAnalizError as exc:
            record.fail(exc.error)
        except Exception as exc:  # pragma: no cover - savunmalı
            logger.error("Analiz işçisi beklenmeyen hata: %s", type(exc).__name__)
            record.fail(get_error("internal_error").error)
        finally:
            # Yerel referansı bırak (anahtar başka hiçbir yerde saklanmaz).
            api_key = None
            _ = api_key

    def get(self, job_id: str) -> JobRecord:
        with self._lock:
            self._cleanup_locked()
            record = self._jobs.get(job_id)
            if record is None:
                raise get_error("job_not_found")
            return record

    def snapshot(self, job_id: str) -> AnalysisJob:
        return self.get(job_id).snapshot()

    def remove(self, job_id: str) -> None:
        with self._lock:
            record = self._jobs.pop(job_id, None)
        if record is not None:
            shutil.rmtree(record.workdir, ignore_errors=True)

    def _cleanup_locked(self) -> None:
        ttl = max(30, int(self.settings.job_ttl_seconds))
        now = time.time()
        expired: list[str] = []
        removed: list[JobRecord] = []
        for job_id, record in list(self._jobs.items()):
            if record.job.status not in ("done", "error"):
                continue
            stamp = record.finished_ts if record.finished_ts is not None else record.created_ts
            if now - stamp < ttl:
                continue
            # AI yorumu üretiliyorsa kaydı silme.
            if not record.ai_lock.acquire(blocking=False):
                continue
            try:
                expired.append(job_id)
                removed.append(record)
            finally:
                record.ai_lock.release()
        for job_id in expired:
            self._jobs.pop(job_id, None)
        for record in removed:
            shutil.rmtree(record.workdir, ignore_errors=True)

    def cleanup_now(self) -> None:
        with self._lock:
            self._cleanup_locked()

    def shutdown(self) -> None:
        if self._owns_executor:
            self._executor.shutdown(wait=False, cancel_futures=True)
        with self._lock:
            records = list(self._jobs.values())
            self._jobs.clear()
        for record in records:
            shutil.rmtree(record.workdir, ignore_errors=True)
