"""Language detection and translation for questions asked in Arabic about English documents."""

import re
import threading
from collections.abc import Iterator
from typing import Protocol

from policypilot.generation import answer_segments
from policypilot.prompts import REFUSAL

_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_LATIN = re.compile(r"[A-Za-z]")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_TRAILING_CITATIONS = re.compile(r"^(.*?)((?:\s*\[\d+(?:\s*,\s*\d+)*\])+)([.!?]?)\s*$", re.DOTALL)

REFUSALS = {
    "en": REFUSAL,
    "ar": "لم أجد إجابة لهذا السؤال في وثائق السياسات المتوفرة.",
}
LANGUAGE_NAMES = {"en": "English", "ar": "Arabic"}


def detect_language(text: str) -> str:
    """Return "ar" when the text is mostly Arabic script, otherwise "en"."""
    return "ar" if len(_ARABIC.findall(text)) > len(_LATIN.findall(text)) else "en"


def normalise_digits(text: str) -> str:
    return text.translate(_ARABIC_DIGITS)


class Translator(Protocol):
    def translate(self, texts: list[str], source: str, target: str) -> list[str]: ...


def translation_candidates(translator: Translator, text: str, source: str, target: str, n: int) -> list[str]:
    """Up to `n` distinct translations of `text`, best first. Falls back to a single translation."""
    if n > 1 and hasattr(translator, "candidates"):
        return translator.candidates(text, source, target, n)
    return translator.translate([text], source, target)


class MarianTranslator:
    """Offline neural translation with the OPUS-MT Marian models (about 300 MB per direction).

    Models are loaded on first use, so English-only deployments never pay for them.
    """

    MODELS = {("ar", "en"): "Helsinki-NLP/opus-mt-ar-en", ("en", "ar"): "Helsinki-NLP/opus-mt-en-ar"}

    def __init__(self, num_beams: int = 4, max_new_tokens: int = 256):
        self.num_beams = num_beams
        self.max_new_tokens = max_new_tokens
        self._loaded: dict[tuple[str, str], tuple] = {}
        self._lock = threading.Lock()

    def _model(self, source: str, target: str):
        key = (source, target)
        if key not in self.MODELS:
            raise ValueError(f"No translation model for {source} -> {target}")
        with self._lock:
            if key not in self._loaded:
                from transformers import MarianMTModel, MarianTokenizer

                name = self.MODELS[key]
                self._loaded[key] = (MarianTokenizer.from_pretrained(name), MarianMTModel.from_pretrained(name).eval())
        return self._loaded[key]

    def _generate(self, texts: list[str], source: str, target: str, n: int = 1) -> list[str]:
        import torch

        tokenizer, model = self._model(source, target)
        batch = tokenizer([normalise_digits(t) for t in texts], return_tensors="pt", padding=True, truncation=True)
        with torch.inference_mode():
            output = model.generate(
                **batch,
                num_beams=max(self.num_beams, n),
                num_return_sequences=n,
                max_new_tokens=self.max_new_tokens,
            )
        return [tokenizer.decode(o, skip_special_tokens=True).strip() for o in output]

    def translate(self, texts: list[str], source: str, target: str) -> list[str]:
        return self._generate(texts, source, target) if texts else []

    def candidates(self, text: str, source: str, target: str, n: int = 3) -> list[str]:
        """The n best beam-search translations, without duplicates."""
        return list(dict.fromkeys(self._generate([text], source, target, n)))


def translate_answer(text: str, translator: Translator, target: str) -> Iterator[str]:
    """Translate a cited answer one sentence at a time, keeping each citation marker on its sentence."""
    for segment in answer_segments(text):
        match = _TRAILING_CITATIONS.match(segment)
        body, citations = (match.group(1), match.group(2).strip() + match.group(3)) if match else (segment, "")
        translated = translator.translate([body.strip()], "en", target)[0] if body.strip() else ""
        yield f"{translated} {citations}".strip()
