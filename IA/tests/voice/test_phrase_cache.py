from app.voice.deadline import Deadline
from app.voice.speech.base import SynthesizedAudio
from app.voice.speech.phrase_cache import PhraseAudioCache
from tests.voice.wav_factory import tone_wav

WAV = tone_wav(0.3, rate=22_050)


class CountingSpeech:
    def __init__(self, audio=SynthesizedAudio(WAV, 22_050, "piper")):
        self.audio = audio
        self.texts = []

    def speak(self, text, deadline):
        self.texts.append(text)
        return self.audio


def test_synthesizes_a_phrase_once_and_then_serves_it_from_memory(tmp_path):
    speech = CountingSpeech()
    cache = PhraseAudioCache(speech, tmp_path, "piper:es_MX-claude-high.onnx:1.00")

    first = cache.get("No puedo responder.", Deadline(5))
    second = cache.get("No puedo responder.", Deadline(5))

    assert first == second == SynthesizedAudio(WAV, 22_050, "piper")
    assert speech.texts == ["No puedo responder."]


def test_survives_a_restart_by_reading_the_disk(tmp_path):
    PhraseAudioCache(CountingSpeech(), tmp_path, "v1").get("hola", Deadline(5))
    speech = CountingSpeech()

    audio = PhraseAudioCache(speech, tmp_path, "v1").get("hola", Deadline(5))

    assert (audio.wav, audio.provider) == (WAV, "piper")
    assert speech.texts == []


def test_a_new_voice_does_not_reuse_the_old_audio(tmp_path):
    PhraseAudioCache(CountingSpeech(), tmp_path, "v1").get("hola", Deadline(5))
    speech = CountingSpeech()

    PhraseAudioCache(speech, tmp_path, "v2").get("hola", Deadline(5))

    assert speech.texts == ["hola"]


def test_does_not_store_a_failure_and_retries_later(tmp_path):
    failing = CountingSpeech(audio=None)
    cache = PhraseAudioCache(failing, tmp_path, "v1")

    assert cache.get("hola", Deadline(5)) is None
    assert cache.get("hola", Deadline(5)) is None
    assert failing.texts == ["hola", "hola"]
    assert list(tmp_path.iterdir()) == []


def test_ignores_a_corrupt_file_and_synthesizes_again(tmp_path):
    cache = PhraseAudioCache(CountingSpeech(), tmp_path, "v1")
    (tmp_path / f"{cache.key('hola')}.piper.wav").write_bytes(b"roto")

    assert cache.get("hola", Deadline(5)).wav == WAV


def test_warms_the_fixed_phrases(tmp_path):
    speech = CountingSpeech()

    PhraseAudioCache(speech, tmp_path, "v1").warm(["a", "b"], 5)

    assert speech.texts == ["a", "b"]
