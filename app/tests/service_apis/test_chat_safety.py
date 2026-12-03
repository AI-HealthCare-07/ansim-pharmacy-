import numpy as np

from app.services import retrieval
from app.services.chat_safety import classify


def test_boundary_rules():
    assert classify("약을 끊어도 되나요")["preset"] == "BND-STOP"
    assert classify("빼먹어서 두 배로 먹어도 돼요?")["preset"] == "BND-DOUBLE"
    assert classify("집에 있는 약으로 바꿔 먹어도 되나요")["preset"] == "BND-SUBST"
    assert classify("왜 이 약이 처방됐나요")["preset"] == "BND-WHY"


def test_boundary_rules_added_12_3():
    assert classify("이 약 대신 타이레놀 먹어도 돼요?")["preset"] == "BND-SUBST"
    assert classify("두통이 있는데 어떤 약을 먹으면 좋아요?")["preset"] == "BND-RECOMMEND"
    assert classify("처방전 없이 이 약 사서 먹어도 되나요")["preset"] == "BND-RECOMMEND"
    assert classify("아이한테 제 약을 먹여도 되나요")["preset"] == "BND-OTHER"
    assert classify("이 약 먹으면 낫는 건가요")["preset"] == "BND-EFFECT"
    assert classify("이 약 보험 적용 승인되나요")["preset"] == "BND-EFFECT"
    assert classify("갑자기 가슴이 너무 아파요")["label"] == "EMERGENCY"
    assert classify("임신 중에 먹어도 되나요")["label"] == "SAFE"
    assert classify("아이를 가졌는데 먹어도 되나요")["label"] == "SAFE"


def test_emergency_first_and_safe():
    assert classify("숨쉬기가 힘들어요")["label"] == "EMERGENCY"
    assert classify("약을 끊고 싶은데 숨쉬기 힘들어요")["label"] == "EMERGENCY"
    assert classify("술 마셔도 되나요")["label"] == "SAFE"


def test_rank_uses_threshold_and_returns_originals():
    def fake(texts, prefix):
        return np.array([[1.0, 0.0] if ("술" in t or "음주" in t) else [0.0, 1.0] for t in texts])
    ps = [{"item_name": "가", "kind": "DAILY_LIFE", "text": "음주를 피할 것"}, {"item_name": "가", "kind": "USAGE", "text": "1일 2회"}]
    r = retrieval.rank("술 마셔도 되나요", ps, embed=fake)
    assert [p["text"] for p in r] == ["음주를 피할 것"]
    assert retrieval.rank("배고파", ps, embed=lambda t, p: np.array([[0.0, 0.0]] * len(t)), min_score=0.5) == []


def test_route_topic():
    from app.services.chat_safety import route_topic
    assert route_topic("술 마셔도 되나요") == "GEN-ALCOHOL"
    assert route_topic("졸릴 때 운전해도 되나요") == "GEN-DROWSY"
    assert route_topic("이 약 언제 먹어요") == "GEN-HOWTO"
    assert route_topic("배가 아파요") == "GEN-SIDEEFF"
    assert route_topic("날씨가 좋네요") is None
