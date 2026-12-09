import logging

from app.voice.deadline import Deadline
from app.voice.speech.base import SynthesisUnavailable, SynthesizedAudio, Synthesizer

log = logging.getLogger(__name__)


class SpeechOutput:
    """Habla con la voz local (Piper) dentro del tiempo que queda; None si no pudo."""

    def __init__(self, synthesizer: Synthesizer):
        self.synthesizer = synthesizer

    def speak(self, text: str, deadline: Deadline) -> SynthesizedAudio | None:
        """None si la voz no pudo: el jugador igual recibe el texto."""
        if deadline.expired:
            log.warning("Voice time budget exhausted before synthesizing with %s", self.synthesizer.name)
            return None
        try:
            return self.synthesizer.synthesize(text, deadline.remaining())
        except SynthesisUnavailable as error:
            log.warning("Speech provider %s failed: %s", self.synthesizer.name, error)
            return None
