"""Arma los objetos del servicio a partir de la configuración (raíz de composición)."""
from dataclasses import dataclass

from app.alerts.catalog import AlertCatalog
from app.alerts.package import AlertPackageBuilder
from app.config import Settings
from app.evaluation.grader import GroqGraderOptions, GroqRubricGrader
from app.evaluation.ollama_grader import OllamaGraderOptions, OllamaRubricGrader
from app.evaluation.rubric import Rubric
from app.evaluation.rubric_grader import RubricGrader
from app.evaluation.service import RoastEvaluationService
from app.feedback.cache import FeedbackCache
from app.feedback.prompt_builder import FeedbackPromptBuilder
from app.feedback.providers.base import FeedbackProvider
from app.feedback.providers.chain import ProviderChain
from app.feedback.providers.groq import GroqFeedbackProvider, GroqOptions
from app.feedback.providers.ollama import OllamaFeedbackProvider, OllamaOptions
from app.feedback.service import FeedbackService
from app.feedback.text_cleaner import FeedbackTextCleaner
from app.local_models import LocalModelPreloader, OllamaPreload
from app.net.bounded_http import BoundedHttpClient, HttpTimeout
from app.rag.chunk_filters import (
    ChunkFilter,
    DuplicateTextFilter,
    FilteredChunkSearch,
    PageQuotaFilter,
)
from app.rag.chunk_search import ChunkSearch, SemanticChunkSearch
from app.rag.citations import CitationResolver, load_document_sources
from app.rag.context_retriever import RagContextRetriever
from app.rag.database import Database
from app.rag.embeddings import OllamaEmbeddings
from app.rag.ingestion_service import RagIngestionService
from app.rag.pdf_catalog import PdfCatalog
from app.rag.pdf_reader import PdfPageReader
from app.rag.query_builder import RagQueryBuilder
from app.rag.schema import RagSchema
from app.rag.pdf_text_cleaner import PdfTextCleaner
from app.rag.sentence_splitter import CleaningTextSplitter, SentenceTextSplitter
from app.rag.text_splitter import CharacterTextSplitter, TextSplitter
from app.roast_reference import DevelopmentTimeRange
from app.voice.assembly import build_voice, voice_base_urls
from app.voice.messages import VoiceMessages
from app.voice.schema import VoiceSchema
from app.voice.service import VoiceAssistantService
from app.voice.transcription.faster_whisper import FasterWhisperTranscriber
from app.voice.speech.text_speech import TextSpeech

MILLIS_PER_SECOND = 1000


@dataclass(frozen=True)
class Services:
    feedback: FeedbackService
    ingestion: RagIngestionService
    feedback_cache: FeedbackCache
    schema: RagSchema
    # Asistente de voz; None en los tests que solo prueban la retroalimentación y la ingesta.
    voice: VoiceAssistantService | None = None
    voice_schema: VoiceSchema | None = None
    voice_messages: VoiceMessages | None = None
    voice_max_audio_bytes: int = 0
    voice_warm_up_seconds: float = 0.0
    # Paquete de alertas proactivas; usa la misma voz y el mismo caché de frases del asistente.
    alerts: AlertPackageBuilder | None = None
    alerts_package_timeout_seconds: float = 0.0
    evaluation: RoastEvaluationService | None = None
    # Lectura en voz alta de la nota y la retroalimentación; usa la misma cadena de voces del asistente.
    speech: TextSpeech | None = None
    preloader: LocalModelPreloader | None = None


def seconds(millis: int) -> float:
    return millis / MILLIS_PER_SECOND


def build_providers(settings: Settings, http: BoundedHttpClient) -> dict[str, FeedbackProvider]:
    return {
        "groq": GroqFeedbackProvider(http, GroqOptions(
            base_url=settings.groq_base_url, api_key=settings.groq_api_key, model=settings.groq_model,
            temperature=settings.groq_temperature, max_completion_tokens=settings.groq_max_completion_tokens,
            reasoning_effort=settings.groq_reasoning_effort,
            connect_timeout_seconds=seconds(settings.groq_connect_timeout_millis),
            read_timeout_seconds=seconds(settings.groq_read_timeout_millis))),
        "ollama": OllamaFeedbackProvider(http, OllamaOptions(
            base_url=settings.ollama_base_url, model=settings.ollama_model,
            keep_alive=settings.ollama_keep_alive_value, temperature=settings.ollama_temperature,
            num_predict=settings.ollama_num_predict, num_ctx=settings.ollama_num_ctx,
            connect_timeout_seconds=seconds(settings.ollama_connect_timeout_millis),
            read_timeout_seconds=seconds(settings.ollama_read_timeout_millis))),
    }


def provider_configuration(settings: Settings) -> str:
    models = {"groq": settings.groq_model, "ollama": settings.ollama_model}
    return ",".join(f"{name}:{models[name]}" for name in settings.feedback_provider_chain)


def build_http(settings: Settings) -> BoundedHttpClient:
    return BoundedHttpClient([settings.groq_base_url, settings.ollama_base_url, *voice_base_urls(settings)],
                             settings.http_max_response_bytes)


def build_database(settings: Settings, read_only: bool = False) -> Database:
    return Database(settings.db_url, settings.db_username, settings.db_password.get_secret_value(),
                    settings.db_connect_timeout_seconds, read_only)


def build_embeddings(settings: Settings, http: BoundedHttpClient) -> OllamaEmbeddings:
    return OllamaEmbeddings(http, settings.ollama_base_url, settings.rag_embedding_model,
                            settings.rag_embedding_dimensions,
                            HttpTimeout(seconds(settings.ollama_connect_timeout_millis),
                                        seconds(settings.ollama_read_timeout_millis)),
                            settings.ollama_keep_alive_value)


def build_citations(settings: Settings) -> CitationResolver:
    return CitationResolver(PdfCatalog(settings.rag_docs_dir), load_document_sources(settings.rag_document_titles_file),
                            settings.rag_citation_format)


def build_ingestion(settings: Settings, database: Database, embeddings: OllamaEmbeddings) -> RagIngestionService:
    return RagIngestionService(database, settings.rag_vector_table, settings.rag_docs_dir, PdfPageReader(),
                               build_text_splitter(settings), embeddings, settings.rag_embedding_batch_size)


def build_text_splitter(settings: Settings) -> TextSplitter:
    if settings.rag_text_splitter == "sentences":
        return CleaningTextSplitter(
            PdfTextCleaner(settings.rag_repeated_line_page_ratio),
            SentenceTextSplitter(settings.rag_chunk_size_chars, settings.rag_chunk_overlap_chars,
                                 settings.rag_min_chunk_chars))
    return CharacterTextSplitter(settings.rag_chunk_size_chars, settings.rag_chunk_overlap_chars)


def build_chunk_search(settings: Settings, database: Database, embeddings: OllamaEmbeddings) -> ChunkSearch:
    """La misma búsqueda la usan la retroalimentación y la evaluación del RAG."""
    search = SemanticChunkSearch(database, settings.rag_vector_table, embeddings)
    filters = build_chunk_filters(settings)
    return FilteredChunkSearch(search, filters, settings.rag_candidate_pool) if filters else search


def build_chunk_filters(settings: Settings) -> list[ChunkFilter]:
    filters: list[ChunkFilter] = []
    if settings.rag_deduplicate_chunks:
        filters.append(DuplicateTextFilter())
    if settings.rag_max_chunks_per_page > 0:
        filters.append(PageQuotaFilter(settings.rag_max_chunks_per_page))
    return filters


def build_evaluation(settings: Settings, http: BoundedHttpClient) -> RoastEvaluationService | None:
    """Con EVALUATION_PROVIDER=none no hay servicio y la ruta /evaluation no existe."""
    if settings.evaluation_provider == "none":
        return None
    return RoastEvaluationService(Rubric.from_file(settings.evaluation_rubric_file), build_grader(settings, http))


def build_grader(settings: Settings, http: BoundedHttpClient) -> RubricGrader:
    if settings.evaluation_provider == "ollama":
        return OllamaRubricGrader(http, OllamaGraderOptions(
            base_url=settings.ollama_base_url, model=settings.ollama_model,
            keep_alive=settings.ollama_keep_alive_value, temperature=settings.evaluation_ollama_temperature,
            seed=settings.evaluation_ollama_seed, num_predict=settings.evaluation_ollama_num_predict,
            num_ctx=settings.ollama_num_ctx, connect_timeout_seconds=seconds(settings.ollama_connect_timeout_millis),
            read_timeout_seconds=seconds(settings.evaluation_ollama_read_timeout_millis)))
    return GroqRubricGrader(
        http, GroqGraderOptions(
            base_url=settings.groq_base_url, api_key=settings.groq_api_key, model=settings.evaluation_groq_model,
            temperature=settings.evaluation_groq_temperature, seed=settings.evaluation_groq_seed,
            max_completion_tokens=settings.evaluation_groq_max_completion_tokens,
            reasoning_effort=settings.evaluation_groq_reasoning_effort,
            connect_timeout_seconds=seconds(settings.groq_connect_timeout_millis),
            read_timeout_seconds=seconds(settings.evaluation_groq_read_timeout_millis)))


def uses_ollama_llm(settings: Settings) -> bool:
    return ("ollama" in settings.feedback_provider_chain or settings.voice_answer_provider == "ollama"
            or settings.evaluation_provider == "ollama")


def build_preloader(settings: Settings, http: BoundedHttpClient, embeddings: OllamaEmbeddings,
                    voice: VoiceAssistantService) -> LocalModelPreloader:
    ollama = OllamaPreload(
        settings.ollama_base_url, settings.ollama_model, settings.ollama_keep_alive_value, settings.ollama_num_ctx,
        HttpTimeout(seconds(settings.ollama_connect_timeout_millis), seconds(settings.ollama_read_timeout_millis)),
    ) if uses_ollama_llm(settings) else None
    whisper = next((transcriber for transcriber in voice.pipeline.transcription.transcribers
                    if isinstance(transcriber, FasterWhisperTranscriber)), None)
    return LocalModelPreloader(http, ollama, embeddings, whisper)


def build_services(settings: Settings) -> Services:
    http = build_http(settings)
    database = build_database(settings)
    development_range = DevelopmentTimeRange(settings.rag_dtr_optimal_min, settings.rag_dtr_optimal_max)
    embeddings = build_embeddings(settings, http)
    providers = build_providers(settings, http)
    cache = FeedbackCache(settings.feedback_cache_ttl_seconds, settings.feedback_cache_max_entries)
    feedback = FeedbackService(
        RagContextRetriever(build_chunk_search(settings, database, embeddings),
                            RagQueryBuilder(development_range), settings.rag_top_k, build_citations(settings)),
        FeedbackPromptBuilder(development_range),
        ProviderChain([providers[name] for name in settings.feedback_provider_chain], FeedbackTextCleaner(),
                      seconds(settings.feedback_total_timeout_millis)),
        cache,
        provider_configuration(settings),
    )
    ingestion = build_ingestion(settings, database, embeddings)
    schema = RagSchema(database, settings.rag_vector_table, settings.rag_embedding_dimensions)
    voice = build_voice(settings, http, database, build_chunk_search(settings, database, embeddings),
                        build_citations(settings))
    alerts = AlertPackageBuilder(AlertCatalog.from_file(settings.alerts_catalog_file), voice.pipeline.phrases)
    return Services(feedback, ingestion, cache, schema, voice=voice, voice_schema=VoiceSchema(database),
                    voice_messages=voice.messages, voice_max_audio_bytes=settings.voice_max_audio_bytes,
                    voice_warm_up_seconds=seconds(settings.voice_total_timeout_millis), alerts=alerts,
                    alerts_package_timeout_seconds=seconds(settings.alerts_package_timeout_millis),
                    evaluation=build_evaluation(settings, http),
                    speech=TextSpeech(voice.pipeline.speech, settings.voice_speech_max_chars,
                                      settings.voice_speech_cache_max_entries,
                                      seconds(settings.voice_total_timeout_millis)),
                    preloader=build_preloader(settings, http, embeddings, voice))
