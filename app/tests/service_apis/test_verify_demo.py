import pytest

from app.services import verify_demo as v


@pytest.fixture(autouse=True)
def _clean():
    v.reset()
    yield
    v.reset()


def test_phone_flow_success_and_token_is_single_use():
    s = v.start("phone", "010-0000-1234")
    assert s["demo"] is True and len(s["demo_code"]) == 6
    r = v.confirm(s["verify_id"], code=s["demo_code"])
    assert r["verified"] is True
    assert v.consume(r["verify_token"]) is True
    assert v.consume(r["verify_token"]) is False


def test_phone_rejects_real_looking_number():
    with pytest.raises(v.VerifyError) as e:
        v.start("phone", "010-1234-5678")
    assert e.value.code == "PHONE_NOT_DEMO"


def test_wrong_code_counts_down_then_locks():
    s = v.start("phone", "010-0000-0001")
    for left in (4, 3, 2, 1):
        with pytest.raises(v.VerifyError) as e:
            v.confirm(s["verify_id"], code="wrong")
        assert e.value.code == "VERIFY_WRONG" and f"{left}번" in e.value.message
    with pytest.raises(v.VerifyError) as e:
        v.confirm(s["verify_id"], code="wrong")
    assert e.value.code == "VERIFY_TOO_MANY" and e.value.status == 429
    with pytest.raises(v.VerifyError) as e:
        v.confirm(s["verify_id"], code=s["demo_code"])
    assert e.value.code == "VERIFY_NOT_FOUND"


def test_expires_after_five_minutes(monkeypatch):
    t = [1000.0]
    monkeypatch.setattr(v, "_now", lambda: t[0])
    s = v.start("card")
    t[0] += v.EXPIRE_SECONDS + 1
    with pytest.raises(v.VerifyError) as e:
        v.confirm(s["verify_id"], approve=True)
    assert e.value.code == "VERIFY_EXPIRED" and e.value.status == 410


def test_card_needs_approve_button():
    s = v.start("card")
    assert s["issuer"].startswith("가상")
    with pytest.raises(v.VerifyError):
        v.confirm(s["verify_id"], approve=False)
    assert v.confirm(s["verify_id"], approve=True)["verified"] is True


def test_ipin_demo_account():
    s = v.start("ipin")
    with pytest.raises(v.VerifyError):
        v.confirm(s["verify_id"], ipin_id="x", ipin_password="y")
    assert v.confirm(s["verify_id"], ipin_id=s["demo_id"], ipin_password=s["demo_password"])["verified"]


def test_unknown_method():
    with pytest.raises(v.VerifyError):
        v.start("fax")
