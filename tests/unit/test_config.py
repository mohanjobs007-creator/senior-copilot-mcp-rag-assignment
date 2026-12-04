import pytest
from pydantic import ValidationError

from config.settings import AlarmApiSettings


def test_missing_required_variable_fails_fast(monkeypatch):
    monkeypatch.delenv("ALARM_API_BASE_URL", raising=False)
    monkeypatch.delenv("ALARM_API_TOKEN", raising=False)

    with pytest.raises(ValidationError):
        AlarmApiSettings(_env_file=None)


def test_token_is_not_exposed_in_repr(monkeypatch):
    monkeypatch.setenv("ALARM_API_BASE_URL", "http://example")
    monkeypatch.setenv("ALARM_API_TOKEN", "super-secret")

    s = AlarmApiSettings(_env_file=None)

    assert "super-secret" not in repr(s)
    assert s.alarm_api_token.get_secret_value() == "super-secret"
