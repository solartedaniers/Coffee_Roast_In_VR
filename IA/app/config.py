from functools import lru_cache
from typing import Literal
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Configuración del servicio. Cada campo se lee de la variable de entorno con su mismo nombre."""

    model_config = SettingsConfigDict(
        env_file=SERVICE_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ai_server_address: str = "127.0.0.1"
    ai_server_port: int = Field(default=8082, ge=1, le=65535)

    db_url: str = "jdbc:postgresql://localhost:5433/toasted_vr_db"
    db_username: str = "toasted_vr_user"
    db_password: SecretStr = SecretStr("")
    db_connect_timeout_seconds: int = Field(default=5, gt=0)

    ollama_base_url: str = "http://localhost:11434"
    # Un solo modelo para retroalimentación, voz y rúbrica: dos modelos a la vez no caben en un equipo de 8 GB.
    ollama_model: str = Field(default="phi4-mini", validation_alias=AliasChoices("OLLAMA_MODEL", "OLLAMA_FEEDBACK_MODEL"))
    # El mismo contexto en todas las llamadas: si cambia entre peticiones Ollama recarga el modelo.
    ollama_num_ctx: int = Field(default=2_048, gt=0)
    # Cuántas generaciones (retroalimentación, voz y rúbrica) entran a Ollama a la vez; las demás esperan su turno
    # dentro de su propio tiempo límite. Sin GPU, dos a la vez se reparten la CPU y las dos tardan el doble.
    ollama_max_concurrent: int = Field(default=1, ge=1)
    # Núcleos que usa Ollama para generar; 0 deja que use todos. En un equipo débil, dejar uno o dos libres
    # ayuda a que el navegador no se trabe mientras phi4-mini redacta.
    ollama_num_thread: int = Field(default=0, ge=0)
    ollama_connect_timeout_millis: int = Field(default=5_000, gt=0)
    ollama_read_timeout_millis: int = Field(default=120_000, gt=0)
    # -1 lo deja cargado mientras Ollama corra; también aplica al modelo de embeddings.
    ollama_keep_alive: str = "-1"
    ollama_temperature: float = Field(default=0.4, ge=0)
    ollama_num_predict: int = Field(default=240, gt=0)

    # Tiempo total para redactarla; debe ser menor que AI_SERVICE_FEEDBACK_READ_TIMEOUT_MILLIS del backend.
    feedback_total_timeout_millis: int = Field(default=125_000, gt=0)
    feedback_cache_ttl_seconds: int = Field(default=86_400, ge=0)
    feedback_cache_max_entries: int = Field(default=500, ge=0)

    rag_embedding_model: str = "nomic-embed-text"
    rag_embedding_dimensions: int = Field(default=768, gt=0)
    rag_embedding_batch_size: int = Field(default=32, gt=0)
    rag_vector_table: str = "rag_document_chunks"
    rag_docs_dir: Path = SERVICE_ROOT / "rag-docs"
    # Autor, año y título de cada PDF para las citas: {"archivo.pdf": {"authors", "year", "title"}}.
    rag_document_titles_file: Path = SERVICE_ROOT / "rag-docs" / "document_titles.json"
    rag_citation_format: str = "{authors} ({year}). {title}"
    rag_top_k: int = Field(default=4, gt=0)
    rag_chunk_size_chars: int = Field(default=500, gt=0)
    rag_chunk_overlap_chars: int = Field(default=100, ge=0)
    # "characters": ventana por caracteres de siempre. "sentences": limpia el PDF y junta frases
    # completas. Cambiarlo exige reindexar.
    rag_text_splitter: Literal["characters", "sentences"] = "sentences"
    rag_min_chunk_chars: int = Field(default=80, ge=0)
    # Una línea que aparece en esta fracción de las páginas de un PDF se trata como encabezado.
    rag_repeated_line_page_ratio: float = Field(default=0.5, gt=0, le=1)
    # Filtros sobre lo recuperado (medidos en IA/eval/results/06). 0 o false los apaga.
    rag_deduplicate_chunks: bool = True
    rag_max_chunks_per_page: int = Field(default=1, ge=0)
    # Candidatos que se piden antes de filtrar, para que queden top_k después de los filtros.
    rag_candidate_pool: int = Field(default=20, gt=0)
    # Development Time Ratio óptimo para cafés de altura de Nariño. Solo describe la
    # desviación en la búsqueda del RAG; no afecta el puntaje ni la fase del tueste.
    rag_dtr_optimal_min: float = 0.18
    rag_dtr_optimal_max: float = 0.22

    http_max_response_bytes: int = Field(default=1_048_576, gt=0)

    # Asistente de voz. El audio de entrada es WAV PCM16 mono a esta frecuencia.
    voice_input_sample_rate_hz: int = Field(default=16_000, gt=0)
    voice_min_audio_millis: int = Field(default=300, gt=0)
    voice_max_audio_seconds: int = Field(default=15, gt=0)
    voice_max_audio_bytes: int = Field(default=600_000, gt=0)
    voice_max_output_audio_bytes: int = Field(default=3_000_000, gt=0)
    voice_max_concurrent_per_user: int = Field(default=1, gt=0)
    voice_max_questions_per_minute: int = Field(default=6, gt=0)
    # Debe ser menor que AI_SERVICE_VOICE_READ_TIMEOUT_MILLIS del backend.
    voice_total_timeout_millis: int = Field(default=25_000, gt=0)
    voice_messages_file: Path = SERVICE_ROOT / "config" / "voice_messages.json"
    voice_roast_guide_file: Path = SERVICE_ROOT / "config" / "roast_guide.json"
    voice_silence_phrases_file: Path = SERVICE_ROOT / "config" / "whisper_silence_phrases.json"
    voice_audio_cache_dir: Path = SERVICE_ROOT / "voice-cache"
    # Análisis de la pregunta en modo sombra (solo al log, la respuesta no cambia): none, spacy o nltk.
    question_analyzer: Literal["none", "spacy", "nltk"] = "none"
    question_vocabulary_file: Path = SERVICE_ROOT / "config" / "question_vocabulary.json"
    question_spacy_model: str = "es_core_news_sm"
    question_nltk_language: str = "spanish"
    # Con un analizador elegido, responde sin el modelo las preguntas simples del estado ("¿cuánto llevo?").
    state_answers_enabled: bool = True
    state_questions_file: Path = SERVICE_ROOT / "config" / "state_questions.json"
    state_answers_file: Path = SERVICE_ROOT / "config" / "state_answers.json"
    # Lectura en voz alta de la nota y la retroalimentación al terminar el tueste en Unity. Con el tope de
    # audio de salida (3 MB, unos 68 s a 22 kHz) caben de sobra 700 caracteres.
    voice_speech_max_chars: int = Field(default=700, gt=0)
    # Solo en memoria: el mismo tueste pedido otra vez no gasta caracteres, y el disco no crece por tueste.
    voice_speech_cache_max_entries: int = Field(default=20, ge=0)

    voice_max_transcript_chars: int = Field(default=500, gt=0)
    # Whisper local (extra opcional "local-voice"). La carpeta del modelo se descarga una vez a mano.
    faster_whisper_model_dir: Path | None = Path("voice-runtime/faster-whisper-small")
    faster_whisper_compute_type: str = "int8"
    # 0 deja que CTranslate2 elija según los núcleos del equipo.
    faster_whisper_cpu_threads: int = Field(default=0, ge=0)
    faster_whisper_beam_size: int = Field(default=1, gt=0)
    faster_whisper_language: str = "es"
    # Vocabulario para que Whisper escriba bien los términos del tueste (máximo 224 tokens).
    faster_whisper_prompt: str = (
        "Preguntas sobre el tueste de café: primer crack, first crack, temperatura de carga, "
        "tiempo de desarrollo, reacción de Maillard, secado, tambor, gas.")

    # La respuesta hablada la redacta OLLAMA_MODEL con poca temperatura para no salirse de la evidencia.
    ollama_voice_temperature: float = Field(default=0.2, ge=0)
    # Tope de la respuesta JSON de Ollama; si se corta, el JSON queda inválido y se responde la frase fija.
    ollama_voice_num_predict: int = Field(default=300, gt=0)
    voice_rag_top_k: int = Field(default=2, gt=0)
    # 0 manda la guía completa; con un número, solo las frases completas que caben en esos caracteres.
    voice_guide_max_chars: int = Field(default=250, ge=0)
    voice_history_turns: int = Field(default=2, ge=0)
    voice_answer_max_sentences: int = Field(default=3, gt=0)
    voice_answer_max_chars: int = Field(default=450, gt=0)
    # Diferencia máxima entre una cifra de la respuesta y la de la evidencia (redondeos como 198.4 → 198).
    voice_figure_tolerance: float = Field(default=0.5, ge=0)

    # Rutas relativas a IA/; voice-runtime/ no se sube a git (ver README).
    piper_executable: Path | None = Path("voice-runtime/piper/piper.exe")
    piper_model: Path | None = Path("voice-runtime/voices/es_MX-claude-high.onnx")
    piper_length_scale: float = Field(default=1.0, gt=0)
    piper_timeout_millis: int = Field(default=8_000, gt=0)

    # Reglas, frases por nivel y política del canal de voz de las alertas proactivas.
    alerts_catalog_file: Path = SERVICE_ROOT / "config" / "proactive_alerts.json"
    # Tiempo para sintetizar las frases que falten al pedir un paquete; debe ser menor que
    # AI_SERVICE_ALERTS_READ_TIMEOUT_MILLIS del backend. Lo que no alcance va con audio null.
    alerts_package_timeout_millis: int = Field(default=20_000, gt=0)

    # Calificación de las decisiones del jugador con la rúbrica. Corre en segundo plano desde el backend,
    # por eso espera más que la retroalimentación. Sin respaldo: otro modelo daría otra nota.
    evaluation_rubric_file: Path = SERVICE_ROOT / "config" / "roast_rubric.json"
    # none apaga la calificación con IA: el backend recibe 404, la marca como no disponible y vale la nota de reglas.
    evaluation_provider: Literal["ollama", "none"] = "none"
    evaluation_ollama_temperature: float = Field(default=0, ge=0)
    evaluation_ollama_seed: int = 1
    evaluation_ollama_num_predict: int = Field(default=600, gt=0)
    # Menor que AI_SERVICE_EVALUATION_READ_TIMEOUT_MILLIS del backend (40000).
    evaluation_ollama_read_timeout_millis: int = Field(default=30_000, gt=0)

    @property
    def ollama_keep_alive_value(self) -> str | int:
        """Ollama solo acepta un número sin unidad como entero JSON; "-1" como texto lo rechaza."""
        value = self.ollama_keep_alive.strip()
        return int(value) if value.lstrip("-").isdigit() else value


@lru_cache
def get_settings() -> Settings:
    return Settings()
