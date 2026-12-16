import pytest

from app.config import SERVICE_ROOT
from app.voice.deadline import Deadline
from app.voice.errors import VoiceErrorCode, VoiceRequestError
from app.voice.silence import SilencePhraseFilter
from app.voice.transcription.base import NoSpeechDetected, TranscriptionUnavailable
from app.voice.transcription.question import QuestionTranscription
from tests.voice.fakes import FakeClock, FakeTranscriber

SILENCE = SilencePhraseFilter.from_file(SERVICE_ROOT / "config" / "whisper_silence_phrases.json")


def transcription(transcriber, max_chars=500) -> QuestionTranscription:
    return QuestionTranscription(transcriber, SILENCE, max_chars)


def test_normalizes_spaces_and_reports_the_provider():
    transcript = transcription(FakeTranscriber("faster-whisper", result="  ¿Cuándo   saco el café? ")).transcribe(
        b"wav", Deadline(10))

    assert (transcript.text, transcript.provider) == ("¿Cuándo saco el café?", "faster-whisper")


@pytest.mark.parametrize("transcriber", [
    FakeTranscriber("faster-whisper", result="Gracias por ver el video."),
    FakeTranscriber("faster-whisper", error=NoSpeechDetected()), FakeTranscriber("faster-whisper", result="   "),
], ids=["whisper-phrase", "no-speech", "empty"])
def test_reports_silent_audio(transcriber):
    with pytest.raises(VoiceRequestError) as error:
        transcription(transcriber).transcribe(b"wav", Deadline(10))

    assert error.value.code is VoiceErrorCode.SILENT_AUDIO


def test_reports_a_failed_transcription():
    with pytest.raises(TranscriptionUnavailable):
        transcription(FakeTranscriber("faster-whisper", error=TranscriptionUnavailable("x"))).transcribe(
            b"wav", Deadline(10))


def test_does_not_start_after_the_deadline():
    clock = FakeClock()
    whisper = FakeTranscriber("faster-whisper", result="tarde")
    deadline = Deadline(10, clock)
    clock.advance(11)

    with pytest.raises(TranscriptionUnavailable):
        transcription(whisper).transcribe(b"wav", deadline)

    assert whisper.calls == 0


def test_cuts_very_long_transcripts():
    transcript = transcription(FakeTranscriber("faster-whisper", result="a" * 50), max_chars=10).transcribe(
        b"wav", Deadline(10))

    assert transcript.text == "a" * 10
