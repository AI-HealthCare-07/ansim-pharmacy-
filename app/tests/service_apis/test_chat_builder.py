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
    assert len(r["visit_questions"]) == 1 and r["citations"] == []  # 눌린 상황 그대로 1개만(덧붙이지 않는다)
    assert len(answer_preset("SIT-MISSED", ITEMS)["visit_questions"]) == 1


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
    h = answer_preset("GEN-HOWTO", items)["headline"].splitlines()[1:]  # 첫 줄은 호칭 안내
    assert "처방전 기준 식후 30분" in h[0] and "식전" in h[1] and "약사에게 문의" in h[2]
    a = answer_preset("GEN-ALCOHOL", items)["headline"].splitlines()[1:]
    assert "술은 피하세요" in a[0] and "약사에게 확인" in a[1] and "약사에게 문의" in a[2]
    assert "마셔도 된다" not in " ".join(a)


def test_empty_stomach_is_concrete_and_asks_get_visit_questions():
    from app.services.chat_builder import answer_preset
    items = [{"item_name": "가", "timing_text": None, "ud": ["공복시에는 복용을 피하는 것이 바람직하다."], "warnings": []},
             {"item_name": "나", "timing_text": None, "ud": [], "warnings": []}]
    r = answer_preset("GEN-HOWTO", items)
    assert "빈속" in r["headline"].splitlines()[1]
    assert len(r["visit_questions"]) == 2 and r["visit_questions"][1].startswith("나:")


def test_clean_sentence_strips_table_heading_and_drops_fragments():
    from app.services.chat_builder import clean_sentence
    assert clean_sentence("4) 안질환 11) 감염 흔하게: 피로") is None
    assert clean_sentence("13) 기계 조작 및 운전에 대한 영향 10) 심한 부상 : 이 약은 졸음을 유발할 수 있으며 운전에 주의한다") \
        == "이 약은 졸음을 유발할 수 있으며 운전에 주의한다"
    assert clean_sentence("졸음이 나타날 수 있으므로 운전에 주의하십시오.") == "졸음이 나타날 수 있으므로 운전에 주의하십시오."


def test_brief_cuts_long_sentence_at_boundary_and_bullet_fragment_dropped():
    from app.services.chat_builder import brief, clean_sentence
    long = "운전에 주의한다. " + "또한 저혈당에 대하여 충분히 주의시킨다. " * 20
    b = brief(long.strip())
    assert b.startswith("운전에 주의한다.") and len(b) < 260 and b.endswith("…")
    assert brief("짧은 문장이다.") == "짧은 문장이다."
    assert clean_sentence("· 정신질환 : 식욕부진 활력징후 및 심전도 시타글립틴과 메트포르민의 초기 요법") is None


def test_howto_prefers_easy_use_text():
    from app.services.chat_builder import answer_preset
    items = [{"item_seq": "1", "item_name": "지르텍정", "timing_text": None, "ud": [],
              "easy_use": "이 약은 식후에 물과 함께 드십시오.", "warnings": []}]
    a = answer_preset("GEN-HOWTO", items)
    assert a["answer_status"] == "ANSWERED" and "식후" in a["headline"]
    assert a["citations"][0]["source_title"].startswith("식약처 e약은요")


def test_easy_words_validate_guards():
    from app.services.easy_words import validate
    src = "졸음을 일으킬 수 있으므로 운전을 하지 마십시오."
    assert validate("· 리리카: 졸음이 올 수 있어요. 운전은 하지 마세요.", ["리리카"], src)
    assert validate("· 리리카: 3시간 뒤에 드세요.", ["리리카"], src) is None      # 원문에 없는 숫자
    assert validate("· 리리카: 괜찮아요.", ["리리카"], src) is None               # 허락 표현
    assert validate("리리카: 졸려요.", ["리리카"], src) is None                    # 형식


def test_validate_guide_통과와_거름():
    from app.services import easy_words
    import json
    drugs = [{"n": 1, "name": "지르텍정", "efficacy": "알레르기성 비염", "usage": "1일 1회 1정을 복용한다", "caution": "졸음이 올 수 있다"},
             {"n": 2, "name": "A정", "efficacy": "두통", "usage": "", "caution": ""}]
    ok = json.dumps([
        {"n": 1, "use": "콧물·재채기에 쓰는 약이에요.", "how": "하루 1번 1알 먹어요.", "caution": "졸리면 약사에게 물어보세요."},
        {"n": 2, "use": "머리가 아플 때 써요.", "how": "아무 말", "caution": "아무 말"}], ensure_ascii=False)
    r = easy_words.validate_guide(ok, drugs)
    assert r[1]["how"] == "하루 1번 1알 먹어요."
    assert r[2]["how"] == easy_words.NO_HOW and r[2]["caution"] == easy_words.NO_CAUTION  # 원문 없는 칸은 고정 문구
    bad_num = json.dumps([{"n": 1, "use": "비염에 써요.", "how": "하루 3번 먹어요.", "caution": "졸리면 약사에게 물어보세요."}], ensure_ascii=False)
    assert easy_words.validate_guide(bad_num, drugs) == {}  # 원문에 없는 숫자(3)
    bad_word = json.dumps([{"n": 1, "use": "비염에 써요.", "how": "하루 1번 먹어요.", "caution": "술은 마셔도 돼요."}], ensure_ascii=False)
    assert easy_words.validate_guide(bad_word, drugs) == {}  # 허락 표현
    assert easy_words.validate_guide("JSON 아님", drugs) == {}
    fenced = "```json\n" + ok + "\n```"
    assert 1 in easy_words.validate_guide(fenced, drugs)


def test_병용_답변_조합_있음_없음_약하나():
    from app.services.chat_builder import answer_pairs
    from app.services.chat_safety import route_topic
    items = [{"item_seq": "1", "item_name": "A정(가나)"}, {"item_seq": "2", "item_name": "B정"}]
    r = answer_pairs(items, [{"item_seq_a": "1", "item_seq_b": "2", "prohbt_content": "함께 투여하지 말 것"}])
    assert "A정 + B정" in r["content"] and r["citations"][0]["quoted_text"] == "함께 투여하지 말 것" and "약사" in r["headline"]
    none = answer_pairs(items, [])
    assert "안전하다는 뜻은 아니에요" in none["headline"] and not none["citations"]
    one = answer_pairs(items[:1], [])
    assert "약이 하나라서" in one["headline"]
    assert route_topic("이 약이랑 다른 약 같이 먹어도 되나요?") == "GEN-INTERACT"
    assert route_topic("술이랑 같이 먹어도 되나요?") == "GEN-ALCOHOL"  # 술 질문이 먼저


def test_병용_답변_항암제_안내():
    from app.services.chat_builder import answer_pairs
    items = [{"item_seq": "1", "item_name": "자이티가정", "anticancer": True}, {"item_seq": "2", "item_name": "B정"}]
    r = answer_pairs(items, [])
    assert "병용해도 된다는 뜻이 아니니" in r["headline"] and r["visit_questions"][-1].startswith("◆ 함께 쓰는 약의 조합")
    lines = r["headline"].split("\n")
    assert r["headline_levels"][len(lines) - 1] == "APR" and len(r["headline_levels"]) == len(lines)  # 승인 절차 줄은 APR 단계


def test_상담_병용_답_방향만_다른_중복은_한_번만():
    from app.services.chat_builder import answer_pairs
    items = [{"item_seq": "1", "item_name": "가정"}, {"item_seq": "2", "item_name": "나주"}]
    pairs = [{"item_seq_a": "1", "item_seq_b": "2", "prohbt_content": "위장관계"}, {"item_seq_a": "2", "item_seq_b": "1", "prohbt_content": "위장관계"}]
    res = answer_pairs(items, pairs)
    assert res["content"].count("가정 + 나주") + res["content"].count("나주 + 가정") == 1


def test_한약_건강식품_질문은_살펴볼_수_없다고_알리고_질문을_만든다():
    from app.services.chat_builder import answer_preset
    h = answer_preset("SUP-HERBAL", [])
    f = answer_preset("SUP-FOOD", [])
    assert "살펴볼 수 없어요" in h["content"] and "한약" in h["visit_questions"][0] and not h["citations"]
    assert "살펴볼 수 없어요" in f["content"] and "건강식품" in f["visit_questions"][0]


def test_효능_효과_답은_허가_원문만_보여_준다():
    from app.services.chat_builder import answer_preset
    items = [{"item_seq": "1", "item_name": "가정", "ee": ["관절염의 증상과 징후의 완화"]},
             {"item_seq": "2", "item_name": "나정", "ee": []}]
    r = answer_preset("GEN-EFFICACY", items)
    assert r["answer_status"] == "ANSWERED" and "처방한 의사와 조제한 약사에게" in r["headline"]
    assert r["citations"][0]["quoted_text"] == "관절염의 증상과 징후의 완화" and "나정: 허가 문서에서 효능·효과 문구를 찾지 못했어요" in r["content"] and len(r["citations"]) == 1
    assert answer_preset("GEN-EFFICACY", [items[1]])["answer_status"] == "NO_EVIDENCE"
    mix = [{"item_seq": "1", "item_name": "가정", "ee": ["* 180 mg", "알레르기 피부질환 관련 증상의 완화"]}, items[1]]
    r2 = answer_preset("GEN-EFFICACY", mix)
    assert "* 180 mg" not in r2["content"] and "나정: 허가 문서에서 효능·효과 문구를 찾지 못했어요" in r2["content"]


def test_효능_본문이_ARTICLE_제목에만_있어도_읽는다():
    from app.services.guide_builder import permit_paragraphs
    xml = ('<DOC title="효능효과" type="EE"><SECTION title="">'
           '<ARTICLE title="1. 골관절염(퇴행관절염)의 증상이나 징후의 완화" />'
           '<ARTICLE title="2. 급성 통증의 완화" /></SECTION></DOC>')
    assert permit_paragraphs(xml) == []  # 용법·주의 본문에는 제목을 섞지 않는다
    got = permit_paragraphs(xml, include_titles=True)
    assert got == ["1. 골관절염(퇴행관절염)의 증상이나 징후의 완화", "2. 급성 통증의 완화"]
    xml2 = '<DOC type="EE"><SECTION><ARTICLE title=""><PARAGRAPH tagName="p">알레르기 비염 증상 완화</PARAGRAPH></ARTICLE></SECTION></DOC>'
    assert permit_paragraphs(xml2, include_titles=True) == ["알레르기 비염 증상 완화"]


def test_easy_words_ungrounded_body_term():
    from app.services.easy_words import ungrounded
    assert ungrounded("심장 질환이 있으면 약사에게 물어보세요.", "졸릴 수 있습니다. 임부에 대한 안전성 미확립.")
    assert not ungrounded("심장이 불규칙하게 뛰면 약사에게 물어보세요.", "맥박이 불규칙해지면 투여를 중지한다.")


def test_easy_words_ungrounded_no_false_positive():
    from app.services.easy_words import ungrounded
    assert not ungrounded("시간을 지켜 먹고 위험하면 약사에게 물어보세요.", "아침 식후 30분에 먹습니다.")
    assert ungrounded("간 질환이 있으면 약사에게 물어보세요.", "졸릴 수 있습니다.")


def test_같은_성분_효능군_중복_안내와_근거():
    from app.services.chat_builder import answer_pairs
    from app.services.dup_check import group_dups
    items = [{"item_seq": "1", "item_name": "타이레놀정500밀리그램(아세트아미노펜)"}, {"item_seq": "2", "item_name": "타이레놀콜드-에스정"}, {"item_seq": "3", "item_name": "C정"}]
    g = group_dups([{"item_seq": "1", "effect_name": "해열진통소염제"}, {"item_seq": "3", "effect_name": "해열진통소염제"}, {"item_seq": "2", "effect_name": "감기약"}],
                   [{"item_seq": "1", "main_ingredient_code": "X1"}, {"item_seq": "2", "main_ingredient_code": "X1"}])
    assert [d["kind"] for d in g] == ["INGREDIENT", "EFFECT"]
    r = answer_pairs(items, [], g)
    assert "같은 성분" in r["content"] and "같은 효능군(해열진통소염제)" in r["content"] and len(r["citations"]) == 2
    assert "안전하다는 뜻은 아니에요" not in (r["headline"] or "").split("같은 성분")[-1]
    assert group_dups([], []) == []


def test_허가정보_주성분_복합제도_성분_하나만_겹치면_같은_성분():
    from app.services.dup_check import group_dups
    g = group_dups([], [], [{"item_seq": "1", "main_item_ingr": "[M040357]아세트아미노펜"},
                            {"item_seq": "2", "main_item_ingr": "[M040357]아세트아미노펜|[M999]슈도에페드린염산염"}])
    assert g == [{"kind": "INGREDIENT", "label": "아세트아미노펜", "source": "MFDS", "seqs": ["1", "2"]}]


def test_성분_이름이_같으면_코드가_달라도_같은_성분_제형표시는_뺀다():
    from app.services.dup_check import group_dups
    g = group_dups([], [], [{"item_seq": "1", "main_item_ingr": "[M040353]아세트아미노펜"},
                            {"item_seq": "2", "main_item_ingr": "[M262287]아세트아미노펜 과립"},
                            {"item_seq": "3", "main_item_ingr": "[M1]이부프로펜"}])
    assert g == [{"kind": "INGREDIENT", "label": "아세트아미노펜", "source": "MFDS", "seqs": ["1", "2"]}]


def test_직접_입력_판단_질문은_약사_문의로_안내():
    from app.services.chat_builder import answer_preset
    from app.services.chat_safety import is_decision_question as d, route_topic
    assert d("졸려도 운전해야 하는데 어떻게 하나요") and route_topic("졸려도 운전해야 하는데 어떻게 하나요") == "GEN-DROWSY"
    assert d("운전해도 괜찮나요") and d("두통이 있는데 타이레놀 먹어도 돼요")
    assert not d("이 약은 언제 먹어요") and not d("졸음 주의 문구가 있나요")
    r = answer_preset("BND-DECIDE", [])
    assert r["is_refusal"] and "약사·병원에 문의" in r["content"]
