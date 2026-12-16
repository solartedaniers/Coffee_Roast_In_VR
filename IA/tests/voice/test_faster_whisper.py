import io
import wave
from array import array
from types import SimpleNamespace

import pytest

from app.voice.transcription.base import NoSpeechDetected, TranscriptionUnavailable
from app.voice.transcription.faster_whisper import FasterWhisperOptions, FasterWhisperTranscriber, wav_samples


def pcm16_wav(samples=(0, 16384, -32768)) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(16_000)
        target.writeframes(b"".join(sample.to_bytes(2, "little", signed=True) for sample in samples))
    return out.getvalue()


WAV = pcm16_wav()


def stdlib_samples(wav: bytes) -> list[float]:
    with wave.open(io.BytesIO(wav)) as source:
        return [sample / 32768 for sample in array("h", source.readframes(source.getnframes()))]


class FakeModel:
    def __init__(self, texts=(" ¿Cuándo bajo", "el gas? "), error=None):
        self.texts, self.error, self.calls = texts, error, []

    def transcribe(self, audio, **options):
        self.calls.append((list(audio), options))
        if self.error:
            raise self.error
        return (SimpleNamespace(text=text) for text in self.texts), None


def transcriber(tmp_path, model, model_dir="model"):
    loads = []

    def loader(options):
        loads.append(options)
        return model

    options = FasterWhisperOptions(model_dir=tmp_path / model_dir if model_dir else None, compute_type="int8",
                                   cpu_threads=4, beam_size=1, language="es", prompt="Tueste de café.")
    (tmp_path / "model").mkdir(exist_ok=True)
    return FasterWhisperTranscriber(options, loader, stdlib_samples), loads


def test_transcribes_in_spanish_and_loads_the_model_once(tmp_path):
    model = FakeModel()
    whisper, loads = transcriber(tmp_path, model)

    assert whisper.transcribe(WAV, 5) == "¿Cuándo bajo el gas?"
    whisper.transcribe(WAV, 5)

    assert len(loads) == 1
    audio, options = model.calls[0]
    assert audio == [0.0, 0.5, -1.0]
    assert options == {"language": "es", "beam_size": 1, "temperature": 0, "initial_prompt": "Tueste de café.",
                       "condition_on_previous_text": False}


def test_reports_silence_when_nothing_was_recognized(tmp_path):
    whisper, _ = transcriber(tmp_path, FakeModel(texts=[" "]))

    with pytest.raises(NoSpeechDetected):
        whisper.transcribe(WAV, 5)


@pytest.mark.parametrize("model_dir", [None, "missing"])
def test_never_downloads_a_missing_model(tmp_path, model_dir):
    whisper, loads = transcriber(tmp_path, FakeModel(), model_dir)

    with pytest.raises(TranscriptionUnavailable, match="not found"):
        whisper.transcribe(WAV, 5)
    assert loads == []


def test_reports_a_failed_transcription_so_the_chain_tries_the_next(tmp_path):
    whisper, _ = transcriber(tmp_path, FakeModel(error=RuntimeError("bad audio")))

    with pytest.raises(TranscriptionUnavailable, match="bad audio"):
        whisper.transcribe(WAV, 5)


def test_passes_the_pcm16_samples_normalized_without_pyav():
    numpy = pytest.importorskip("numpy")

    samples = wav_samples(WAV)

    assert samples.dtype == numpy.float32 and samples.tolist() == [0.0, 0.5, -1.0]
