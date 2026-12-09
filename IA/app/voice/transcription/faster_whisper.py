import io
import threading
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.voice.transcription.base import NoSpeechDetected, TranscriptionUnavailable


@dataclass(frozen=True)
class FasterWhisperOptions:
    model_dir: Path | None
    compute_type: str
    cpu_threads: int
    beam_size: int
    language: str
    prompt: str


PCM16_FULL_SCALE = 32768.0


def wav_samples(wav: bytes):
    """Muestras float32 en [-1, 1] del WAV PCM16 mono que ya validó WaveValidator (numpy viene con el extra).

    Se pasan así a Whisper para no depender de PyAV: faster-whisper 1.2.1 usa un argumento que
    las versiones nuevas de PyAV (19) ya no aceptan."""
    import numpy

    with wave.open(io.BytesIO(wav)) as source:
        frames = source.readframes(source.getnframes())
    return numpy.frombuffer(frames, dtype="<i2").astype(numpy.float32) / PCM16_FULL_SCALE


def load_whisper_model(options: FasterWhisperOptions):
    # Import diferido: faster-whisper es un extra opcional y los tests no lo necesitan.
    from faster_whisper import WhisperModel

    return WhisperModel(str(options.model_dir), device="cpu", compute_type=options.compute_type,
                        cpu_threads=options.cpu_threads, local_files_only=True)


class FasterWhisperTranscriber:
    """Whisper local en CPU. Carga el modelo desde una carpeta local: nunca descarga en tiempo de ejecución."""

    name = "faster-whisper"

    def __init__(self, options: FasterWhisperOptions, loader: Callable = load_whisper_model,
                 decoder: Callable[[bytes], object] = wav_samples):
        self.options = options
        self.loader = loader
        self.decoder = decoder
        self.model = None
        self.lock = threading.Lock()

    def load(self) -> None:
        """Lo llama el precalentamiento al arrancar para que la primera pregunta no espere la carga."""
        with self.lock:
            if self.model is not None:
                return
            if self.options.model_dir is None or not self.options.model_dir.is_dir():
                raise TranscriptionUnavailable(f"faster-whisper model not found at {self.options.model_dir}")
            try:
                self.model = self.loader(self.options)
            except Exception as error:
                raise TranscriptionUnavailable(f"faster-whisper could not load: {error}") from error

    def transcribe(self, wav: bytes, time_budget_seconds: float) -> str:
        # ponytail: corre en el proceso y no se puede cortar a mitad; con audios de 15 s como máximo tarda pocos segundos.
        self.load()
        try:
            segments, _ = self.model.transcribe(self.decoder(wav), language=self.options.language,
                                                beam_size=self.options.beam_size, temperature=0,
                                                initial_prompt=self.options.prompt or None,
                                                condition_on_previous_text=False)
            text = " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as error:
            raise TranscriptionUnavailable(f"faster-whisper: {error}") from error
        if not text:
            raise NoSpeechDetected()
        return text
