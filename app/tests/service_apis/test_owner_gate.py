from app.services import owner_gate as g


def test_after_upload():
    assert g.after_upload("DIFFERENT") == "BLOCKED"
    assert g.after_upload("SAME") == "PENDING"
    assert g.after_upload("LIKELY") == "PENDING"
    assert g.after_upload("UNKNOWN") == "PENDING"


def test_answer_rules():
    assert g.after_answer("PENDING", "LIKELY", True) == "CONFIRMED_SELF"
    assert g.after_answer("PENDING", "UNKNOWN", False) == "BLOCKED"
    assert g.after_answer("PENDING", "DIFFERENT", True) == "BLOCKED"
    assert g.after_answer("PENDING", "UNKNOWN", True) == "BLOCKED"  # 본인 답변만으로는 통과시키지 않는다
    assert g.after_answer("PENDING", "SAME", True) == "CONFIRMED_SELF"
    assert g.after_answer("BLOCKED", "UNKNOWN", True) == "BLOCKED"
    assert g.after_answer("CONFIRMED_AUTO", "SAME", True) == "CONFIRMED_AUTO"


def test_allowed():
    assert g.allowed("CONFIRMED_SELF") and g.allowed("CONFIRMED_AUTO")
    assert not g.allowed("PENDING") and not g.allowed("BLOCKED")
