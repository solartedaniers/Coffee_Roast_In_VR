from app.voice.deadline import Deadline
from app.voice.speech.base import SynthesisUnavailable, SynthesizedAudio
from app.voice.speech.output import SpeechOutput
from tests.voice.fakes import FakeClock
from tests.voice.wav_factory import tone_wav

WAV = tone_wav(0.3, rate=22_050)


class FakeSynthesizer:
    name = "piper"

    def __init__(self, error=None):
        self.error, self.budgets = error, []

    def synthesize(self, text, time_budget_seconds):
        self.budgets.append(time_budget_seconds)
        if self.error:
            raise self.error
        return SynthesizedAudio(WAV, 22_050, self.name)


def test_speaks_with_the_remaining_time():
    piper = FakeSynthesizer()

    audio = SpeechOutput(piper).speak("Baja el gas.", Deadline(10))

    assert audio.provider == "piper" and 0 < piper.budgets[0] <= 10


def test_returns_none_when_the_voice_fails():
    assert SpeechOutput(FakeSynthesizer(SynthesisUnavailable("x"))).speak("hola", Deadline(10)) is None


def test_does_not_start_after_the_deadline():
    clock = FakeClock()
    piper = FakeSynthesizer()
    deadline = Deadline(10, clock)
    clock.advance(11)

    assert SpeechOutput(piper).speak("hola", deadline) is None
    assert piper.budgets == []
