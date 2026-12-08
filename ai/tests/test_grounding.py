from ai.inference.grounding import ground_result


def test_removes_invented_contact_organization_and_description():
    text = "Ramesh ke saath meeting kal 3 baje scheduled hai."
    result = {
        "contact": {"name": "Ramesh", "organization": "RK Electricals"},
        "event": {
            "type": "meeting",
            "description": "2BHK flat",
            "amount": None,
            "currency": None,
            "status": "planned",
        },
        "followup": {
            "required": False,
            "action": None,
            "date_expression": None,
        },
    }

    grounded = ground_result(text, result)

    assert grounded["contact"] == {"name": "Ramesh", "organization": None}
    assert grounded["event"]["type"] == "meeting"
    assert grounded["event"]["description"] is None
    assert grounded["event"]["status"] == "planned"
    assert grounded["followup"] == {
        "required": False,
        "action": None,
        "date_expression": None,
    }


def test_preserves_explicit_followup_evidence():
    text = "Rahul ko website quotation bhej diya, Friday ko call karna hai."
    result = {
        "contact": {"name": "Rahul", "organization": "Nova Solutions"},
        "event": {
            "type": "quotation",
            "description": "website quotation",
            "amount": 50000,
            "currency": "INR",
            "status": "completed",
        },
        "followup": {
            "required": True,
            "action": "call",
            "date_expression": "Friday",
        },
    }

    grounded = ground_result(text, result)

    assert grounded["contact"]["organization"] is None
    assert grounded["event"]["description"] == "website quotation"
    assert grounded["followup"] == {
        "required": True,
        "action": "call",
        "date_expression": "Friday",
    }


def test_event_type_fallback_selects_earliest_deterministic_keyword():
    text = "Neha ke quotation par kal call karna hai."
    result = {
        "contact": {"name": "Neha", "organization": None},
        "event": {"type": "invalid_enum", "description": None, "amount": None, "currency": None, "status": "pending"},
        "followup": {"required": True, "action": "call", "date_expression": "kal"},
    }

    grounded = ground_result(text, result)

    assert grounded["event"]["type"] == "quotation"


def test_rejects_mismatched_numeric_amount_even_when_digits_present():
    cases = [
        ("Invoice of Rs. 120000 for annual maintenance.", 1200),
        ("Electrical work bill worth 2.25 lakh for RK Electricals.", 22500),
        ("Bright Homes ke Neha ko 2BHK flat proposal bhej diya.", 200000),
    ]
    for text, wrong_amount in cases:
        result = {
            "contact": {"name": None, "organization": None},
            "event": {
                "type": "payment",
                "description": None,
                "amount": wrong_amount,
                "currency": "INR",
                "status": "pending",
            },
            "followup": {"required": False, "action": None, "date_expression": None},
        }
        grounded = ground_result(text, result)
        assert grounded["event"]["amount"] is None, f"Failed to reject {wrong_amount} in {text}"


def test_preserves_shorthand_and_devanagari_amounts():
    cases = [
        ("Payment for installation advance worth 75k for Ramesh.", 75000),
        ("Electrical work bill worth 2.25 lakh for RK Electricals.", 225000),
        ("Repair payment worth 50 hazar with Vertex Motors.", 50000),
        ("दीपक मिश्रा के ₹१५,००० service appointment की प्लानिंग हो गई है।", 15000),
    ]
    for text, valid_amount in cases:
        result = {
            "contact": {"name": None, "organization": None},
            "event": {
                "type": "payment",
                "description": None,
                "amount": valid_amount,
                "currency": "INR",
                "status": "planned",
            },
            "followup": {"required": False, "action": None, "date_expression": None},
        }
        grounded = ground_result(text, result)
        assert grounded["event"]["amount"] == valid_amount


def test_normalizes_punctuation_and_hyphens_in_spans():
    text = "Sent Solar-Panel quote to Mr. Sharma at Apex-Systems yesterday."
    result = {
        "contact": {"name": "Mr Sharma", "organization": "Apex Systems"},
        "event": {
            "type": "quotation",
            "description": "Solar Panel quote",
            "amount": None,
            "currency": None,
            "status": "completed",
        },
        "followup": {"required": False, "action": None, "date_expression": None},
    }

    grounded = ground_result(text, result)

    assert grounded["contact"]["name"] == "Mr Sharma"
    assert grounded["contact"]["organization"] == "Apex Systems"
    assert grounded["event"]["description"] == "Solar Panel quote"


def test_event_type_fallback_respects_word_boundaries():
    text = "Locally recalled reordered batch status check."
    result = {
        "contact": {"name": None, "organization": None},
        "event": {
            "type": "invalid_enum",
            "description": None,
            "amount": None,
            "currency": None,
            "status": "pending",
        },
        "followup": {"required": False, "action": None, "date_expression": None},
    }

    grounded = ground_result(text, result)

    assert grounded["event"]["type"] is None


def test_event_type_fallback_matches_plurals_but_ignores_titlecase_org_suffixes():
    # Plural common noun ("documents") matches, whereas Title-Case company suffix ("Services") is ignored
    text = "City Care Services ke Vikas ko documents email karne hain."
    result = {
        "contact": {"name": "Vikas", "organization": "City Care Services"},
        "event": {
            "type": "unknown_type",
            "description": None,
            "amount": None,
            "currency": None,
            "status": "pending",
        },
        "followup": {"required": True, "action": "email", "date_expression": None},
    }

    grounded = ground_result(text, result)

    assert grounded["event"]["type"] == "document"


def test_amount_parser_rejects_phones_dates_times_and_quantities():
    text = (
        "Call Rahul at +91 9876543210 or 9876501234 tomorrow 5 pm on 2026-10-12 "
        "regarding 3 boxes and 2 days delivery for Rs. 28,500 invoice."
    )
    for decoy in (91, 9876543210, 9876501234, 5, 2026, 10, 12, 3, 2):
        bad = {
            "contact": {"name": "Rahul", "organization": None},
            "event": {"type": "payment", "description": None, "amount": decoy, "currency": "INR", "status": "pending"},
            "followup": {"required": True, "action": "call", "date_expression": "tomorrow 5 pm"},
        }
        assert ground_result(text, bad)["event"]["amount"] is None, f"Failed to reject decoy {decoy}"

    good = {
        "contact": {"name": "Rahul", "organization": None},
        "event": {"type": "payment", "description": None, "amount": 28500, "currency": "INR", "status": "pending"},
        "followup": {"required": True, "action": "call", "date_expression": "tomorrow 5 pm"},
    }
    assert ground_result(text, good)["event"]["amount"] == 28500


