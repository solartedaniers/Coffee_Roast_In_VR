import pytest

from app.voice.speech.base import SynthesisUnavailable, SynthesizedAudio
from app.voice.speech.output import SpeechOutput
from app.voice.speech.text_speech import SpeechTextRejected, TextSpeech
from tests.voice.wav_factory import tone_wav

WAV = tone_wav(0.3, rate=22_050)


class FakeSynthesizer:
    name = "piper"

    def __init__(self, error=None):
        self.error = error
        self.texts = []

    def synthesize(self, text, time_budget_seconds):
        self.texts.append(text)
        if self.error:
            raise self.error
        return SynthesizedAudio(WAV, 22_050, self.name)


def speech_with(piper, max_chars=700, cache_max_entries=20):
    return TextSpeech(SpeechOutput(piper), max_chars, cache_max_entries, time_budget_seconds=5)


def test_reads_the_trimmed_text_with_piper():
    piper = FakeSynthesizer()

    audio = speech_with(piper).speak("  Tu nota final es 78 %.  ")

    assert audio.provider == "piper"
    assert piper.texts == ["Tu nota final es 78 %."]


def test_returns_none_when_the_voice_cannot_speak():
    assert speech_with(FakeSynthesizer(SynthesisUnavailable("down"))).speak("Hola") is None


def test_the_same_text_again_is_not_synthesized_twice():
    piper = FakeSynthesizer()
    speech = speech_with(piper)

    first = speech.speak("Tu nota final es 78 %.")
    second = speech.speak("Tu nota final es 78 %.")

    assert first == second
    assert len(piper.texts) == 1


def test_forgets_the_oldest_text_when_the_memory_is_full():
    piper = FakeSynthesizer()
    speech = speech_with(piper, cache_max_entries=2)

    for text in ["uno", "dos", "tres", "uno"]:
        speech.speak(text)

    assert piper.texts == ["uno", "dos", "tres", "uno"]


def test_does_not_remember_a_failed_reading():
    piper = FakeSynthesizer(SynthesisUnavailable("down"))
    speech = speech_with(piper)

    speech.speak("Hola")
    piper.error = None

    assert speech.speak("Hola").provider == "piper"


@pytest.mark.parametrize("text", ["", "   ", "a" * 701])
def test_rejects_an_empty_or_too_long_text(text):
    piper = FakeSynthesizer()

    with pytest.raises(SpeechTextRejected):
        speech_with(piper).speak(text)

    assert piper.texts == []


def test_accepts_a_text_of_exactly_the_maximum_length():
    assert speech_with(FakeSynthesizer()).speak("a" * 700) is not None
