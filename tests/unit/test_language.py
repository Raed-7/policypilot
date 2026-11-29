import pytest

from policypilot.language import detect_language, normalise_digits, translate_answer


class FakeTranslator:
    def __init__(self):
        self.calls = []

    def translate(self, texts, source, target):
        self.calls.append((texts, source, target))
        return [f"<{target}>{t}" for t in texts]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("How many days of annual leave do I get?", "en"),
        ("كم يوم إجازة سنوية أحصل عليها؟", "ar"),
        ("هل يمكنني استخدام DeskFlow لحجز مكتب؟", "ar"),
        ("What does إجازة mean in the handbook?", "en"),
        ("", "en"),
    ],
)
def test_detect_language(text, expected):
    assert detect_language(text) == expected


def test_arabic_indic_digits_are_normalised():
    assert normalise_digits("هدية بقيمة ٤٠ جنيهاً") == "هدية بقيمة 40 جنيهاً"


def test_translate_answer_keeps_citations_on_their_sentences():
    translator = FakeTranslator()
    answer = "You get 25 days [1]. Up to five days carry over [1][2]. Ask HR [3]."
    out = list(translate_answer(answer, translator, "ar"))
    assert out == ["<ar>You get 25 days [1].", "<ar>Up to five days carry over [1][2].", "<ar>Ask HR [3]."]
    assert all("[" not in texts[0] for texts, _, _ in translator.calls)
