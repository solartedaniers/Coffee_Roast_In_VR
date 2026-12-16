"""Coordina la pregunta por voz: audio → texto → fuentes y estado del tueste → respuesta → voz."""
import json
import logging
import threading
import time
from dataclasses import dataclass

from app.rag.citations import Citation
from app.voice.analysis.base import QuestionAnalysis, QuestionAnalyzer
from app.voice.answer.base import AnswerUnavailable, VoiceAnswerer
from app.voice.answer.grounding import AnswerGrounding
from app.voice.answer.prompt import ConversationTurn, VoiceAnswerPromptBuilder
from app.voice.answer.retriever import QuestionPassageRetriever
from app.voice.audio import WaveValidator
from app.voice.contracts import AnswerStatus, VoiceQuestionContext
from app.voice.deadline import Deadline
from app.voice.history import VoiceExchange, VoiceExchangeRepository
from app.voice.limits import UserRequestLimiter
from app.voice.messages import VoiceMessages
from app.voice.speech.base import SynthesizedAudio
from app.voice.speech.output import SpeechOutput
from app.voice.speech.phrase_cache import PhraseAudioCache
from app.voice.state_answers import StateAnswer, StateQuestionResponder
from app.voice.transcription.base import TranscriptionUnavailable
from app.voice.transcription.question import QuestionTranscription

log = logging.getLogger(__name__)
MILLIS_PER_SECOND = 1000


class StepTimes:
    """Milisegundos de cada paso, para medir la latencia real desde la respuesta."""

    def __init__(self, clock):
        self.clock = clock
        self.started_at = clock()
        self.millis: dict[str, int] = {}

    def measure(self, step: str, since: float) -> float:
        now = self.clock()
        self.millis[step] = self.millis.get(step, 0) + round((now - since) * MILLIS_PER_SECOND)
        return now

    def total(self) -> int:
        return round((self.clock() - self.started_at) * MILLIS_PER_SECOND)


@dataclass(frozen=True)
class VoiceAnswer:
    status: AnswerStatus
    question: str | None
    text: str
    citations: list[Citation]
    audio: SynthesizedAudio | None
    transcription_provider: str | None
    answer_provider: str | None
    step_millis: dict[str, int]
    total_millis: int


@dataclass(frozen=True)
class VoicePipeline:
    validator: WaveValidator
    limiter: UserRequestLimiter
    transcription: QuestionTranscription
    retriever: QuestionPassageRetriever
    prompt_builder: VoiceAnswerPromptBuilder
    answerer: VoiceAnswerer
    grounding: AnswerGrounding
    speech: SpeechOutput
    phrases: PhraseAudioCache
    history: VoiceExchangeRepository
    analyzer: QuestionAnalyzer | None = None
    # Solo funciona con analyzer: responde con roastState las preguntas simples del estado del tueste.
    state_responder: StateQuestionResponder | None = None


class VoiceAssistantService:
    def __init__(self, pipeline: VoicePipeline, messages: VoiceMessages, history_turns: int,
                 total_timeout_seconds: float, clock=time.monotonic):
        self.pipeline = pipeline
        self.messages = messages
        self.history_turns = history_turns
        self.total_timeout_seconds = total_timeout_seconds
        self.clock = clock
        # Listo salvo mientras corre el arranque en segundo plano (start_warming → finish_warming).
        self.ready = threading.Event()
        self.ready.set()

    def start_warming(self) -> None:
        self.ready.clear()

    def finish_warming(self) -> None:
        self.ready.set()

    def warm_up(self, seconds: float) -> None:
        """Deja listo el audio de las frases fijas; primero la de "preparando", que se usa durante el arranque."""
        self.pipeline.phrases.warm([self.messages.warming_up, self.messages.unavailable, self.messages.abstention],
                                   seconds)

    def ask(self, context: VoiceQuestionContext, wav: bytes) -> VoiceAnswer:
        """Lanza VoiceRequestError por el audio o los límites; cualquier falla del proveedor responde la
        frase fija, para que el jugador nunca se quede sin respuesta."""
        self.pipeline.validator.validate(wav)
        with self.pipeline.limiter.admit(context.user_id):
            answer = self._answer(context, wav) if self.ready.is_set() else self._warming_up()
        self._save(context, answer)
        return answer

    def _answer(self, context: VoiceQuestionContext, wav: bytes) -> VoiceAnswer:
        pipeline = self.pipeline
        deadline = Deadline(self.total_timeout_seconds, self.clock)
        times = StepTimes(self.clock)
        step = self.clock()
        try:
            transcript = pipeline.transcription.transcribe(wav, deadline)
        except TranscriptionUnavailable as error:
            log.warning("Voice question without transcription: %s", error)
            return self._unavailable(None, None, times, step, "transcription", deadline)
        step = times.measure("transcription", step)
        direct = self._state_answer(self._analyze(transcript.text), context)
        if direct is not None:
            step = times.measure("answer", step)
            audio = pipeline.speech.speak(direct.text, deadline)
            times.measure("speech", step)
            return VoiceAnswer(AnswerStatus.ANSWERED, transcript.text, direct.text, [], audio, transcript.provider,
                               pipeline.state_responder.name, times.millis, times.total())

        passages = pipeline.retriever.find(transcript.text)
        prompt = pipeline.prompt_builder.build(transcript.text, context.roast_state, context.knowledge_level,
                                               passages, self._history(context))
        step = times.measure("retrieval", step)

        if deadline.expired:
            return self._unavailable(transcript.text, transcript.provider, times, step, "answer", deadline)
        try:
            model_answer = pipeline.answerer.answer(prompt, deadline.remaining())
        except AnswerUnavailable as error:
            log.warning("Voice answer unavailable: %s", error)
            return self._unavailable(transcript.text, transcript.provider, times, step, "answer", deadline)
        grounded = pipeline.grounding.ground(model_answer, prompt)
        step = times.measure("answer", step)

        if grounded.status is AnswerStatus.ABSTAINED:
            audio = pipeline.phrases.get(grounded.text, deadline)
        else:
            audio = pipeline.speech.speak(grounded.text, deadline)
        times.measure("speech", step)
        return VoiceAnswer(grounded.status, transcript.text, grounded.text, grounded.citations, audio,
                           transcript.provider, pipeline.answerer.name, times.millis, times.total())

    def _analyze(self, question: str) -> QuestionAnalysis | None:
        """Va al log para medirlo; si falla, la pregunta sigue al RAG y al modelo como si no hubiera analizador."""
        analyzer = self.pipeline.analyzer
        if analyzer is None:
            return None
        started = self.clock()
        try:
            analysis = analyzer.analyze(question)
        except Exception as error:
            log.warning("Question analysis with %s failed: %s", analyzer.name, error)
            return None
        log.info("Question analysis %s", json.dumps({
            "analyzer": analysis.analyzer, "question": question, "topics": analysis.topics,
            "followup": analysis.is_followup, "figures": [[figure.value, figure.unit] for figure in analysis.figures],
            "keywords": analysis.keywords, "lemmas": analysis.lemmas,
            "millis": round((self.clock() - started) * MILLIS_PER_SECOND)}, ensure_ascii=False))
        return analysis

    def _state_answer(self, analysis: QuestionAnalysis | None, context: VoiceQuestionContext) -> StateAnswer | None:
        responder = self.pipeline.state_responder
        if analysis is None or responder is None:
            return None
        try:
            answer = responder.respond(analysis, self.pipeline.analyzer, context.roast_state)
        except Exception as error:
            log.warning("State answer failed, asking the model instead: %s", error)
            return None
        if answer is not None:
            log.info("Answered from the roast state: %s", answer.intent)
        return answer

    def _warming_up(self) -> VoiceAnswer:
        """Sin transcribir ni llamar al modelo: mientras cargan los modelos y la voz, la CPU no da para más."""
        times = StepTimes(self.clock)
        step = self.clock()
        audio = self.pipeline.phrases.get(self.messages.warming_up, Deadline(self.total_timeout_seconds, self.clock))
        times.measure("speech", step)
        return VoiceAnswer(AnswerStatus.UNAVAILABLE, None, self.messages.warming_up, [], audio, None, None,
                           times.millis, times.total())

    def _unavailable(self, question: str | None, transcription_provider: str | None, times: StepTimes,
                     step: float, failed_step: str, deadline: Deadline) -> VoiceAnswer:
        step = times.measure(failed_step, step)
        audio = self.pipeline.phrases.get(self.messages.unavailable, deadline)
        times.measure("speech", step)
        return VoiceAnswer(AnswerStatus.UNAVAILABLE, question, self.messages.unavailable, [], audio,
                           transcription_provider, None, times.millis, times.total())

    def _history(self, context: VoiceQuestionContext) -> list[ConversationTurn]:
        try:
            return self.pipeline.history.recent_answered(context.user_id, context.roast_attempt_id,
                                                         self.history_turns)
        except Exception as error:
            log.warning("Could not read the voice history, answering without it: %s", error)
            return []

    def _save(self, context: VoiceQuestionContext, answer: VoiceAnswer) -> None:
        try:
            self.pipeline.history.save(VoiceExchange(
                context.user_id, context.roast_attempt_id, answer.question, answer.text, answer.status,
                answer.citations, answer.transcription_provider, answer.answer_provider,
                answer.audio.provider if answer.audio else None, answer.total_millis))
        except Exception as error:
            log.warning("Could not save the voice exchange: %s", error)
