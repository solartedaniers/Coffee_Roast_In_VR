import pytest

from app.api import warm_up
from app.container import Services, build_services
from app.feedback.cache import FeedbackCache


class Preloader:
    def __init__(self, calls):
        self.calls = calls

    def preload(self):
        self.calls.append("models")


class Recorder:
    def __init__(self, name, calls):
        self.name, self.calls = name, calls

    def warm_up(self, seconds):
        self.calls.append((self.name, seconds))

    def finish_warming(self):
        self.calls.append((self.name, "ready"))


class FailingPreloader:
    def preload(self):
        raise RuntimeError("Ollama no arrancó")


def test_warms_the_assistant_phrases_and_then_the_alerts():
    calls = []
    services = Services(None, None, FeedbackCache(60, 10), None, voice=Recorder("voice", calls),
                        voice_warm_up_seconds=25.0, alerts=Recorder("alerts", calls))
    warm_up(services)
    assert calls == [("voice", 25.0), ("alerts", 25.0), ("voice", "ready")]


def test_warms_the_assistant_phrases_then_the_models_and_is_ready_only_after_the_alerts():
    calls = []
    services = Services(None, None, FeedbackCache(60, 10), None, voice=Recorder("voice", calls),
                        voice_warm_up_seconds=25.0, preloader=Preloader(calls), alerts=Recorder("alerts", calls))
    warm_up(services)
    assert calls == [("voice", 25.0), "models", ("alerts", 25.0), ("voice", "ready")]


def test_the_voice_is_ready_even_if_the_warm_up_fails():
    calls = []
    services = Services(None, None, FeedbackCache(60, 10), None, voice=Recorder("voice", calls),
                        voice_warm_up_seconds=25.0, preloader=FailingPreloader())
    with pytest.raises(RuntimeError):
        warm_up(services)
    assert calls == [("voice", 25.0), ("voice", "ready")]


def test_warm_up_skips_what_is_not_configured():
    warm_up(Services(None, None, FeedbackCache(60, 10), None))


def test_the_alerts_share_the_phrase_cache_of_the_assistant(settings):
    services = build_services(settings)
    assert services.alerts.phrases is services.voice.pipeline.phrases
    assert services.alerts.catalog.catalog_revision >= 1
