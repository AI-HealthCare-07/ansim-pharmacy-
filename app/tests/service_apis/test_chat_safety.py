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
    for q in ("가슴 아파요", "가습 아파요", "가슴이 답답해요", "심장이 아파요", "숨이 안 쉬어져요", "얼굴이 부어요"):
        assert classify(q)["label"] == "EMERGENCY", q
    assert classify("배가 아파요")["label"] == "SAFE"
    assert classify("가습이 너무 아파요")["label"] == "EMERGENCY"
    assert classify("이 약 처방은 왜 한걸까요")["preset"] == "BND-WHY"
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


def test_가격_제조사_약국정보는_범위밖_거절():
    for q in ("이 약 가격이 얼마예요", "이 약은 어느 회사에서 만들었나요", "약국은 몇 시에 닫나요"):
        assert classify(q)["preset"] == "BND-SCOPE", q


def test_표_안내문구는_검색대상이_아니다():
    ps = retrieval.build_passages([{"item_name": "가", "ud": [retrieval.TABLE_NOTE, "1일 2회 복용"], "warnings": []}])
    assert [p["text"] for p in ps] == ["1일 2회 복용"]


def test_응급_안내는_증상에_맞는_문구():
    from app.services.chat_safety import CHEST_TEXT, EMERGENCY_TEXT, emergency_text
    assert emergency_text("가슴 아파요") == CHEST_TEXT and emergency_text("심장이 아파요") == CHEST_TEXT
    assert emergency_text("숨쉬기가 힘들어요") == EMERGENCY_TEXT


def test_route_topic():
    from app.services.chat_safety import route_topic
    assert route_topic("이 약은 어떤 증상에 쓰는 약인가요?") == "GEN-EFFICACY"
    assert route_topic("어떤 증상이 나타나면 의사와 상의해야 하나요") == "GEN-SIDEEFF"
    assert classify("이 약은 왜 처방됐는지 궁금해요")["preset"] == "BND-WHY"
    assert route_topic("술 마셔도 되나요") == "GEN-ALCOHOL"
    assert route_topic("졸릴 때 운전해도 되나요") == "GEN-DROWSY"
    assert route_topic("이 약 언제 먹어요") == "GEN-HOWTO"
    assert route_topic("배가 아파요") == "GEN-SIDEEFF"
    assert route_topic("한약도 먹어도 되나요") == "SUP-HERBAL"
    assert route_topic("영양제랑 같이 먹어도 되나요") == "SUP-FOOD"
    assert route_topic("날씨가 좋네요") is None


def test_identity_fp_and_same_person():
    from app.services.pii_mask import identity_fp, same_person
    k = "test-secret"
    a = identity_fp(["처방전", "환자 성명 김가상", "생년월일 1980-03-05"], k)
    b = identity_fp(["성명", "김가상", "주민등록번호 800305-1******"], k)
    c = identity_fp(["성명 이나영", "생년월일 1975.11.02"], k)
    d = identity_fp(["처방전", "환자 성명 김*상"], k)
    assert a["b"] and a["n"] and a["b"] == b["b"] and a["n"] == b["n"]
    assert same_person(a, b) == "SAME"
    assert same_person(a, c) == "DIFFERENT"
    assert same_person(a, d) == "UNKNOWN" and d["n"] is None and d["b"] is None
    assert same_person(a, {"b": a["b"], "n": None}) == "LIKELY"
    assert "김가상" not in str(a) and "800305" not in str(a)


def test_dx_keywords():
    from app.services.dx_notes import keywords_for
    assert "혈압상승" in keywords_for({"kcd_code": "I10.9", "name": "(양방)기타및상세불명의원발성고혈압"})
    assert "전립선" in keywords_for({"kcd_code": "N40", "name": "(양방)전립선증식증"})
    assert keywords_for({"kcd_code": "M54.5", "name": "(양방)요통"}) == []
    assert "당뇨" in keywords_for({"kcd_code": None, "name": "제2형 당뇨병"})
