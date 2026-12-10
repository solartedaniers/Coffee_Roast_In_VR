import logging
from dataclasses import dataclass

from app.voice.deadline import Deadline
from app.voice.errors import VoiceErrorCode, VoiceRequestError
from app.voice.silence import SilencePhraseFilter
from app.voice.transcription.base import NoSpeechDetected, Transcriber, TranscriptionUnavailable

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Transcript:
    text: str
    provider: str


class QuestionTranscription:
    """Pasa la pregunta a texto con el Whisper local, descarta el silencio y recorta lo muy largo."""

    def __init__(self, transcriber: Transcriber, silence: SilencePhraseFilter, max_chars: int):
        self.transcriber = transcriber
        self.silence = silence
        self.max_chars = max_chars

    def transcribe(self, wav: bytes, deadline: Deadline) -> Transcript:
        if deadline.expired:
            raise TranscriptionUnavailable("Voice time budget exhausted before transcribing")
        try:
            raw = self.transcriber.transcribe(wav, deadline.remaining())
        except NoSpeechDetected:
            raise VoiceRequestError(VoiceErrorCode.SILENT_AUDIO) from None
        text = " ".join(raw.split())
        if self.silence.is_silence(text):
            raise VoiceRequestError(VoiceErrorCode.SILENT_AUDIO)
        return Transcript(text[:self.max_chars], self.transcriber.name)
