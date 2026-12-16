import logging
from dataclasses import dataclass

from app.feedback.providers.base import FeedbackProvider, ProviderUnavailable
from app.feedback.text_cleaner import FeedbackTextCleaner

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GeneratedFeedback:
    text: str
    provider: str


class FeedbackGenerator:
    """Pide el texto al modelo local dentro del tiempo total y lo limpia; None si no sirve."""

    def __init__(self, provider: FeedbackProvider, cleaner: FeedbackTextCleaner, total_timeout_seconds: float):
        self.provider = provider
        self.cleaner = cleaner
        self.total_timeout_seconds = total_timeout_seconds

    def generate(self, prompt: str) -> GeneratedFeedback | None:
        try:
            text = self.cleaner.clean(self.provider.generate(prompt, self.total_timeout_seconds))
        except ProviderUnavailable as error:
            log.warning("Feedback provider %s failed: %s", self.provider.name, error)
            return None
        if not text:
            log.warning("Feedback provider %s returned no usable text", self.provider.name)
            return None
        return GeneratedFeedback(text, self.provider.name)
