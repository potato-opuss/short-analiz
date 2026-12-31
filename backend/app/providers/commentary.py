"""Yapay zekâ yorumunu analiz sonucuna birleştirme ve hata durumları."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from ..errors import ERRORS
from ..schemas import (
    AiCommentary,
    AnalysisResult,
    Issue,
    PriorityFix,
)
from ..pipeline.synthesize import (
    SEVERITY_LABEL,
    SEVERITY_RANK,
    build_priority_fixes,
)
from .evidence import ParsedCommentary

AI_ERROR_NOTE_PREFIX = "Yapay zekâ yorumu alınamadı:"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _strip_error_notes(notes: list[str]) -> list[str]:
    return [note for note in notes if not note.startswith(AI_ERROR_NOTE_PREFIX)]


def _measurement_fixes(result: AnalysisResult) -> list[PriorityFix]:
    measurement_issues = [issue for issue in result.issues if issue.source == "measurement"]
    return build_priority_fixes(measurement_issues)


def _remove_ai_items(result: AnalysisResult) -> None:
    """Önceki AI sorunlarını kaldırır ve ölçüm kaynaklı düzeltmeleri geri getirir."""
    result.issues = [issue for issue in result.issues if issue.source != "ai"]
    result.priority_fixes = _measurement_fixes(result)


def apply_commentary(
    result: AnalysisResult,
    *,
    provider: Optional[str],
    model: Optional[str],
    parsed: ParsedCommentary,
    input_mode: str,
    latency_ms: float,
    fallback_note: Optional[str],
) -> AnalysisResult:
    """AI yorumunu, AI sorunlarını ve varsa AI önceliklendirmesini sonuca işler."""
    duration = max(0.5, float(result.duration))
    _remove_ai_items(result)
    measurement_issues = [issue for issue in result.issues if issue.source == "measurement"]

    ai_issues: list[Issue] = []
    title_to_id: dict[str, str] = {}
    severity_counter = 0
    for index, item in enumerate(parsed.issues, start=1):
        severity = item.severity
        if severity == "critical":
            # AI'nın ölçülmemiş bir konuyu "kritik" ilan etmesini sınırla.
            severity = "high"
        if severity == "high":
            severity_counter += 1
            if severity_counter > 2:
                severity = "medium"
        start = max(0.0, min(duration - 0.01, item.start))
        end = max(start + 0.01, min(duration, item.end))
        issue = Issue(
            id=f"ai-{index}",
            category="ai",
            title=item.title,
            start=round(start, 2),
            end=round(end, 2),
            severity=severity,
            severity_label=SEVERITY_LABEL[severity],
            what=item.what,
            why=item.why,
            how_to_fix=item.how_to_fix,
            evidence=(
                "Yapay zekâ yorumu (ölçüm değil): sağlayıcının örnek kareler ve ölçüm özeti "
                "üzerinden değerlendirmesi."
            ),
            source="ai",
        )
        ai_issues.append(issue)
        key = item.title.strip().lower()
        if key and key not in title_to_id:
            title_to_id[key] = issue.id

    merged_issues = sorted(
        measurement_issues + ai_issues,
        key=lambda issue: (issue.start, SEVERITY_RANK[issue.severity], 0 if issue.source == "measurement" else 1),
    )
    result.issues = merged_issues
    valid_ids = {issue.id for issue in merged_issues}
    by_id = {issue.id: issue for issue in merged_issues}

    ai_fixes: list[PriorityFix] = []
    for candidate in parsed.priority_fixes:
        linked: list[str] = []
        for raw_id in candidate.issue_ids:
            if raw_id in valid_ids and raw_id not in linked:
                linked.append(raw_id)
            else:
                mapped = title_to_id.get(raw_id.strip().lower())
                if mapped and mapped not in linked:
                    linked.append(mapped)
        if not linked and candidate.start is not None:
            # Zaman aralığı verilmişse o aralığa denk gelen ilk soruna bağla.
            overlap_issue = next(
                (
                    issue
                    for issue in merged_issues
                    if issue.start <= (candidate.end if candidate.end is not None else candidate.start + 1.0)
                    and issue.end >= candidate.start
                ),
                None,
            )
            if overlap_issue is not None:
                linked = [overlap_issue.id]
        if not linked:
            continue
        linked_issues = [by_id[issue_id] for issue_id in linked]
        start = candidate.start if candidate.start is not None else min(i.start for i in linked_issues)
        end = candidate.end if candidate.end is not None else max(i.end for i in linked_issues)
        start = max(0.0, min(duration, start))
        end = max(start, min(duration, end))
        ai_fixes.append(
            PriorityFix(
                rank=len(ai_fixes) + 1,
                title=candidate.title,
                detail=candidate.detail,
                issue_ids=linked[:6],
                start=round(start, 2),
                end=round(end, 2),
                source="ai",
            )
        )
        if len(ai_fixes) >= 5:
            break

    result.priority_fixes = ai_fixes if ai_fixes else build_priority_fixes(measurement_issues)

    notes = _strip_error_notes(list(result.notes or []))
    if fallback_note:
        note = f"Yapay zekâ girdisi: {fallback_note}"
        if note not in notes:
            notes.append(note)
    result.notes = notes

    result.ai = AiCommentary(
        status="ok",
        provider=provider,
        model=model,
        input_mode=input_mode,
        summary=parsed.summary,
        strengths=parsed.strengths,
        caveats=parsed.caveats,
        detail=None,
        generated_at=_now_iso(),
        latency_ms=round(latency_ms, 1),
        fallback_note=fallback_note,
    )
    return result


def apply_commentary_error(
    result: AnalysisResult,
    *,
    provider: Optional[str],
    model: Optional[str],
    error_code: str,
    detail: Optional[str] = None,
    latency_ms: Optional[float] = None,
) -> AnalysisResult:
    """Başarısız AI isteğini sonuca işler; ölçüm tabanlı rapor korunur."""
    _remove_ai_items(result)
    error = ERRORS.get(error_code, ERRORS["ai_provider_error"])[1]
    message = detail or error.message
    result.ai = AiCommentary(
        status="error",
        provider=provider,
        model=model,
        input_mode=None,
        summary="",
        strengths=[],
        caveats=[],
        detail=message,
        generated_at=_now_iso(),
        latency_ms=round(latency_ms, 1) if latency_ms is not None else None,
        fallback_note=None,
    )
    notes = _strip_error_notes(list(result.notes or []))
    notes.append(f"{AI_ERROR_NOTE_PREFIX} {error.title} ({error_code}).")
    result.notes = notes
    return result


def mark_commentary_skipped(
    result: AnalysisResult,
    *,
    provider: Optional[str],
    model: Optional[str],
    detail: str,
) -> AnalysisResult:
    _remove_ai_items(result)
    result.ai = AiCommentary(
        status="skipped",
        provider=provider,
        model=model,
        input_mode=None,
        summary="",
        strengths=[],
        caveats=[],
        detail=detail,
    )
    return result
