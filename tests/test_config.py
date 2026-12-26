from pathlib import Path

import pytest
from pydantic import ValidationError

from depthmap.config import Settings
from depthmap.providers import AnthropicProvider, FakeProvider, LocalProvider, get_provider


def test_the_key_decides_when_no_provider_is_named(monkeypatch):
    monkeypatch.delenv("DEPTHMAP_PROVIDER")
    assert Settings(_env_file=None).provider == "fake"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert Settings(_env_file=None).provider == "anthropic"


def test_auto_looks_at_the_key_too(monkeypatch):
    # what render.yaml sets; a variable that is there but empty is no key
    monkeypatch.setenv("DEPTHMAP_PROVIDER", "auto")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert Settings(_env_file=None).provider == "fake"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert Settings(_env_file=None).provider == "anthropic"


def test_explicit_provider_wins_over_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert Settings(_env_file=None).provider == "fake"


def test_key_is_hidden_in_repr():
    settings = Settings(_env_file=None, anthropic_api_key="test-key")
    assert "test-key" not in repr(settings)


def test_log_level_is_upper_cased(monkeypatch):
    monkeypatch.setenv("DEPTHMAP_LOG_LEVEL", "info")
    assert Settings(_env_file=None).log_level == "INFO"
    assert Settings(_env_file=None, log_level="Debug").log_level == "DEBUG"


def test_unknown_log_level_is_rejected():
    with pytest.raises(ValidationError, match="unknown log level"):
        Settings(_env_file=None, log_level="loud")


def test_get_provider_follows_settings():
    fake = get_provider(Settings(_env_file=None, provider="fake"))
    real = get_provider(Settings(_env_file=None, provider="anthropic", model="some-model"))
    local = get_provider(Settings(_env_file=None, provider="local"))
    assert isinstance(fake, FakeProvider)
    assert isinstance(local, LocalProvider)
    assert local.model == "qwen3.5-4b"
    assert isinstance(real, AnthropicProvider)
    assert real.model == "some-model"


def test_risk_classifier_follows_the_provider():
    assert Settings(_env_file=None, provider="fake").risk_classifier is False
    assert Settings(_env_file=None, provider="anthropic").risk_classifier is True
    assert Settings(_env_file=None, provider="local").risk_classifier is True
    assert (
        Settings(_env_file=None, provider="anthropic", risk_classifier=False).risk_classifier
        is False
    )


def test_env_example_lists_every_setting():
    text = (Path(__file__).parents[1] / ".env.example").read_text(encoding="utf-8")
    names = [
        f.validation_alias or f"DEPTHMAP_{n.upper()}" for n, f in Settings.model_fields.items()
    ]
    assert [name for name in names if f"{name}=" not in text] == []
