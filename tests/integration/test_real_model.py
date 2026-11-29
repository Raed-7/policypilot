"""End-to-end checks with the real embedding model and the evaluated default settings."""

import os

import pytest

from policypilot.config import Settings
from policypilot.pipeline import PolicyPilot
from policypilot.vectorstore import VectorStore
from tests.conftest import SAMPLE_DOCS

pytestmark = pytest.mark.slow

if os.environ.get("SKIP_SLOW") == "1":
    pytest.skip("slow tests disabled", allow_module_level=True)


@pytest.fixture(scope="module")
def pp(tmp_path_factory):
    settings = Settings(_env_file=None, llm_provider="extractive", chroma_dir=tmp_path_factory.mktemp("chroma"))
    pipeline = PolicyPilot(settings, store=VectorStore(None, collection_name="real-model-test"))
    pipeline.ingest_directory(SAMPLE_DOCS)
    return pipeline


@pytest.mark.parametrize(
    "question,fact,source",
    [
        ("How much can I claim for a home desk and chair?", "£300", "remote-work-policy.md"),
        ("How quickly must I report a stolen laptop?", "one hour", "information-security-policy.md"),
        ("How long is paternity leave?", "four weeks", "parental-and-family-leave.txt"),
    ],
)
def test_answers_with_grounded_citation(pp, question, fact, source):
    answer = pp.ask(question)
    assert answer.answerable
    assert fact in answer.answer
    assert answer.citations[0].source == source


@pytest.mark.parametrize("question", ["Can I bring my dog to the office?", "Who is the CEO of Halden Analytics?"])
def test_refuses_questions_the_documents_do_not_cover(pp, question):
    assert not pp.ask(question).answerable


@pytest.mark.parametrize(
    "question,fact,source",
    [
        ("كم يوم إجازة سنوية يحصل عليها الموظفون بدوام كامل؟", "25 days", "employee-handbook.pdf"),
        ("ما هو الحد الأقصى لسعر الفندق في لندن؟", "£150", "expenses-and-travel-policy.pdf"),
        ("سُرق حاسوبي المحمول، خلال كم من الوقت يجب أن أبلغ عن ذلك؟", "one hour", "information-security-policy.md"),
    ],
)
def test_arabic_questions_get_arabic_answers_with_english_citations(pp, question, fact, source):
    answer = pp.ask(question)
    assert answer.language == "ar"
    assert answer.answerable, answer.search_query
    assert fact in answer.answer_original
    assert any(c.source == source for c in answer.citations)
    assert sum("؀" <= ch <= "ۿ" for ch in answer.answer) > len(answer.answer) / 3


def test_arabic_question_outside_the_documents_is_refused(pp):
    answer = pp.ask("هل يوجد برنامج سيارات للشركة؟")
    assert not answer.answerable
    assert answer.language == "ar"
