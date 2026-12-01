from app.services.chat_builder import answer_preset, select_presets

ITEMS = [{"item_name": "가정", "ud": ["1일 2회 투여한다."],
          "warnings": [{"warning_type": "DAILY_LIFE", "sentence": "음주를 피할 것", "life_flags": ["ALCOHOL"], "is_emergency": False},
                       {"warning_type": "ADVERSE", "sentence": "발진이 나타나면 투여를 중지하고 의사와 상의할 것", "life_flags": [], "is_emergency": True}]},
         {"item_name": "나정", "ud": [], "warnings": []}]


def test_refusal_is_fixed_and_has_no_llm():
    r = answer_preset("BND-STOP", ITEMS)
    assert r["answer_status"] == "REFUSED" and r["is_refusal"] and r["safety_rule_hit"] == "RULE_STOP_DRUG"
    assert r["ai_generated"] is False and r["citations"] == []


def test_alcohol_answer_quotes_original_with_citation():
    r = answer_preset("GEN-ALCOHOL", ITEMS)
    assert r["answer_status"] == "ANSWERED" and "음주를 피할 것" in r["content"] and "[1]" in r["content"]
    assert r["citations"][0]["source_title"].endswith("가정")


def test_no_evidence_never_invents():
    r = answer_preset("GEN-DROWSY", ITEMS)
    assert r["answer_status"] == "NO_EVIDENCE" and "괜찮다는 뜻은 아니에요" in r["content"]


def test_visit_questions_have_no_answers():
    r = answer_preset("SIT-OTHERDRUG", ITEMS)
    assert len(r["visit_questions"]) >= 2 and r["citations"] == []


def test_select_presets_by_flags():
    ps = [{"preset_code": "GEN-HOWTO", "category": "GENERAL", "sort_order": 10, "show_when": {}},
          {"preset_code": "GEN-ALCOHOL", "category": "GENERAL", "sort_order": 20, "show_when": {"life_flag": "ALCOHOL"}},
          {"preset_code": "GEN-DROWSY", "category": "GENERAL", "sort_order": 30, "show_when": {"life_flag": "DROWSY"}},
          {"preset_code": "BND-STOP", "category": "BOUNDARY", "sort_order": 900, "show_when": {}},
          {"preset_code": "SIT-PREG", "category": "SITUATION", "sort_order": 1030, "show_when": {"pregnancy_or_breastfeeding": True}}]
    s = select_presets(ps, {"life_flags": {"ALCOHOL"}})
    assert [p["preset_code"] for p in s["general"]] == ["GEN-HOWTO", "GEN-ALCOHOL"]
    assert s["boundary"][0]["preset_code"] == "BND-STOP" and s["situations"] == []


def test_markup_and_long_sentences_are_skipped():
    items = [{"item_name": "다", "ud": [], "warnings": [
        {"warning_type": "ADVERSE", "sentence": "<tbody> <tr> <td style=\"x\">표</td></tr></tbody>", "life_flags": [], "is_emergency": False},
        {"warning_type": "ADVERSE", "sentence": "가" * 600, "life_flags": [], "is_emergency": False},
        {"warning_type": "ADVERSE", "sentence": "발진이 나타나면 상담할 것", "life_flags": [], "is_emergency": False}]}]
    r = answer_preset("GEN-SIDEEFF", items)
    assert "<td" not in r["content"] and "발진이 나타나면 상담할 것" in r["content"] and len(r["citations"]) == 1


def test_build_summary_dedupes_and_labels():
    from app.services.chat_builder import build_summary
    ms = []
    for q, st in [("술 마셔도 되나요", "ANSWERED"), ("술 마셔도 되나요", "ANSWERED"), ("끊어도 되나요", "REFUSED"), ("배가 아파요", "NO_EVIDENCE")]:
        ms += [{"role": "USER", "content": q}, {"role": "ASSISTANT", "content": "x", "answer_status": st}]
    t = build_summary(ms)
    assert t.splitlines()[0] == "지금까지 물어본 내용 3개" and t.count("술 마셔도 되나요") == 1
    assert "끊어도 되나요 — 안전 안내를 드렸어요" in t and "확인할 수 없었어요" in t


def test_meal_and_alcohol_decisions():
    from app.services.chat_builder import answer_preset
    items = [{"item_name": "가", "timing_text": "식후 30분", "ud": [], "warnings": [
                {"warning_type": "DAILY_LIFE", "sentence": "복용 중 음주를 피할 것", "life_flags": ["ALCOHOL"], "is_emergency": False}]},
             {"item_name": "나", "timing_text": None, "ud": ["식전에 복용한다."], "warnings": [
                {"warning_type": "DAILY_LIFE", "sentence": "알코올 섭취는 위험을 높일 수 있다", "life_flags": ["ALCOHOL"], "is_emergency": False}]},
             {"item_name": "다", "timing_text": None, "ud": [], "warnings": []}]
    h = answer_preset("GEN-HOWTO", items)["headline"].splitlines()
    assert "처방전 기준 식후 30분" in h[0] and "식전" in h[1] and "약사에게 문의" in h[2]
    a = answer_preset("GEN-ALCOHOL", items)["headline"].splitlines()
    assert "술은 피하세요" in a[0] and "약사에게 확인" in a[1] and "약사에게 문의" in a[2]
    assert "마셔도 된다" not in " ".join(a)


def test_empty_stomach_is_concrete_and_asks_get_visit_questions():
    from app.services.chat_builder import answer_preset
    items = [{"item_name": "가", "timing_text": None, "ud": ["공복시에는 복용을 피하는 것이 바람직하다."], "warnings": []},
             {"item_name": "나", "timing_text": None, "ud": [], "warnings": []}]
    r = answer_preset("GEN-HOWTO", items)
    assert "빈속" in r["headline"].splitlines()[0]
    assert len(r["visit_questions"]) == 2 and r["visit_questions"][1].startswith("나:")
