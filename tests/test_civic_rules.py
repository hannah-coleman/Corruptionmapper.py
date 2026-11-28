import civic_rules
import investigation_assistant


def test_build_rules_guide_covers_all_states_and_pillars():
    guide = civic_rules.build_rules_guide("CA")
    assert "not legal advice" in guide["disclaimer"].lower()
    assert guide["state"] == "CA"
    assert "California Public Records Act" in guide["foia_law"]["law"]
    assert len(guide["states"]) == 51
    assert len(guide["topics"]) == 5


def test_assistant_answers_civic_rules_and_sop_questions(tmp_path):
    res = investigation_assistant.answer_question(tmp_path, "Can a city council vote in executive session?")
    assert res["mode"] == "civic-rules"
    assert "Open Meetings" in res["breakdown"]["title"]
    assert "not legal advice" in res["breakdown"]["why_it_matters"].lower()
