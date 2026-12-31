import json
from typing import Any, Callable

import httpx
import pytest

from app.providers import get_provider
from app.providers.base import ProviderError, clean_json_text, map_http_error
from app.providers.commentary import (
    apply_commentary,
    apply_commentary_error,
    mark_commentary_skipped,
)
from app.providers.evidence import (
    build_evidence,
    parse_commentary,
)
from app.providers.service import generate_commentary
from app.pipeline.synthesize import build_priority_fixes, synthesize

from conftest import VALID_AI_JSON, ai_json, make_result


def mock_client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def base_urls(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://mock.openai.test/v1")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://mock.anthropic.test/v1")
    monkeypatch.setenv("GOOGLE_BASE_URL", "https://mock.google.test/v1beta")


# ---------------------------------------------------------------------------
# Ortak hata eşleme
# ---------------------------------------------------------------------------


def test_map_http_error_codes():
    def resp(status: int, body: Any = None) -> httpx.Response:
        request = httpx.Request("POST", "https://x.test")
        if body is None:
            return httpx.Response(status, request=request)
        return httpx.Response(status, json=body, request=request)

    assert map_http_error(resp(401)).code == "ai_provider_auth"
    assert map_http_error(resp(403)).code == "ai_provider_auth"
    assert map_http_error(resp(403, {"error": {"status": "RESOURCE_EXHAUSTED"}})).code == "ai_provider_rate_limit"
    assert map_http_error(resp(429)).code == "ai_provider_rate_limit"
    assert map_http_error(resp(404), model_endpoint=True).code == "ai_provider_model"
    assert map_http_error(resp(400, {"error": {"message": "The model `x` does not exist"}})).code == "ai_provider_model"
    assert map_http_error(resp(400, {"error": {"message": "API key not valid. Please pass a valid API key."}})).code == "ai_provider_auth"
    assert map_http_error(resp(400, {"error": {"message": "bad request"}})).code == "ai_provider_error"
    assert map_http_error(resp(500)).code == "ai_provider_error"


def test_error_body_redacts_api_key():
    request = httpx.Request("GET", "https://x.test")
    secret = "sk-test-SECRET-123456"
    response = httpx.Response(
        401,
        json={"error": {"message": f"Invalid key {secret} supplied"}},
        request=request,
    )
    err = map_http_error(response, api_key=secret)
    assert err.code == "ai_provider_auth"
    assert err.safe_detail is None
    from app.providers.base import response_error_body

    redacted = response_error_body(response, secret)
    assert secret not in redacted
    assert "[gizli]" in redacted


def test_clean_json_text_strips_fence():
    assert clean_json_text('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert clean_json_text('  {"a": 1}  ') == '{"a": 1}'


def test_provider_network_errors_mapped(settings, base_urls):
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("zaman aşımı", request=request)

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("bağlantı yok", request=request)

    provider = get_provider("openai", settings, client=mock_client(timeout))
    with pytest.raises(ProviderError) as exc:
        provider.list_models("sk-test")
    assert exc.value.code == "ai_provider_timeout"

    provider = get_provider("openai", settings, client=mock_client(unreachable))
    with pytest.raises(ProviderError) as exc:
        provider.list_models("sk-test")
    assert exc.value.code == "ai_provider_unreachable"


# ---------------------------------------------------------------------------
# OpenAI
# ---------------------------------------------------------------------------


def test_openai_list_models_sorted_by_created_and_fetched_from_api(settings, base_urls):
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            json={
                "object": "list",
                "data": [
                    {"id": "eski-model", "created": 100, "owned_by": "openai"},
                    {"id": "yeni-model", "created": 300, "owned_by": "openai"},
                    {"id": "orta-model", "created": 200, "owned_by": "acme"},
                    {"id": "", "created": 400},
                    {"bad": True},
                ],
            },
            request=request,
        )

    provider = get_provider("openai", settings, client=mock_client(handler))
    models = provider.list_models("sk-test-key")
    assert [m.id for m in models] == ["yeni-model", "orta-model", "eski-model"]
    assert models[0].label == "yeni-model"
    assert models[1].description == "Sağlayıcı: acme"
    assert captured["url"] == "https://mock.openai.test/v1/models"
    assert captured["auth"] == "Bearer sk-test-key"


def test_openai_list_models_auth_error(settings, base_urls):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Incorrect API key"}}, request=request)

    provider = get_provider("openai", settings, client=mock_client(handler))
    with pytest.raises(ProviderError) as exc:
        provider.list_models("sk-wrong")
    assert exc.value.code == "ai_provider_auth"


def test_openai_generate_sends_frames_as_data_urls(settings, base_urls):
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"role": "assistant", "content": ai_json()}}
                ]
            },
            request=request,
        )

    provider = get_provider("openai", settings, client=mock_client(handler))
    from app.providers.base import GenerationInput, InputFrame

    payload = GenerationInput(
        system="sistem",
        prompt="kullanıcı",
        frames=[InputFrame(time=0.5, data=b"\xff\xd8fake", mime="image/jpeg")],
    )
    response = provider.generate("sk-key", "seçili-model", payload)
    assert response.input_mode == "kareler + metin"
    assert json.loads(response.text)["summary"] == VALID_AI_JSON["summary"]
    body = captured["body"]
    assert body["model"] == "seçili-model"
    assert body["messages"][0]["role"] == "system"
    user_content = body["messages"][1]["content"]
    assert user_content[0]["type"] == "image_url"
    assert user_content[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert user_content[-1] == {"type": "text", "text": "kullanıcı"}
    assert captured["url"] == "https://mock.openai.test/v1/chat/completions"


def test_openai_generate_retries_without_response_format_on_400(settings, base_urls):
    seen_bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen_bodies.append(body)
        if "response_format" in body:
            return httpx.Response(400, json={"error": {"message": "response_format not supported"}}, request=request)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "```json\n" + ai_json() + "\n```"}}]},
            request=request,
        )

    provider = get_provider("openai", settings, client=mock_client(handler))
    from app.providers.base import GenerationInput

    response = provider.generate("sk-key", "model-x", GenerationInput(system="s", prompt="p"))
    assert len(seen_bodies) == 2
    assert "response_format" in seen_bodies[0]
    assert "response_format" not in seen_bodies[1]
    assert response.fallback_note is not None
    assert response.text.startswith("```json")


def test_openai_generate_rate_limit(settings, base_urls):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "Rate limit reached"}}, request=request)

    provider = get_provider("openai", settings, client=mock_client(handler))
    from app.providers.base import GenerationInput

    with pytest.raises(ProviderError) as exc:
        provider.generate("sk-key", "model-x", GenerationInput(system="s", prompt="p"))
    assert exc.value.code == "ai_provider_rate_limit"
    assert exc.value.status_code == 429


# ---------------------------------------------------------------------------
# Anthropic
# ---------------------------------------------------------------------------


def test_anthropic_generate_headers_and_image_blocks(settings, base_urls):
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"content": [{"type": "text", "text": ai_json()}]},
            request=request,
        )

    provider = get_provider("anthropic", settings, client=mock_client(handler))
    from app.providers.base import GenerationInput, InputFrame

    payload = GenerationInput(
        system="sistem",
        prompt="kullanıcı",
        frames=[InputFrame(time=1.0, data=b"jpegbytes", mime="image/jpeg")],
    )
    response = provider.generate("sk-ant-key", "seçili-model", payload)
    assert response.input_mode == "kareler + metin"
    headers = captured["headers"]
    assert headers["x-api-key"] == "sk-ant-key"
    assert headers["anthropic-version"] == "2023-06-01"
    assert captured["url"] == "https://mock.anthropic.test/v1/messages"
    body = captured["body"]
    assert body["model"] == "seçili-model"
    assert body["system"] == "sistem"
    content = body["messages"][0]["content"]
    assert content[0]["type"] == "image"
    assert content[0]["source"]["type"] == "base64"
    assert content[0]["source"]["media_type"] == "image/jpeg"
    assert content[1] == {"type": "text", "text": "kullanıcı"}


def test_anthropic_list_models_paginates(settings, base_urls):
    pages: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        after = request.url.params.get("after_id")
        pages.append(after)
        if after is None:
            return httpx.Response(
                200,
                json={
                    "data": [{"id": "m1", "display_name": "Model Bir"}],
                    "has_more": True,
                    "last_id": "m1",
                },
                request=request,
            )
        return httpx.Response(
            200,
            json={"data": [{"id": "m2", "display_name": ""}], "has_more": False},
            request=request,
        )

    provider = get_provider("anthropic", settings, client=mock_client(handler))
    models = provider.list_models("sk-ant-key")
    assert [m.id for m in models] == ["m1", "m2"]
    assert models[0].label == "Model Bir"
    assert models[1].label == "m2"
    assert pages == [None, "m1"]


def test_anthropic_generate_model_not_found(settings, base_urls):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404,
            json={"type": "error", "error": {"type": "not_found_error", "message": "model: x not found"}},
            request=request,
        )

    provider = get_provider("anthropic", settings, client=mock_client(handler))
    from app.providers.base import GenerationInput

    with pytest.raises(ProviderError) as exc:
        provider.generate("sk-ant-key", "x", GenerationInput(system="s", prompt="p"))
    assert exc.value.code == "ai_provider_model"


# ---------------------------------------------------------------------------
# Google
# ---------------------------------------------------------------------------


def test_google_list_models_filters_generate_content(settings, base_urls):
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["key"] = request.headers.get("x-goog-api-key")
        return httpx.Response(
            200,
            json={
                "models": [
                    {
                        "name": "models/gemini-x",
                        "displayName": "Gemini X",
                        "description": "açıklama",
                        "supportedGenerationMethods": ["generateContent", "countTokens"],
                    },
                    {
                        "name": "models/embedding-y",
                        "displayName": "Embedding",
                        "supportedGenerationMethods": ["embedContent"],
                    },
                ]
            },
            request=request,
        )

    provider = get_provider("google", settings, client=mock_client(handler))
    models = provider.list_models("AIza-key")
    assert [m.id for m in models] == ["gemini-x"]
    assert models[0].label == "Gemini X"
    assert captured["url"].startswith("https://mock.google.test/v1beta/models")
    assert captured["key"] == "AIza-key"


def test_google_generate_inline_video_and_frames(settings, base_urls):
    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append({"url": str(request.url), "body": json.loads(request.content)})
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": ai_json()}]}}
                ]
            },
            request=request,
        )

    provider = get_provider("google", settings, client=mock_client(handler))
    from app.providers.base import GenerationInput, InputFrame

    payload = GenerationInput(
        system="sistem",
        prompt="kullanıcı",
        frames=[InputFrame(time=0.5, data=b"frame", mime="image/jpeg")],
        video=(b"videobytes", "video/mp4"),
    )
    response = provider.generate("AIza-key", "gemini-x", payload)
    assert response.input_mode == "video + kareler + metin"
    assert captured[0]["url"] == "https://mock.google.test/v1beta/models/gemini-x:generateContent"
    parts = captured[0]["body"]["contents"][0]["parts"]
    assert parts[0]["inline_data"]["mime_type"] == "video/mp4"
    assert parts[1]["inline_data"]["mime_type"] == "image/jpeg"
    assert parts[2] == {"text": "kullanıcı"}
    assert captured[0]["body"]["generationConfig"]["responseMimeType"] == "application/json"


def test_google_falls_back_to_frames_when_video_rejected(settings, base_urls):
    calls: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        parts = body["contents"][0]["parts"]
        if any("video/mp4" in json.dumps(part) for part in parts):
            return httpx.Response(
                400,
                json={"error": {"message": "Inline video is not supported for this model", "code": 400}},
                request=request,
            )
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": ai_json()}]}}]},
            request=request,
        )

    provider = get_provider("google", settings, client=mock_client(handler))
    from app.providers.base import GenerationInput, InputFrame

    payload = GenerationInput(
        system="sistem",
        prompt="kullanıcı",
        frames=[InputFrame(time=0.5, data=b"frame", mime="image/jpeg")],
        video=(b"videobytes", "video/mp4"),
    )
    response = provider.generate("AIza-key", "gemini-x", payload)
    assert len(calls) == 2
    assert response.input_mode == "kareler + metin"
    assert response.fallback_note is not None
    assert all("video/mp4" not in json.dumps(part) for part in calls[1]["contents"][0]["parts"])


def test_google_generation_config_rejected_retries_simple_body(settings, base_urls):
    calls: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        if "generationConfig" in body:
            return httpx.Response(400, json={"error": {"message": "Unknown name generationConfig"}}, request=request)
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": ai_json()}]}}]},
            request=request,
        )

    provider = get_provider("google", settings, client=mock_client(handler))
    from app.providers.base import GenerationInput

    response = provider.generate("AIza-key", "gemini-x", GenerationInput(system="s", prompt="p"))
    assert len(calls) == 2
    assert "generationConfig" in calls[0]
    assert "generationConfig" not in calls[1]
    assert response.input_mode == "kareler + metin"
    assert response.text.strip().startswith("{") or response.text.strip().startswith("```")


def test_google_generate_auth_error(settings, base_urls):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error": {"message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}},
            request=request,
        )

    provider = get_provider("google", settings, client=mock_client(handler))
    from app.providers.base import GenerationInput

    with pytest.raises(ProviderError) as exc:
        provider.generate("AIza-wrong", "gemini-x", GenerationInput(system="s", prompt="p"))
    assert exc.value.code == "ai_provider_auth"


# ---------------------------------------------------------------------------
# Kanıt paketi, istem ve yorum ayrıştırma
# ---------------------------------------------------------------------------


def test_build_evidence_contains_measurements_and_honesty_notes():
    result = make_result()
    synthesize(result, 42)
    evidence = build_evidence(result)
    assert evidence["video"]["sure_sn"] == 12.0
    assert evidence["genel_puan"]["deger"] == result.score.value
    assert "tahmindir" in evidence["ilgi_egrisi"]["not"]
    assert evidence["ses"]["durum"] == "ok"
    assert evidence["altyazi"]["durum"] == "unavailable"
    assert evidence["altyazi"]["olculemeyen"] == "tespit edilemedi"
    # İlgi eğrisi nokta sayısı video süresiyle uyumlu.
    assert len(result.interest_curve) == 12


def test_parse_commentary_valid_json():
    parsed = parse_commentary(ai_json(), duration=12.0)
    assert parsed.summary == VALID_AI_JSON["summary"]
    assert len(parsed.strengths) == 2
    assert len(parsed.caveats) == 2
    assert len(parsed.issues) == 1
    issue = parsed.issues[0]
    assert issue.title == "Çözüm geç geliyor"
    assert issue.start == 4.0 and issue.end == 6.5
    assert issue.severity == "high"
    assert issue.how_to_fix.startswith("Sonucu")
    assert len(parsed.priority_fixes) == 2
    assert parsed.priority_fixes[0].issue_ids == ["ai-1"]


def test_parse_commentary_tolerates_fences_and_surrounding_text():
    text = "İşte analiz:\n```json\n" + ai_json() + "\n```\nUmarım yardımcı olur."
    parsed = parse_commentary(text, duration=12.0)
    assert parsed.summary == VALID_AI_JSON["summary"]


def test_parse_commentary_extracts_embedded_object():
    text = "Yanıt: " + ai_json() + " (son)"
    parsed = parse_commentary(text, duration=12.0)
    assert parsed.issues[0].title == "Çözüm geç geliyor"


def test_parse_commentary_invalid_or_missing_summary_raises():
    with pytest.raises(ProviderError) as exc:
        parse_commentary("bu JSON değil", duration=12.0)
    assert exc.value.code == "ai_provider_error"
    with pytest.raises(ProviderError):
        parse_commentary('{"strengths": ["x"]}', duration=12.0)


def test_parse_commentary_clamps_times_and_severity():
    payload = {
        "summary": "Özet",
        "strengths": "tek metin de kabul edilir",
        "caveats": ["a", "a", "b"],
        "issues": [
            {
                "title": "Taşan zaman",
                "start": -5,
                "end": 99,
                "severity": "kritik",
                "what": "ne",
                "how_to_fix": "nasıl",
                "why": "",
            },
            {
                "title": "Eksik alan",
                "start": 1,
                "end": 2,
                "severity": "high",
                "what": "ne",
            },
        ],
        "priority_fixes": [
            {
                "title": "Düzeltme",
                "detail": "detay",
                "issue_ids": "Taşan zaman",
                "start": 50,
                "end": 2,
            }
        ],
    }
    parsed = parse_commentary(json.dumps(payload, ensure_ascii=False), duration=12.0)
    assert parsed.strengths == ["tek metin de kabul edilir"]
    assert parsed.caveats == ["a", "b"]
    assert len(parsed.issues) == 1
    issue = parsed.issues[0]
    assert issue.start == 0.0 and issue.end == 12.0
    assert issue.severity == "critical"
    assert issue.why  # boş neden varsayılanla doldurulur
    fix = parsed.priority_fixes[0]
    assert fix.issue_ids == ["Taşan zaman"]
    assert fix.start == 11.9 and fix.end == 12.0


# ---------------------------------------------------------------------------
# Yorum birleştirme
# ---------------------------------------------------------------------------


def _synthesized_result():
    result = make_result()
    synthesize(result, 42)
    # Ölçüm sorunu üretmek için bilinen bir sorun ekle.
    from app.schemas import Issue

    result.issues.append(
        Issue(
            id="audio-1",
            category="audio",
            title="Ses seviyesi düşük",
            start=0.0,
            end=12.0,
            severity="medium",
            severity_label="Orta",
            what="Entegre ses seviyesi düşük.",
            why="İzleyici sesi açmak zorunda kalır.",
            how_to_fix="Sesi -14 LUFS civarına normalize et.",
            evidence="Entegre -23.0 LUFS",
            source="measurement",
        )
    )
    result.priority_fixes = build_priority_fixes(result.issues)
    return result


def test_apply_commentary_merges_ai_issues_and_fixes():
    result = _synthesized_result()
    parsed = parse_commentary(ai_json(), duration=12.0)
    updated = apply_commentary(
        result,
        provider="openai",
        model="seçili-model",
        parsed=parsed,
        input_mode="kareler + metin",
        latency_ms=123.4,
        fallback_note="küçük not",
    )
    assert updated.ai.status == "ok"
    assert updated.ai.provider == "openai"
    assert updated.ai.latency_ms == 123.4
    assert updated.ai.generated_at is not None
    ids = [issue.id for issue in updated.issues]
    assert "audio-1" in ids
    assert "ai-1" in ids
    ai_issue = next(issue for issue in updated.issues if issue.id == "ai-1")
    assert ai_issue.source == "ai"
    assert ai_issue.category == "ai"
    assert ai_issue.severity_label == "Yüksek"
    assert "ölçüm değil" in ai_issue.evidence.lower()
    assert [fix.source for fix in updated.priority_fixes] == ["ai", "ai"]
    assert updated.priority_fixes[0].issue_ids == ["ai-1"]
    assert updated.priority_fixes[1].issue_ids == ["audio-1"]
    assert any("küçük not" in note for note in updated.notes)
    assert any("ai-1" in issue_ids for fix in updated.priority_fixes for issue_ids in fix.issue_ids)


def test_apply_commentary_rejects_unlinked_fix_and_restores_measurement_fixes():
    result = _synthesized_result()
    parsed = parse_commentary(ai_json(), duration=12.0)
    # Geçerli hiçbir soruna bağlanmayan düzeltmeler ölçüm düzeltmelerine düşer.
    from app.providers.evidence import CommentaryFix

    parsed.priority_fixes = [
        CommentaryFix(title="Uydurma", detail="Bağsız", issue_ids=["olmayan-id"])
    ]
    updated = apply_commentary(
        result,
        provider="google",
        model="seçili-model",
        parsed=parsed,
        input_mode="kareler + metin",
        latency_ms=10.0,
        fallback_note=None,
    )
    assert all(fix.source == "measurement" for fix in updated.priority_fixes)
    assert updated.priority_fixes[0].issue_ids == ["audio-1"]
    # AI sorunu yine de eklenmiştir; başlık eşleşmesi varsa düzeltme bağlanır.
    parsed2 = parse_commentary(ai_json(), duration=12.0)
    parsed2.priority_fixes = [
        CommentaryFix(title="Başlıkla bağla", detail="detay", issue_ids=["Çözüm geç geliyor"])
    ]
    updated2 = apply_commentary(
        result,
        provider="google",
        model="seçili-model",
        parsed=parsed2,
        input_mode="kareler + metin",
        latency_ms=10.0,
        fallback_note=None,
    )
    assert [fix.source for fix in updated2.priority_fixes] == ["ai"]
    assert updated2.priority_fixes[0].issue_ids == ["ai-1"]


def test_apply_commentary_error_restores_measurement_items():
    result = _synthesized_result()
    parsed = parse_commentary(ai_json(), duration=12.0)
    apply_commentary(
        result,
        provider="openai",
        model="seçili-model",
        parsed=parsed,
        input_mode="kareler + metin",
        latency_ms=20.0,
        fallback_note=None,
    )
    assert any(issue.source == "ai" for issue in result.issues)
    apply_commentary_error(
        result,
        provider="openai",
        model="seçili-model",
        error_code="ai_provider_auth",
        detail="API anahtarı reddedildi.",
    )
    assert result.ai.status == "error"
    assert result.ai.detail == "API anahtarı reddedildi."
    assert result.ai.summary == ""
    assert result.ai.generated_at is not None
    assert all(issue.source == "measurement" for issue in result.issues)
    assert all(fix.source == "measurement" for fix in result.priority_fixes)
    assert any("Yapay zekâ yorumu alınamadı" in note for note in result.notes)


def test_mark_commentary_skipped():
    result = _synthesized_result()
    mark_commentary_skipped(
        result, provider=None, model=None, detail="Yapay zekâ anahtarı verilmedi."
    )
    assert result.ai.status == "skipped"
    assert result.ai.detail == "Yapay zekâ anahtarı verilmedi."
    assert result.ai.generated_at is None


def test_generate_commentary_end_to_end_with_mock_transport(settings, base_urls, monkeypatch):
    result = _synthesized_result()
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        payload = json.loads(request.content)
        # Kanıt paketinin istem içinde olduğunu ve anahtarın gövdede olmadığını doğrula.
        assert "ölçüm verileri" in json.dumps(payload, ensure_ascii=False).lower()
        assert "sk-test-anahtar" not in request.content.decode("utf-8")
        return httpx.Response(200, json={"choices": [{"message": {"content": ai_json()}}]}, request=request)

    monkeypatch.setattr("app.providers.service.extract_ai_frames", lambda *a, **k: [])
    client = mock_client(handler)
    commentary = generate_commentary(
        result,
        result_path := __import__("pathlib").Path("/tmp/olmayan-video.mp4"),
        provider_id="openai",
        model="seçili-model",
        api_key="sk-test-anahtar",
        settings=settings,
        client=client,
    )
    assert commentary.status == "ok"
    assert commentary.provider == "openai"
    assert commentary.input_mode == "kareler + metin"
    assert len(calls) == 1
    assert calls[0].headers["authorization"] == "Bearer sk-test-anahtar"
    assert any(issue.source == "ai" for issue in result.issues)
    # İstem, kare eklenemediğini dürüstçe bildirir.
    sent = json.loads(calls[0].content)
    user_text = sent["messages"][1]["content"][-1]["text"]
    assert "kare eklenemedi" in user_text
    assert "tespit edilemedi" in user_text


def test_generate_commentary_google_video_boundary(settings, base_urls, monkeypatch, tmp_path):
    result = _synthesized_result()
    video = tmp_path / "video.mp4"
    video.write_bytes(b"sahte-video-icerigi")
    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": ai_json()}]}}]}, request=request
        )

    from dataclasses import replace

    monkeypatch.setattr("app.providers.service.extract_ai_frames", lambda *a, **k: [])
    small_limit = replace(settings, google_video_max_bytes=4)
    generate_commentary(
        result,
        video,
        provider_id="google",
        model="gemini-x",
        api_key="AIza-key",
        settings=small_limit,
        client=mock_client(handler),
    )
    # Boyut sınırı aşıldığı için video gönderilmedi, not eklendi.
    assert all("video/mp4" not in json.dumps(call) for call in captured)
    assert result.ai is not None and result.ai.fallback_note is not None
    assert "sınırını" in result.ai.fallback_note
    assert result.ai.input_mode == "kareler + metin"

    result2 = _synthesized_result()
    large_limit = replace(settings, google_video_max_bytes=1024)
    captured.clear()
    generate_commentary(
        result2,
        video,
        provider_id="google",
        model="gemini-x",
        api_key="AIza-key",
        settings=large_limit,
        client=mock_client(handler),
    )
    assert "video/mp4" in json.dumps(captured[0])
    assert result2.ai.input_mode == "video + kareler + metin"


def test_provider_key_not_logged_or_stored_in_error(settings, base_urls, monkeypatch):
    result = _synthesized_result()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={"error": {"message": "Incorrect API key provided: sk-gizli-123"}},
            request=request,
        )

    monkeypatch.setattr("app.providers.service.extract_ai_frames", lambda *a, **k: [])
    from app.schemas import AiCommentary

    with pytest.raises(ProviderError) as exc:
        generate_commentary(
            result,
            __import__("pathlib").Path("/tmp/olmayan.mp4"),
            provider_id="openai",
            model="m",
            api_key="sk-gizli-123",
            settings=settings,
            client=mock_client(handler),
        )
    assert exc.value.code == "ai_provider_auth"
    assert exc.value.safe_detail is None
    assert "sk-gizli-123" not in str(exc.value)
    # Sonuç üzerinde anahtar hiçbir alanda bulunmaz.
    dumped = result.dict()
    dumped["ai"] = AiCommentary(status="error").dict()
    assert "sk-gizli-123" not in json.dumps(dumped, ensure_ascii=False)
