import json
import re
from pathlib import Path

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def load_roast_guide(path: Path, max_chars: int = 0) -> str:
    """Texto de la guía del tueste de config/roast_guide.json, el mismo que muestra la web.

    Con max_chars > 0 se queda con las frases completas que caben (al menos la primera): un prompt
    más corto es lo que más acelera un modelo local en CPU."""
    text = json.loads(path.read_text(encoding="utf-8")).get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{path.name} has no guide text")
    text = text.strip()
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    sentences = SENTENCE_END.split(text)
    kept = [sentences[0]]
    for sentence in sentences[1:]:
        if len(" ".join([*kept, sentence])) > max_chars:
            break
        kept.append(sentence)
    return " ".join(kept)
