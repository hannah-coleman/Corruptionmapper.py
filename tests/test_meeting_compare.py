import hashlib

import meeting_compare as mc


def _capture(tmp_path, kind, text, meeting="_03092026-179"):
    path = tmp_path / f"{kind}-{meeting}.html"
    data = f"<html><body>{text}</body></html>".encode()
    path.write_bytes(data)
    return {"url": f"https://city.example/AgendaCenter/ViewFile/{kind}/{meeting}", "path": path, "content_type": "text/html",
            "sha256": hashlib.sha256(data).hexdigest()}


MINUTES = ("Those present were Ann Adams, Bob Baker, Cy Cole. "
           "Motion that the resolution be adopted. Roll Call: Adams, yes; Baker, yes; Cole, yes. Motion passed two to one. Resolution adopted. (Resolution No. 2026-02) "
           "Roll Call: Adams, yes; Baker, yes; Cole, no. Motion passed three to zero. Resolution adopted. (Resolution No. 2026-04)")


def test_vote_tally_mismatch_is_flagged_with_passage_and_source(tmp_path):
    flags = mc.meeting_flags([_capture(tmp_path, "Minutes", MINUTES)])
    tally = [f for f in flags if f["kind"] == "vote-tally"]
    assert len(tally) == 2
    assert "Roll Call" in tally[0]["facts"][0]["passage"] and tally[0]["facts"][0]["source"]["ref"].startswith("https://city.example")
    assert tally[0]["innocent_explanations"] and tally[0]["status"] == "open"


def test_garbled_roll_call_is_not_guessed_at(tmp_path):
    text = "Roll Call: Adams, yes; Baker,- yes; Cole yes. Motion passed three to zero."
    assert not [f for f in mc.meeting_flags([_capture(tmp_path, "Minutes", text)]) if f["kind"] == "vote-tally"]


def test_instrument_numbering_gap_and_agenda_only_property(tmp_path):
    agenda = "x " * 400 + "The property is located at 304 Tech Street and is owned by A Person."
    flags = mc.meeting_flags([_capture(tmp_path, "Minutes", MINUTES), _capture(tmp_path, "Agenda", agenda)])
    gap = [f for f in flags if f["kind"] == "instrument-gap"]
    assert gap and "2026-3" in gap[0]["message"]
    assert any(f["kind"] == "agenda-only" and "304 Tech Street" in f["message"] for f in flags)


def test_flag_ids_are_stable_so_reviews_survive_reruns(tmp_path):
    captures = [_capture(tmp_path, "Minutes", MINUTES)]
    assert [f["id"] for f in mc.meeting_flags(captures)] == [f["id"] for f in mc.meeting_flags(captures)]


def test_abstention_roll_call_conventions_are_not_false_positive_mismatches(tmp_path):
    text = (
        "Those present were Branch, Pickney, Roswell, Rumsey, Wooldridge, Adams, Austin, Baine. "
        "Roll Call: Branch, yes; Pickney, yes; Roswell, yes; Rumsey, yes; Wooldridge, abstain; Adams, yes; Austin, yes; Baine, no. "
        "Motion carried six to two. "
        "Roll Call: Pickney, yes; Rumsey, yes; Wooldridge, yes; Adams, abstain; Austin, yes; Baine, yes; Branch, yes. "
        "Motion carried seven to zero. "
        "Roll Call: Adams, yes; Austin, yes; Baine, abstain; Branch, yes; Roswell, yes; Rumsey, yes; Wooldridge, yes. "
        "Motion passed six to one."
    )
    flags = mc.meeting_flags([_capture(tmp_path, "Minutes", text)])
    assert not [f for f in flags if f["kind"] == "vote-tally"]


def test_recurring_agenda_only_property_across_meetings_is_consolidated(tmp_path):
    agenda1 = "x " * 400 + "The property is located at 703 East Lake Street and is owned by Sample Owner."
    agenda2 = (
        "x " * 400
        + "The property is located at 703 E. Lake St. and is owned by Sample Owner. "
        + "The property is located at 612 East Lake Street and is owned by Another Owner."
    )
    min1 = "Those present were Ann Adams. Routine session."
    min2 = "Those present were Ann Adams. Routine session."
    captures = [
        _capture(tmp_path, "Agenda", agenda1, "_06082026-185"),
        _capture(tmp_path, "Minutes", min1, "_06082026-185"),
        _capture(tmp_path, "Agenda", agenda2, "_07132026-187"),
        _capture(tmp_path, "Minutes", min2, "_07132026-187"),
    ]
    flags = [f for f in mc.meeting_flags(captures) if f["kind"] == "agenda-only"]
    assert len(flags) == 2
    july_flag = next(f for f in flags if "2026-07-13" in f["link"]["detail"])
    assert "lists 2 properties" in july_flag["message"]
    assert "also listed on 2026-06-08" in july_flag["message"]
    assert "612 East Lake Street" in july_flag["message"]

