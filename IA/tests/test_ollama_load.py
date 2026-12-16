from app.config import Settings
from app.container import build_feedback_provider, build_justification_writer, build_preloader
from app.evaluation.prompt import RubricPrompt
from app.ollama_load import model_load_options
from app.voice.assembly import build_answerer
from app.voice.answer.prompt import AnswerPrompt


def test_leaves_the_thread_count_to_ollama_when_it_is_zero():
    assert model_load_options(2048, 0) == {"num_ctx": 2048}
    assert model_load_options(2048, 4) == {"num_ctx": 2048, "num_thread": 4}


def test_every_phi4_mini_call_loads_the_model_with_the_same_options():
    settings = Settings(_env_file=None, ollama_num_thread=4)
    expected = {"num_ctx": settings.ollama_num_ctx, "num_thread": 4}

    feedback = build_feedback_provider(settings, None).request_body("prompt")["options"]
    voice = build_answerer(settings, None).request_body(AnswerPrompt("system", "user", {}))["options"]
    rubric = build_justification_writer(settings, None).request_body(RubricPrompt("system", "user", {}))["options"]

    preload = build_preloader(settings, None, None, FakeVoice()).ollama

    for options in (feedback, voice, rubric, model_load_options(preload.num_ctx, preload.num_thread)):
        assert {key: options[key] for key in expected} == expected


class FakeVoice:
    class pipeline:
        class transcription:
            transcriber = None
        analyzer = None
