"""Arma el asistente de voz a partir de la configuración. Lo llama app/container.py."""
from pathlib import Path

from app.config import SERVICE_ROOT, Settings
from app.net.bounded_http import BoundedHttpClient
from app.rag.chunk_search import ChunkSearch
from app.rag.citations import CitationResolver
from app.rag.database import Database
from app.voice.analysis.base import QuestionAnalyzer, QuestionVocabulary
from app.voice.analysis.nltk_analyzer import NltkQuestionAnalyzer
from app.voice.analysis.spacy_analyzer import SpacyQuestionAnalyzer
from app.voice.answer.base import VoiceAnswerer
from app.voice.answer.figures import SupportedFigures
from app.voice.answer.grounding import AnswerGrounding, SpokenTextLimiter
from app.voice.answer.guide import load_roast_guide
from app.voice.answer.ollama import OllamaAnswerOptions, OllamaVoiceAnswerer
from app.voice.answer.prompt import VoiceAnswerPromptBuilder
from app.voice.answer.retriever import QuestionPassageRetriever
from app.voice.audio import WaveLimits, WaveValidator
from app.voice.history import VoiceExchangeRepository
from app.voice.limits import UserRequestLimiter
from app.voice.messages import VoiceMessages
from app.voice.service import VoiceAssistantService, VoicePipeline
from app.voice.silence import SilencePhraseFilter
from app.voice.speech.output import SpeechOutput
from app.voice.speech.phrase_cache import PhraseAudioCache
from app.voice.speech.piper import PiperOptions, PiperSynthesizer
from app.voice.state_answers import StateAnswerTexts, StateQuestionResponder, StateQuestions
from app.voice.transcription.faster_whisper import FasterWhisperOptions, FasterWhisperTranscriber
from app.voice.transcription.question import QuestionTranscription

MILLIS_PER_SECOND = 1000

def seconds(millis: int) -> float:
    return millis / MILLIS_PER_SECOND


def service_path(path: Path | None) -> Path | None:
    """Las rutas relativas de la configuración (Piper) se toman desde la carpeta IA/."""
    if path is None:
        return None
    return path if path.is_absolute() else SERVICE_ROOT / path


def build_transcriber(settings: Settings) -> FasterWhisperTranscriber:
    return FasterWhisperTranscriber(FasterWhisperOptions(
        model_dir=service_path(settings.faster_whisper_model_dir), compute_type=settings.faster_whisper_compute_type,
        cpu_threads=settings.faster_whisper_cpu_threads, beam_size=settings.faster_whisper_beam_size,
        language=settings.faster_whisper_language, prompt=settings.faster_whisper_prompt))


def build_synthesizer(settings: Settings) -> PiperSynthesizer:
    return PiperSynthesizer(PiperOptions(
        executable=service_path(settings.piper_executable), model=service_path(settings.piper_model),
        length_scale=settings.piper_length_scale, timeout_seconds=seconds(settings.piper_timeout_millis),
        max_audio_bytes=settings.voice_max_output_audio_bytes))


def voice_signature(settings: Settings) -> str:
    """Identifica la voz configurada: si cambia, el audio guardado de las frases fijas se regenera."""
    piper_model = service_path(settings.piper_model)
    return ":".join(["piper", piper_model.name if piper_model else "", f"{settings.piper_length_scale:.2f}"])


def build_answerer(settings: Settings, http: BoundedHttpClient) -> VoiceAnswerer:
    return OllamaVoiceAnswerer(http, OllamaAnswerOptions(
        base_url=settings.ollama_base_url, model=settings.ollama_model,
        keep_alive=settings.ollama_keep_alive_value, temperature=settings.ollama_voice_temperature,
        num_predict=settings.ollama_voice_num_predict, num_ctx=settings.ollama_num_ctx,
        connect_timeout_seconds=seconds(settings.ollama_connect_timeout_millis),
        read_timeout_seconds=seconds(settings.ollama_read_timeout_millis), num_thread=settings.ollama_num_thread))


def build_question_analyzer(settings: Settings) -> QuestionAnalyzer | None:
    if settings.question_analyzer == "none":
        return None
    vocabulary = QuestionVocabulary.from_file(settings.question_vocabulary_file)
    if settings.question_analyzer == "spacy":
        return SpacyQuestionAnalyzer(settings.question_spacy_model, vocabulary)
    return NltkQuestionAnalyzer(settings.question_nltk_language, vocabulary)


def build_state_responder(settings: Settings) -> StateQuestionResponder | None:
    if not settings.state_answers_enabled or settings.question_analyzer == "none":
        return None
    return StateQuestionResponder(StateQuestions.from_file(settings.state_questions_file),
                                  StateAnswerTexts.from_file(settings.state_answers_file),
                                  SupportedFigures(settings.voice_figure_tolerance))


def build_voice(settings: Settings, http: BoundedHttpClient, database: Database, chunk_search: ChunkSearch,
                citations: CitationResolver) -> VoiceAssistantService:
    messages = VoiceMessages.from_file(settings.voice_messages_file)
    speech = SpeechOutput(build_synthesizer(settings))
    pipeline = VoicePipeline(
        validator=WaveValidator(WaveLimits(settings.voice_input_sample_rate_hz, settings.voice_min_audio_millis,
                                           settings.voice_max_audio_seconds, settings.voice_max_audio_bytes)),
        limiter=UserRequestLimiter(settings.voice_max_concurrent_per_user, settings.voice_max_questions_per_minute),
        transcription=QuestionTranscription(build_transcriber(settings),
                                            SilencePhraseFilter.from_file(settings.voice_silence_phrases_file),
                                            settings.voice_max_transcript_chars),
        retriever=QuestionPassageRetriever(chunk_search, citations, settings.voice_rag_top_k),
        prompt_builder=VoiceAnswerPromptBuilder(settings.voice_answer_max_sentences,
                                                load_roast_guide(settings.voice_roast_guide_file,
                                                                 settings.voice_guide_max_chars)),
        answerer=build_answerer(settings, http),
        grounding=AnswerGrounding(messages.abstention, SpokenTextLimiter(settings.voice_answer_max_sentences,
                                                                         settings.voice_answer_max_chars),
                                  SupportedFigures(settings.voice_figure_tolerance)),
        speech=speech,
        phrases=PhraseAudioCache(speech, settings.voice_audio_cache_dir, voice_signature(settings)),
        history=VoiceExchangeRepository(database),
        analyzer=build_question_analyzer(settings),
        state_responder=build_state_responder(settings),
    )
    return VoiceAssistantService(pipeline, messages, settings.voice_history_turns,
                                 seconds(settings.voice_total_timeout_millis))
