from app.feedback.providers.base import ProviderUnavailable
from app.feedback.providers.generator import FeedbackGenerator, GeneratedFeedback
from app.feedback.text_cleaner import FeedbackTextCleaner


class FakeProvider:
    name = "ollama"

    def __init__(self, answer=None, error=False):
        self.answer, self.error, self.budgets = answer, error, []

    def generate(self, prompt, time_budget_seconds):
        self.budgets.append(time_budget_seconds)
        if self.error:
            raise ProviderUnavailable("ollama down")
        return self.answer


def generate(provider, total=125.0):
    return FeedbackGenerator(provider, FeedbackTextCleaner(), total).generate("prompt")


def test_cleans_the_text_and_gives_the_model_the_whole_time_budget():
    provider = FakeProvider("Sube el gas.\n\nRepetido.")

    assert generate(provider) == GeneratedFeedback("Sube el gas.", "ollama")
    assert provider.budgets == [125.0]


def test_returns_nothing_when_the_model_fails_or_answers_empty():
    assert generate(FakeProvider(error=True)) is None
    assert generate(FakeProvider("   ")) is None
