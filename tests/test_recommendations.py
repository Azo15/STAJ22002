from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from app.modules.no_show import recommendations as r


def result():
    return {"risk_score": 85.0, "risk_level": "Yüksek Risk", "recommendation": "Yedek metin"}


@pytest.mark.parametrize("provider", ["groq", "anthropic"])
def test_ai_advice_preserves_score_and_excludes_identifiers(monkeypatch, provider):
    client = Mock()
    client.with_options.return_value = client
    if provider == "groq":
        client.chat.completions.create.return_value = NS(choices=[NS(message=NS(content="Randevuyu teyit edin."))])
        create = client.chat.completions.create
    else:
        client.messages.create.return_value = NS(content=[NS(type="text", text="Randevuyu teyit edin.")])
        create = client.messages.create
    monkeypatch.setattr(r, "_get_provider", lambda: (provider, client, "model"))
    advice = r.enrich_recommendation({"patient_name": "SECRET_NAME", "poliklinik": "SECRET_CLINIC", "days_waiting": 45}, result())
    assert advice["recommendation_kind"] == "ai"
    assert advice["risk_score"] == 85
    assert advice["recommendation"] == "Randevuyu teyit edin."
    assert "SECRET" not in str(create.call_args)
    client.with_options.assert_called_once_with(timeout=12.0, max_retries=0)


def test_missing_provider_falls_back(monkeypatch):
    monkeypatch.setattr(r, "_get_provider", lambda: (None, None, None))
    advice = r.enrich_recommendation({}, result())
    assert advice["recommendation_kind"] == "rules"
    assert advice["recommendation"] == "Yedek metin"


def test_api_failure_falls_back_without_exposing_error(monkeypatch, caplog):
    def fail():
        raise RuntimeError("SECRET_CREDENTIAL")
    monkeypatch.setattr(r, "_get_provider", fail)
    advice = r.enrich_recommendation({}, result())
    assert advice["recommendation_kind"] == "rules"
    assert "SECRET_CREDENTIAL" not in caplog.text


def test_prediction_error_does_not_call_provider(monkeypatch):
    provider = Mock()
    monkeypatch.setattr(r, "_get_provider", provider)
    r.enrich_recommendation({}, {"error": "Model unavailable"})
    provider.assert_not_called()
