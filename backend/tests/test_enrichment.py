import httpx
import asyncio
import threading

import app.services.enrichment as enrichment
import app.services.scheduler as scheduler


def test_malformed_ai_response_fails_gracefully(monkeypatch):
    monkeypatch.setattr(enrichment, "LLM_API_KEY", "test-key")
    request = httpx.Request("POST", "https://llm.example/v1/chat/completions")
    response = httpx.Response(200, json={"choices": [{"message": {"content": "not valid JSON"}}]}, request=request)
    monkeypatch.setattr(enrichment.httpx, "post", lambda *args, **kwargs: response)

    assert enrichment.enrich_article("AI model update", "A factual description.", "Example") is None


def test_valid_ai_response_is_strictly_parsed(monkeypatch):
    monkeypatch.setattr(enrichment, "LLM_API_KEY", "test-key")
    request = httpx.Request("POST", "https://llm.example/v1/chat/completions")
    content = '{"relevant":true,"category":"AI Models","summary":"A new model was released.","why_it_matters":"It expands model capability.","impact":"Technical impact.","importance_score":8,"entities":["Example"]}'
    response = httpx.Response(200, json={"choices": [{"message": {"content": content}}]}, request=request)
    monkeypatch.setattr(enrichment.httpx, "post", lambda *args, **kwargs: response)

    result = enrichment.enrich_article("AI model update", "A factual description.", "Example")
    assert result is not None
    assert result.importance_score == 8
    assert result.entities == ["Example"]


def test_ai_rate_limit_fails_gracefully(monkeypatch):
    monkeypatch.setattr(enrichment, "LLM_API_KEY", "test-key")
    request = httpx.Request("POST", "https://llm.example/v1/chat/completions")
    response = httpx.Response(429, request=request)
    monkeypatch.setattr(enrichment.httpx, "post", lambda *args, **kwargs: response)

    assert enrichment.enrich_article("AI model update", "A factual description.", "Example") is None


def test_scheduler_runs_refresh_in_background(monkeypatch):
    refreshed = threading.Event()
    monkeypatch.setattr(scheduler, "refresh_once", refreshed.set)

    async def run_scheduler():
        task = asyncio.create_task(scheduler.scheduled_refresh(0.00005))
        try:
            assert await asyncio.to_thread(refreshed.wait, 2)
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    asyncio.run(run_scheduler())
