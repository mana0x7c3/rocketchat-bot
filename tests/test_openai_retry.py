from types import SimpleNamespace

import bot


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


def test_openai_retries_on_429_then_succeeds(monkeypatch):
    calls = {"count": 0}

    def fake_post(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return FakeResponse(429, headers={"Retry-After": "0"})
        return FakeResponse(200, payload={"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(bot, "_requests_module", lambda: SimpleNamespace(post=fake_post))
    monkeypatch.setattr(bot.time, "sleep", lambda *_: None)

    client = bot.OpenAIClient("test-key")
    response = client.answer_question("hola")

    assert response == "ok"
    assert calls["count"] == 2


def test_openai_returns_fallback_error_after_retries(monkeypatch):
    def fake_post(*args, **kwargs):
        return FakeResponse(429, headers={"Retry-After": "0"})

    monkeypatch.setattr(bot, "_requests_module", lambda: SimpleNamespace(post=fake_post))
    monkeypatch.setattr(bot.time, "sleep", lambda *_: None)

    client = bot.OpenAIClient("test-key")
    client.max_retries = 1

    try:
        client.answer_question("hola")
    except RuntimeError as exc:
        assert "HTTP 429" in str(exc)
    else:
        raise AssertionError("Se esperaba excepción")
