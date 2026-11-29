from policypilot.analytics import InteractionLog
from policypilot.pipeline import Answer, Citation


def make_answer(question, answerable=True, title="Expenses Policy", heading="Mileage", language="en", search_query=None):
    citations = []
    if answerable:
        citations = [Citation(1, "c1", "d1", "expenses.pdf", title, 2, heading, 0.5, "text", 0.7, "high")]
    return Answer(
        question=question,
        search_query=search_query or question,
        answer="45p per mile [1]." if answerable else "I couldn't find this in the provided policy documents.",
        answerable=answerable,
        citations=citations,
        contexts=[],
        provider="extractive",
        model="sentence-selection",
        confidence=0.7 if answerable else 0.3,
        latency_ms={"total": 120.0},
        language=language,
    )


def test_totals_topics_and_feedback(tmp_path):
    log = InteractionLog(tmp_path / "db" / "log.sqlite3")
    first = log.record(make_answer("What is the mileage rate?"))
    log.record(make_answer("Hotel limit in London?", heading="Accommodation"))
    log.record(make_answer("How much holiday do I get?", title="Employee Handbook", heading="Annual leave"))
    assert log.add_feedback(first, helpful=True)
    assert log.add_feedback(first, helpful=False, comment="Wrong rate")

    insights = log.insights()
    assert insights["totals"]["questions"] == 3
    assert insights["totals"]["answer_rate"] == 1.0
    assert insights["totals"]["rated"] == 1
    assert insights["totals"]["helpful_rate"] == 0.0
    assert insights["topics"][0] == {"topic": "Expenses Policy", "questions": 2, "helpful": 0, "not_helpful": 1}
    assert insights["not_helpful"][0]["comment"] == "Wrong rate"
    assert sum(d["questions"] for d in insights["daily"]) == 3


def test_unanswered_questions_are_grouped_across_languages():
    log = InteractionLog()
    log.record(make_answer("Is there a company car?", answerable=False))
    log.record(make_answer("هل توفر الشركة سيارة؟", answerable=False, language="ar", search_query="Is there a company car"))
    log.record(make_answer("Can I bring my dog?", answerable=False))
    gaps = log.insights()["unanswered"]
    assert gaps[0]["count"] == 2
    assert gaps[0]["languages"] == ["ar", "en"]
    assert gaps[1]["search_query"] == "Can I bring my dog?"
    assert log.insights()["totals"]["arabic_questions"] == 1


def test_feedback_for_unknown_interaction():
    assert not InteractionLog().add_feedback("nope", helpful=True)


def test_log_persists_across_instances(tmp_path):
    path = tmp_path / "log.sqlite3"
    InteractionLog(path).record(make_answer("What is the mileage rate?"))
    assert InteractionLog(path).insights()["totals"]["questions"] == 1


def test_section_falls_back_to_page():
    log = InteractionLog()
    log.record(make_answer("What is the mileage rate?", heading=""))
    assert log.insights()["top_sections"] == [{"topic": "Expenses Policy", "section": "Page 2", "questions": 1}]
