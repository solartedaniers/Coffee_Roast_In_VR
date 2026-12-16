import json

import pytest
from pydantic import ValidationError

from app.config import SERVICE_ROOT, Settings
from app.container import build_http
from app.net.bounded_http import origin_of


def test_listens_only_on_loopback_by_default(settings):
    assert settings.ai_server_address == "127.0.0.1"
    assert settings.ai_server_port == 8082


def test_keeps_the_ollama_generation_defaults(settings):
    assert settings.ollama_model == "phi4-mini"
    assert settings.ollama_num_ctx == 2048
    assert settings.ollama_max_concurrent == 1
    assert settings.ollama_connect_timeout_millis == 5000
    assert settings.ollama_read_timeout_millis == 120000
    assert settings.ollama_keep_alive_value == -1
    assert settings.ollama_temperature == 0.4
    assert settings.ollama_num_predict == 240


def test_still_reads_the_old_feedback_model_variable(monkeypatch):
    monkeypatch.setenv("OLLAMA_FEEDBACK_MODEL", "llama3.2")

    assert Settings(_env_file=None).ollama_model == "llama3.2"


@pytest.mark.parametrize(("value", "expected"), [("-1", -1), ("0", 0), ("30m", "30m")])
def test_sends_keep_alive_numbers_as_integers(value, expected):
    assert Settings(_env_file=None, ollama_keep_alive=value).ollama_keep_alive_value == expected


def test_answers_the_alert_package_before_the_backend_stops_waiting(settings):
    assert settings.alerts_package_timeout_millis == 20_000


def test_keeps_the_rag_defaults(settings):
    assert settings.rag_top_k == 4
    assert settings.rag_chunk_size_chars == 500
    assert settings.rag_chunk_overlap_chars == 100
    assert settings.rag_dtr_optimal_min == 0.18
    assert settings.rag_dtr_optimal_max == 0.22
    assert settings.rag_docs_dir == SERVICE_ROOT / "rag-docs"


def test_removes_repeated_chunks_and_takes_one_per_page_by_default(settings):
    assert settings.rag_deduplicate_chunks is True
    assert settings.rag_max_chunks_per_page == 1
    assert settings.rag_text_splitter == "sentences"


def test_keeps_the_same_pgvector_table(settings):
    assert settings.rag_vector_table == "rag_document_chunks"
    assert settings.rag_embedding_model == "nomic-embed-text"
    assert settings.rag_embedding_dimensions == 768


def test_by_default_no_session_data_leaves_the_machine(settings):
    assert settings.evaluation_provider == "none"
    assert build_http(settings).allowed_origins == {origin_of(settings.ollama_base_url)}


def test_ends_the_chain_before_the_backend_stops_waiting(settings):
    backend_feedback_read_timeout_millis = 130_000
    assert settings.feedback_total_timeout_millis < backend_feedback_read_timeout_millis


def test_caches_feedback_for_a_day_with_500_entries(settings):
    assert settings.feedback_cache_ttl_seconds == 86400
    assert settings.feedback_cache_max_entries == 500


def test_reads_values_from_the_environment(settings, monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.2")
    monkeypatch.setenv("DB_PASSWORD", "test-secret")

    configured = Settings(_env_file=None)

    assert configured.ollama_model == "llama3.2"
    assert configured.db_password.get_secret_value() == "test-secret"
    assert "test-secret" not in repr(configured)


def test_keeps_the_voice_assistant_defaults(settings):
    assert settings.voice_max_audio_seconds == 15
    assert settings.voice_max_audio_bytes == 600_000
    assert settings.voice_max_concurrent_per_user == 1
    assert settings.voice_max_questions_per_minute == 6
    assert settings.voice_rag_top_k == 2
    assert settings.voice_guide_max_chars == 250


def test_ends_the_voice_question_before_the_backend_stops_waiting(settings):
    backend_voice_read_timeout_millis = 30_000
    assert settings.voice_total_timeout_millis < backend_voice_read_timeout_millis


def test_reads_the_alert_catalog_from_the_config_folder(settings):
    assert settings.alerts_catalog_file == SERVICE_ROOT / "config" / "proactive_alerts.json"
    catalog = json.loads(settings.alerts_catalog_file.read_text(encoding="utf-8"))
    assert catalog["rules"]


def test_grades_the_rubric_deterministically_and_is_off_by_default(settings):
    assert settings.evaluation_provider == "none"
    assert settings.evaluation_ollama_temperature == 0
    assert settings.evaluation_rubric_file.name == "roast_rubric.json"


def test_keeps_the_spoken_feedback_defaults(settings):
    assert settings.voice_speech_max_chars == 700
    assert settings.voice_speech_cache_max_entries == 20
