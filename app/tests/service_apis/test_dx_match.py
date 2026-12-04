from app.services.dx_match import core_terms, efficacy_sentences


def test_core_terms_strip_modifiers():
    assert core_terms({"name": "본태성(일차성)고혈압", "kcd_name": "본태성(원발성) 고혈압"}) == ["고혈압"]
    assert core_terms({"name": "급성위염", "kcd_name": "기타 급성 위염"}) == ["위염"]


def test_efficacy_found_verbatim():
    ee = "본태성 고혈압\n이 약은 고혈압 치료에 사용한다."
    assert efficacy_sentences(ee, ["고혈압"]) == ["본태성 고혈압", "이 약은 고혈압 치료에 사용한다."]


def test_efficacy_not_found():
    ee = "골관절염, 류마티스관절염, 강직성척추염의 증상 및 징후 완화"
    assert efficacy_sentences(ee, ["위염"]) == []
    assert efficacy_sentences(None, ["위염"]) == []


def test_member_match():
    from app.services.pii_mask import identity_fp, member_fp, member_match
    k = "k"
    me = member_fp(1980, "김안심", k)
    assert member_match(me, identity_fp(["성명 김안심", "생년월일 1980-03-05"], k)) == "SAME"
    assert member_match(me, identity_fp(["성명 이나영", "생년월일 1975.11.02"], k)) == "DIFFERENT"
    assert member_match(me, identity_fp(["성명 김안상", "생년월일 1980-03-05"], k)) == "UNKNOWN"
    assert member_match(me, identity_fp(["환자 성명 김*심"], k)) == "UNKNOWN"


def test_gastritis_keywords():
    from app.services.dx_notes import keywords_for
    assert "위염" in keywords_for({"kcd_code": "K29.1", "name": "급성위염"})


def test_member_match_year_misread_same_name_is_unknown():
    from app.services.pii_mask import identity_fp, member_fp, member_match
    k = "k"
    me = member_fp(1985, "김안심", k)
    assert member_match(me, identity_fp(["성명 김안심", "생년월일 1965-03-12"], k)) == "UNKNOWN"
    assert member_match(me, identity_fp(["성명 박가상", "생년월일 1991-07-21"], k)) == "DIFFERENT"


def test_identity_fp_value_before_label():
    from app.services.pii_mask import identity_fp, member_fp, member_match
    k = "k"
    lines = ["진단서", "김안심", "환자성명", "1985-03-12", "생년월일", "2026-12-01", "진단일", "본태성(일차성)고혈압", "병명"]
    assert member_match(member_fp(1985, "김안심", k), identity_fp(lines, k)) == "SAME"


def test_efficacy_ignores_juwiyeom():
    from app.services.dx_match import efficacy_sentences
    ee = "연조직 류마티스의 국소형(건초염, 어깨손증후군, 점액낭염, 관절주위염 등)"
    assert efficacy_sentences(ee, ["위염"]) == []
    assert efficacy_sentences("급성 위염의 염증 완화", ["위염"]) != []
