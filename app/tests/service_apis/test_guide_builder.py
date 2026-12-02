from app.services.guide_builder import UNAVAILABLE, _josa, assemble_guide, permit_paragraphs

XML = """<DOC><SECTION><ARTICLE title=""><PARAGRAPH><![CDATA[1일 3회 식후 복용]]></PARAGRAPH></ARTICLE></SECTION></DOC>"""


def _item(seq, name, **kw):
    base = {"item_id": 1, "drug_name": name, "item_seq": seq, "item_name": name, "entp_name": "(주)가상",
            "ee": None, "ud": XML, "storage": None, "change_date": "20260101",
            "warnings": [], "dur_items": [], "status": None}
    base.update(kw)
    return base


def test_permit_paragraphs():
    assert permit_paragraphs(XML) == ["1일 3회 식후 복용"]
    assert permit_paragraphs(None) == [] and permit_paragraphs("<DOC>") == []


def test_unavailable_items_are_marked_not_invented():
    g = assemble_guide([_item("1", "가정")], [])
    it = g["items"][0]
    assert it["sections"]["usage"]["paragraphs"] == ["1일 3회 식후 복용"] and it["sections"]["usage"]["ref"] == 1
    assert it["sections"]["efficacy"]["unavailable"] == UNAVAILABLE
    assert it["sections"]["storage"]["unavailable"] == UNAVAILABLE
    assert it["no_warnings_note"] == UNAVAILABLE and it["dur_note"] and "안전" in g["pairs_note"] + it["dur_note"]
    assert g["ai_generated"] is False


def test_warnings_grouped_in_fixed_order_with_original_text():
    w = [{"warning_type": "ADVERSE", "article_title": "이상반응", "sentence": "구토", "is_emergency": False, "life_flags": []},
         {"warning_type": "CONTRAINDICATION", "article_title": "투여하지 말 것", "sentence": "과민증", "is_emergency": False, "life_flags": []}]
    g = assemble_guide([_item("1", "가정", warnings=w)], [])
    types = [x["type"] for x in g["items"][0]["warnings"]]
    assert types == ["SPECIAL_POP", "CONTRAINDICATION", "CAUTION", "ADVERSE", "DAILY_LIFE", "INTERACTION"]
    by = {x["type"]: x for x in g["items"][0]["warnings"]}
    assert by["CONTRAINDICATION"]["sentences"][0]["text"] == "과민증" and by["SPECIAL_POP"]["empty_note"]


def test_pairs_use_names_and_user_words():
    pr = [{"item_seq_a": "1", "item_seq_b": "2", "prohbt_content": "병용 금기", "remark": None, "notification_date": "20250101"}]
    g = assemble_guide([_item("1", "가정"), _item("2", "나정")], pr)
    assert g["pairs"][0]["drug_a"] == "가정" and g["pairs"][0]["drug_b"] == "나정" and g["pairs_note"] is None
    assert g["ask_professional"][0]["question"] == "가정과 나정을 함께 먹어도 되나요?"
    assert g["ask_professional"][0]["reason"] and g["off_label_note"] and g["service_scope"]


def test_josa():
    assert _josa("가정", "과", "와") == "과" and _josa("리바로", "과", "와") == "와" and _josa("ABC", "과", "와") == "와"


def test_emergency_items_are_original_sentences_on_top():
    w = [{"warning_type": "ADVERSE", "article_title": "이상반응", "sentence": "발진이 나타나면 투여를 즉시 중지하고 의사와 상의할 것", "is_emergency": True, "life_flags": []},
         {"warning_type": "ADVERSE", "article_title": "이상반응", "sentence": "구토", "is_emergency": False, "life_flags": []}]
    g = assemble_guide([_item("1", "가정", warnings=w)], [])
    assert [e["text"] for e in g["emergency_items"]] == ["발진이 나타나면 투여를 즉시 중지하고 의사와 상의할 것"]
    assert g["emergency_items"][0]["item_name"] == "가정" and g["emergency_items"][0]["ref"]
    assert assemble_guide([_item("1", "가정")], [])["emergency_items"] == []


def test_other_meds_answer_only_shapes_questions():
    qs = lambda a: [x["question"] for x in assemble_guide([_item("1", "가정")], [], None, a)["ask_professional"]]
    other = "지금 먹는 다른 약이나 영양제와 함께 먹어도 되나요?"
    assert other in qs(None) and other in qs("later") and other in qs("yes") and other not in qs("no")
    g = assemble_guide([_item("1", "가정")], [], None, "yes")
    assert "있다고" in g["ask_professional"][-1]["reason"]
    assert g["other_meds_question"]["choices"][0]["value"] == "yes"


def test_dur_item_labels_and_duplicates():
    d = [{"dur_type": "임부금기", "prohbt_content": "임부 안전성 미확립", "remark": None, "notification_date": "20210715"},
         {"dur_type": "임부금기", "prohbt_content": "임부 안전성 미확립", "remark": None, "notification_date": "20210715"},
         {"dur_type": "용량주의", "prohbt_content": None, "remark": None, "notification_date": "20210715"},
         {"dur_type": "노인주의", "prohbt_content": None, "remark": "고령자는 신중히", "notification_date": "20210715"}]
    g = assemble_guide([_item("1", "가정", dur_items=d)], [])
    out = g["items"][0]["dur_items"]
    assert [x["label"] for x in out] == ["임부 금기", "용량 주의", "고령자 주의"]
    assert out[1]["text"] is None and out[1]["remark"] is None and out[2]["text"] is None and out[2]["remark"]
    assert "약사" in g["items"][0]["dur_no_text_note"]
    assert assemble_guide([_item("1", "가정", dur_items=d[:1])], [])["items"][0]["dur_no_text_note"] is None


def test_permit_paragraphs_drops_table_markup():
    from app.services.guide_builder import permit_paragraphs, TABLE_NOTE
    xml = "<DOC><PARAGRAPH>하루 1회 드세요.</PARAGRAPH><PARAGRAPH>&lt;tbody&gt;&lt;tr&gt;&lt;td&gt;CLcr&lt;/td&gt;&lt;/tr&gt;&lt;/tbody&gt;</PARAGRAPH></DOC>"
    out = permit_paragraphs(xml)
    assert out[0] == "하루 1회 드세요." and out[-1] == TABLE_NOTE and not any("<" in x for x in out)


def test_응급카드_번호제거_과량문장_제외():
    from app.services.guide_builder import assemble_guide
    it = {"item_id": 1, "drug_name": "지르텍", "item_seq": "1", "item_name": "지르텍정", "entp_name": "x", "ee": None, "ud": None,
          "storage": None, "change_date": None, "dur_items": [], "status": None, "added": True,
          "warnings": [
              {"warning_type": "ADVERSE", "article_title": "a", "sentence": "과량을 투여했을 때에는 즉시 대증요법과 지지요법을 시작한다.", "is_emergency": True, "life_flags": []},
              {"warning_type": "ADVERSE", "article_title": "a", "sentence": "13) 숨쉬기 힘들면 즉시 투여를 중지하고 의사와 상의한다.", "is_emergency": True, "life_flags": []}]}
    g = assemble_guide([it], [], [], None)
    assert [e["text"] for e in g["emergency_items"]] == ["숨쉬기 힘들면 즉시 투여를 중지하고 의사와 상의한다."]
    assert g["items"][0]["added"] is True


def test_항암제_구분과_안내():
    from app.services.guide_builder import assemble_guide, is_anticancer
    assert is_anticancer("04210", "항악성종양제") and is_anticancer("04290", None) and is_anticancer("429", None) and is_anticancer(None, "기타의 종양치료제")
    assert not is_anticancer("114", "해열진통소염제") and not is_anticancer(None, None)
    it = {"item_id": 1, "drug_name": "자이티가", "item_seq": "1", "item_name": "자이티가정", "entp_name": "x", "ee": None, "ud": None,
          "storage": None, "change_date": None, "dur_items": [], "status": None, "warnings": [], "anticancer": True}
    g = assemble_guide([it], [], [], None)
    assert "병용해도 된다는 뜻이 아니니" in g["anticancer_note"]
    assert "인정되는 병용요법" in g["ask_professional"][0]["question"]
    it["anticancer"] = False
    assert assemble_guide([it], [], [], None)["anticancer_note"] is None


def test_희귀의약품_안내와_ATC_항암제():
    from app.services.guide_builder import assemble_guide, is_anticancer
    assert is_anticancer(None, None, "L01XX23") and not is_anticancer(None, None, "J01CR02")
    it = {"item_id": 1, "drug_name": "x", "item_seq": "1", "item_name": "희귀약정", "entp_name": "x", "ee": None, "ud": None,
          "storage": None, "change_date": None, "dur_items": [], "status": None, "warnings": [], "rare": True}
    g = assemble_guide([it], [], [], None)
    assert "희귀의약품으로 지정된 약" in g["rare_note"] and "희귀의약품이라고 들었어요" in g["ask_professional"][0]["question"]


def test_승인_확인_분류_안내():
    """사전승인·중증질환 약제는 분류별 안내와 병원·약국에 물어볼 질문이 붙는다(승인 여부는 판정하지 않는다)."""
    from app.services.approval import approval_notes
    items = [{"item_name": "솔리리스주", "approval": ["PRIOR_APPROVAL"]},
             {"item_name": "가나다정", "approval": []},
             {"item_name": "라마바주", "approval": ["PRIOR_APPROVAL", "SEVERE_DISEASE"]}]
    notes = {n["category"]: n for n in approval_notes(items)}
    assert notes["PRIOR_APPROVAL"]["drugs"] == ["솔리리스주", "라마바주"]
    assert notes["SEVERE_DISEASE"]["drugs"] == ["라마바주"]
    assert "확인하지 못" in notes["PRIOR_APPROVAL"]["text"]
    assert approval_notes([{"item_name": "가나다정"}]) == []


def test_병용_금기_쌍_방향만_다른_중복은_한_번만():
    from app.services.guide_builder import assemble_guide
    items = [{"item_seq": "1", "item_name": "가정", "drug_name": "가정", "warnings": [], "dur_items": [], "ud": None, "ee": None, "storage": None},
             {"item_seq": "2", "item_name": "나주", "drug_name": "나주", "warnings": [], "dur_items": [], "ud": None, "ee": None, "storage": None}]
    pairs = [{"item_seq_a": "1", "item_seq_b": "2", "prohbt_content": "위장관계 이상반응"},
             {"item_seq_a": "2", "item_seq_b": "1", "prohbt_content": "위장관계 이상반응"}]
    g = assemble_guide(items, pairs)
    assert len(g["pairs"]) == 1
