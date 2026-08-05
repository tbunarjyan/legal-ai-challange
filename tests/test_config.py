"""The configuration file, and the backend it selects.

The four live adapters differ only in which SDK they call, so what is worth
testing is the part they share: which backend a key selects, that none of them
starts without its key, and that a vendor exception lands in the failure class the
pipeline expects.
"""

from __future__ import annotations

import os

import pytest

from lps.config import PROVIDERS, Backend, ConfigError, load_backend, load_config, resolve_provider
from lps.provider import ProviderRunError, ProviderStartupError, build_provider
from lps.provider.remote import RemoteProvider, retry_delay, status_of
from lps.settings import load_env, setting

LIVE = tuple(name for name in PROVIDERS if name != "fake")
ROLES = {"annotator", "synthesizer", "drafter", "critic"}


@pytest.fixture
def no_keys(monkeypatch):
    """A machine with no API keys and no provider preference in the environment."""
    for name in PROVIDERS:
        env = load_backend(name).api_key_env
        if env:
            monkeypatch.delenv(env, raising=False)
    monkeypatch.delenv("LPS_PROVIDER", raising=False)


@pytest.fixture
def no_waiting(monkeypatch):
    monkeypatch.setattr("lps.provider.remote.time.sleep", lambda seconds: None)


# --- what the file says -------------------------------------------------------


def test_a_missing_key_names_itself_and_the_file():
    """No value in this system has a second home in the source."""
    with pytest.raises(ConfigError) as error:
        setting("induction.no_such_threshold")

    assert "induction.no_such_threshold" in str(error.value)
    assert "config.yaml" in str(error.value)


def test_every_backend_names_a_model_for_every_role():
    for name in PROVIDERS:
        assert set(load_backend(name).models) >= ROLES, f"{name} is missing a role"


def test_the_active_backend_decides_which_model_a_role_calls(no_keys):
    config = load_config(provider="fake")

    assert config.model_for("drafter") == load_backend("fake").models["drafter"]
    assert config.model_for("drafter") != load_backend("openai").models["drafter"]


def test_a_role_with_no_model_says_where_to_add_one(no_keys):
    config = load_config(provider="fake")

    with pytest.raises(ConfigError) as error:
        config.model_for("paralegal")

    assert "provider.backends.fake.models" in str(error.value)


# --- which backend runs -------------------------------------------------------


def test_an_explicit_choice_beats_a_key_that_happens_to_be_set(no_keys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")

    assert resolve_provider("fake") == "fake"


@pytest.mark.parametrize("provider", LIVE)
def test_whichever_key_is_set_is_the_backend_that_runs(provider, no_keys, monkeypatch):
    """One key is enough. Which one it is should not matter to anybody."""
    monkeypatch.setenv(load_backend(provider).api_key_env, "test-key")

    assert resolve_provider("auto") == provider


def test_with_several_keys_the_configured_order_decides(no_keys, monkeypatch):
    order = setting("provider.auto_order")
    for name in order:
        monkeypatch.setenv(load_backend(name).api_key_env, "test-key")

    assert resolve_provider("auto") == order[0]


def test_with_no_key_at_all_the_offline_stand_in_runs(no_keys):
    assert resolve_provider("auto") == "fake"


def test_a_key_in_dotenv_is_read_but_never_beats_the_shell(tmp_path, monkeypatch):
    """Keys are the one thing not in config.yaml, so .env is where they come from."""
    file = tmp_path / ".env"
    file.write_text("# a comment\nexport OPENAI_API_KEY='sk-from-file'\nANTHROPIC_API_KEY=from-file\n")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-the-shell")

    load_env(file)

    assert os.environ["OPENAI_API_KEY"] == "sk-from-file"
    assert os.environ["ANTHROPIC_API_KEY"] == "from-the-shell"


def test_an_unknown_backend_name_is_refused_rather_than_guessed(no_keys):
    with pytest.raises(ConfigError) as error:
        resolve_provider("llama")

    assert "llama" in str(error.value)


@pytest.mark.parametrize("provider", LIVE)
def test_a_live_backend_will_not_start_without_its_key(provider, no_keys):
    """And says which variable to set, rather than failing on the first call."""
    config = load_config(provider=provider)

    with pytest.raises(ProviderStartupError) as error:
        build_provider(config)

    assert config.backend.api_key_env in str(error.value)


def test_the_offline_stand_in_needs_nothing(no_keys):
    assert build_provider(load_config(provider="fake")).name == "fake"


# --- how a live call fails ----------------------------------------------------


class Refused(Exception):
    """A vendor exception, which is only ever a status code plus a message."""

    def __init__(self, status: int | None = None, retry_after: str | None = None):
        super().__init__(f"status {status}")
        self.status_code = status
        self.retry_after = retry_after


class StubBackend(RemoteProvider):
    """A live adapter whose SDK is a module that is certain to import."""

    name = "stub"
    module = "json"

    def __init__(self, *errors: Exception, retries: int = 1, reply: str = "answer"):
        self.errors = list(errors)
        self.reply = reply
        self.calls = 0
        super().__init__(Backend(name="stub", models={}, api_key_env="STUB_KEY", api_key="k", max_retries=retries))

    def _build_client(self, sdk):
        return sdk

    def _send(self, role: str, prompt: str, model: str, image=None) -> str:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return self.reply


def send(provider: StubBackend) -> str:
    return provider.complete("drafter", "prompt", {}, "some-model")


def test_a_backend_having_a_bad_minute_is_retried(no_waiting):
    provider = StubBackend(Refused(503))

    assert send(provider) == "answer"
    assert provider.calls == 2


def test_a_rejected_key_is_not_retried(no_waiting):
    """Retrying a 401 spends time to be told the same thing again."""
    provider = StubBackend(Refused(401))

    with pytest.raises(ProviderStartupError):
        send(provider)

    assert provider.calls == 1


def test_a_model_id_the_backend_does_not_know_is_a_startup_failure(no_waiting):
    provider = StubBackend(Refused(404))

    with pytest.raises(ProviderStartupError) as error:
        send(provider)

    assert "stub" in str(error.value)


def test_a_backend_that_stays_down_gives_up_and_says_which_role(no_waiting):
    provider = StubBackend(Refused(503), Refused(503), Refused(503), retries=1)

    with pytest.raises(ProviderRunError) as error:
        send(provider)

    assert "drafter" in str(error.value)
    assert provider.calls == 2, "the first call plus one retry"


def test_an_empty_reply_is_a_failure_rather_than_an_empty_document(no_waiting):
    with pytest.raises(ProviderRunError):
        send(StubBackend(reply="   "))


def test_a_backend_asking_to_be_left_alone_is_obeyed():
    assert retry_delay(Refused(429, retry_after="7"), attempt=1) == 7.0
    assert retry_delay(Refused(429), attempt=3) == 8.0, "otherwise exponential backoff"


def test_a_status_is_read_whatever_the_sdk_calls_it():
    assert status_of(Refused(429)) == 429
    assert status_of(type("Error", (Exception,), {"code": 500})()) == 500
    assert status_of(Exception("no status here")) is None
