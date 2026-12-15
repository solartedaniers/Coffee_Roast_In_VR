"""Endpoints que usa el backend. El contrato es el mismo del servicio en Java."""
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, File, Form, Header, Request, Response, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.alerts.package import etag_matches
from app.container import Services
from app.domain import KnowledgeLevel
from app.voice.deadline import Deadline
from app.evaluation.contracts import EvaluationRequest, EvaluationResponse
from app.evaluation.rubric_grader import GradingUnavailable
from app.contracts import FeedbackResponse, RagIngestionSummaryResponse, RoastFeedbackRequest
from app.voice.contracts import (
    SpeechRequest,
    SpeechResponse,
    VoiceAnswerResponse,
    VoiceErrorResponse,
    VoiceQuestionContext,
)
from app.voice.errors import VoiceErrorCode, VoiceRequestError
from app.voice.response_mapper import to_audio_response, to_response
from app.voice.speech.text_speech import SpeechTextRejected

log = logging.getLogger(__name__)


def build_router(services: Services) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    @router.post("/feedback", response_model=FeedbackResponse)
    def generate_feedback(request: RoastFeedbackRequest) -> FeedbackResponse:
        return FeedbackResponse(feedback=services.feedback.generate_feedback(request))

    # Lo llama el backend desde POST /api/v1/admin/rag/ingest, donde se valida que sea ADMIN.
    @router.post("/rag/ingest", response_model=RagIngestionSummaryResponse)
    def ingest() -> RagIngestionSummaryResponse:
        summary = services.ingestion.ingest_all()
        if summary.files_ingested or summary.files_reingested:
            # Con material nuevo, la retroalimentación guardada ya no refleja el contexto actual.
            services.feedback_cache.clear()
        return summary

    if services.voice is not None:
        voice, max_audio_bytes = services.voice, services.voice_max_audio_bytes

        # Lo llama el backend desde POST /api/v1/roasting/assistant/questions con el usuario ya autenticado.
        @router.post("/voice/questions", response_model=VoiceAnswerResponse)
        def ask_by_voice(audio: UploadFile = File(...), context: str = Form(...)) -> VoiceAnswerResponse:
            try:
                question_context = VoiceQuestionContext.model_validate_json(context)
            except ValidationError:
                raise VoiceRequestError(VoiceErrorCode.CONTEXT_INVALID) from None
            # Se lee un byte de más para saber si se pasó del límite sin cargar archivos enormes.
            wav = audio.file.read(max_audio_bytes + 1)
            return to_response(voice.ask(question_context, wav))

    if services.speech is not None:
        speech = services.speech

        # Lo llama el backend desde POST /api/v1/roasting/sessions/{id}/feedback/speech con el texto ya armado.
        @router.post("/voice/speech", response_model=SpeechResponse)
        def speak(request: SpeechRequest) -> SpeechResponse:
            try:
                audio = speech.speak(request.text)
            except SpeechTextRejected:
                raise VoiceRequestError(VoiceErrorCode.SPEECH_TEXT_INVALID) from None
            if audio is None:
                raise VoiceRequestError(VoiceErrorCode.SPEECH_UNAVAILABLE)
            return SpeechResponse(audio=to_audio_response(audio), provider=audio.provider)

    if services.alerts is not None:
        alerts, package_seconds = services.alerts, services.alerts_package_timeout_seconds

        # Lo llama el backend desde GET /api/v1/roasting/assistant/alerts con el nivel del jugador.
        @router.get("/alerts/package")
        def alert_package(level: KnowledgeLevel | None = None,
                          if_none_match: str | None = Header(default=None)) -> Response:
            package = alerts.build(level, Deadline(package_seconds))
            headers = {"ETag": package.etag}
            if etag_matches(if_none_match, package.etag):
                return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
            return Response(content=package.body, media_type="application/json", headers=headers)

    if services.evaluation is not None:
        evaluation = services.evaluation

        # Lo llama el backend en segundo plano después de guardar la sesión; con 503 reintenta más tarde.
        @router.post("/evaluation", response_model=EvaluationResponse)
        def evaluate(request: EvaluationRequest) -> EvaluationResponse | JSONResponse:
            try:
                return evaluation.evaluate(request)
            except GradingUnavailable as error:
                log.warning("Could not grade the roast: %s", error)
                return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                                    content={"detail": "Evaluation unavailable"})

    return router


def warm_up(services: Services) -> None:
    """Primero las frases fijas del asistente, después los modelos locales y al final las frases de las alertas.

    Hasta terminar, la voz responde la frase de "preparando": una pregunta en medio del arranque compite por la
    CPU con la carga de los modelos y con Piper, y no alcanza a responder a tiempo."""
    try:
        if services.voice is not None:
            services.voice.warm_up(services.voice_warm_up_seconds)
        if services.preloader is not None:
            services.preloader.preload()
        if services.alerts is not None:
            services.alerts.warm_up(services.voice_warm_up_seconds)
    finally:
        if services.voice is not None:
            services.voice.finish_warming()


def create_app(services: Services, ensure_schema: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if ensure_schema:
            try:
                services.schema.ensure()
            except Exception as error:
                # Igual que en Java el RAG es opcional: sin base, la retroalimentación sigue sin contexto.
                log.warning("Could not prepare the RAG tables: %s", error)
            if services.voice_schema is not None:
                try:
                    services.voice_schema.ensure()
                except Exception as error:
                    log.warning("Could not prepare the voice assistant tables: %s", error)
        if services.voice is not None or services.alerts is not None or services.preloader is not None:
            # En segundo plano para no demorar el arranque mientras cargan los modelos y la voz.
            if services.voice is not None:
                services.voice.start_warming()
            threading.Thread(target=warm_up, args=(services,), daemon=True).start()
        yield

    app = FastAPI(title="Toasted VR AI", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def bad_request(request: Request, error: RequestValidationError) -> JSONResponse:
        # Spring respondía 400 (no 422) ante un JSON mal formado o con valores inválidos.
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content={"detail": "Invalid request body"})

    @app.exception_handler(VoiceRequestError)
    async def voice_request_error(request: Request, error: VoiceRequestError) -> JSONResponse:
        body = VoiceErrorResponse(code=error.code.value, message=services.voice_messages.error(error.code))
        return JSONResponse(status_code=error.http_status, content=body.model_dump(by_alias=True))

    app.include_router(build_router(services))
    return app
