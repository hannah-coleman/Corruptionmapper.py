import network_report as nr


def test_canonical_names_fold_ocr_variants():
    canon = nr._canon_factory(["Green"] * 6 + ["Gxeen"])
    assert canon("Gxeen") == "Green"
    assert canon("G reen") == "Green"


def test_titles_are_stripped_from_names():
    assert nr._clean("Ms. Jordan Taylor") == "Jordan Taylor"


def test_motion_pattern_finds_mover_and_seconder():
    text = "Motion to table made by Council Member Green; seconded by Council Member Black. All in favor."
    match = nr._MOTION.search(text)
    assert (match.group(1), match.group(2)) == ("Green", "Black")


def test_report_states_it_is_not_an_accusation():
    report = nr.render_report([], [])
    assert "evidence of wrongdoing" in report
    assert "What is missing" in report


def test_report_suggests_questions_only_from_open_discrepancies():
    questions = nr._suggested_questions([
        {
            "status": "open",
            "message": "Agenda item is not mentioned in the minutes.",
            "innocent_explanations": ["The item may have been tabled."],
            "next_action": "Ask the clerk what action was taken.",
        },
        {"status": "resolved", "message": "Resolved discrepancy."},
    ])

    assert questions == [{
        "statement": "What explains this record discrepancy: Agenda item is not mentioned in the minutes?",
        "alternatives": ["The item may have been tabled."],
        "next_test": "Ask the clerk what action was taken.",
        "verification": "UNVERIFIED (not yet compared with the original)",
    }]


def test_report_includes_auto_suggested_discrepancy_questions():
    report = nr.render_report([], [{
        "status": "open",
        "kind": "agenda-only",
        "message": "An agenda item is missing from the minutes.",
        "innocent_explanations": ["The item may have been tabled."],
        "next_action": "Ask the clerk what action was taken.",
    }])

    assert "Suggested questions from open discrepancies" in report
    assert "What explains this record discrepancy: An agenda item is missing from the minutes?" in report
    assert "Questions and narratives in the research ledger" in report


def test_pattern_questions_come_from_records_and_never_assume_wrongdoing():
    flags = [
        {"status": "open", "kind": "agenda-only", "message": "The agenda lists a property at 500 Oak Street that the minutes never mention", "link": {"detail": d}}
        for d in ("2026-06-08 (#185)", "2026-07-13 (#187)")
    ] + [{"status": "open", "kind": "vote-tally", "message": "tally mismatch"}]
    net = {
        "edges": [{"source": "Jordan Taylor", "target": "Sample Lending Corp", "relation": "stated they represent", "evidence": [{"meeting": "2026-02-23 (#178)"}]},
                  {"source": "Black", "target": "Council vote", "relation": "voted 'no'", "evidence": [{"meeting": "2026-02-23 (#178)"}]}],
        "awards": [{"award": "A1", "recipient": "Acme", "amount": "1,000", "agency": "HUD"}],
    }
    text = " ".join(q["statement"] for q in nr._pattern_questions(net, flags))

    assert "500 Oak Street" in text and "2026-06-08" in text
    assert "Jordan Taylor" in text and "Black" in text and "A1" in text
    assert "laundering" not in text and "tunnel" not in text.lower()
    assert nr._pattern_questions({"edges": [], "awards": []}, []) == []


def test_state_agencies_are_excluded_and_business_owners_generate_questions():
    net = {"edges": [], "awards": [
        {"award": "S1", "recipient": "ARKANSAS DEPARTMENT OF TRANSPORTATION", "amount": "9,000", "agency": "DOT"},
        {"award": "L1", "recipient": "CITY OF RIVERDALE", "amount": "5,000", "agency": "DRA"}],
        "owners": {"Sample Holdings LLC": {"500 oak street": {"2026-06-08"}}}}
    text = " ".join(q["statement"] for q in nr._pattern_questions(net, []))
    assert "S1" not in text and "L1" in text
    assert "Sample Holdings LLC" in text and "500 Oak Street" in text
    match = nr._OWNER.search("The property is located at 600 Maple Street and is owned by Oak Ventures LLC. 4. A Resolution")
    assert match.group(2) == "Oak Ventures LLC"
