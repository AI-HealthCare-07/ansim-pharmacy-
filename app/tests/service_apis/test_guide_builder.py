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


def test_emergency_card_sentence_rules():
    """응급 카드 허용 규칙. 오탐(경과관찰 후 중지)은 올리지 않고, 즉시 조치·119급 증상만 올린다."""
    from app.services.guide_builder import is_emergency_card_sentence as f
    # 올려야 하는 것
    assert f("과민증상(얼굴부기, 호흡곤란, 땀이 남, 저혈압, 쇽)")
    assert f("발진이 나타나면 투여를 즉시 중지하고 의사와 상의할 것")
    assert f("숨쉬기 힘들면 즉시 투여를 중지하고 의사와 상의한다.")
    # 올리면 안 되는 것(2026-12-03 일양쌍화탕액 사례 등)
    assert not f("근병증이 나타날 수 있으므로, 관찰을 충분히 하고 무력감, 사지경련, 마비 등의 이상이 확인되는 경우 복용을 중지할 것.")
    assert not f("이상이 있으면 복용을 중지하고 의사와 상의할 것")
    assert not f("정기적으로 간기능 검사를 하고 이상시 투여를 중단한다")
    assert not f("숨겨진 위험이 있을 수 있다")


def test_emergency_card_sentence_rules_from_db_audit():
    """2026-12-03 DB 점검(check_emergency_cards.py)에서 찾은 오탐/낱말 조각 사례."""
    from app.services.guide_builder import is_emergency_card_sentence as f
    assert not f("⦁호흡곤란")
    assert not f("알려지지 않는 빈도 : 아나필락시스 쇽을 포함한 과민증, 아나필락시스 반응이 마취 중에 보고된 적이 있다.")
    assert not f("6) 면역계, 피부 및 피하(피부밑)조직 : 광과민증, 드물게 과민증 및 과민성 쇼크, 때때로 부기, 가려움이 나타날 수 있다")
    assert not f("2) 장기 투여 시 감작현상이 나타날 수 있으므로 주의하여 사용하고, 만약 감작증상이 나타날 경우에는 즉시 투여를 중지하고 적절한 처치를 한다.")
    assert not f("진전(떨림), 경련 등의 중독한 증상이 나타날 수 있으므로 충분히 관찰하고 이러한 증상이 나타나면 즉시 사용을 중지하고 적절한 처치를 한다")
    assert f("1) 이 약 복용중 새로운 피부/점막 손상이 나타나면 즉시 복용을 중지하고 전문가의 상담을 받으십시오.")
    assert f("쇽(아나필락시) : 복용후 바로 두드러기, 부종(부기), 가슴답답함 등과 함께 숨쉬기 곤란함 등이 나타날 수 있다.")


def test_emergency_card_sentence_rules_second_audit():
    """2026-12-03 2차 점검에서 찾은 사례: 과량 처치·계통 나열·앞뒤가 잘린 조각·목록 없이 '다음과 같은'."""
    from app.services.guide_builder import is_emergency_card_sentence as f
    assert not f("1) 장기간에 걸쳐 국소용 의약품을 사용하면 감작현상이 발생할 수 있으므로 이 경우 치료를 즉시 중단하고 필요하면 적절한 치료를 수행해야 한다.")
    assert not f("만일 구토가 성공적이지 못하거나 금기 사항일 경우는 위세척을 실시하여야 한다. 응급처치 이후 환자는 지속적으로 관찰되어야 한다.")
    assert not f("(10) 기타 : 식욕변화, 언어장애, 드물게 아나필락시스(과민성)/아나필락시모양 반응(두드러기)")
    assert not f("창백하고, 손발이 차고, 식은땀, 숨쉬기 곤란함 등이 나타날 수 있다.")
    assert not f("나타나는 경우에는 즉시 투여를 중지하고, 의사 또는 약사와 상의한다. 또한, 드물게")
    assert not f("1) 사용 후 다음과 같은 증상이 나타난 경우에는 즉시 사용을 중지한다.")
    assert f("2) 심장 또는 신부전증이 나타날 경우 즉시 의사와 상의할 것.")


def test_같은_약이_또_올라오면_중복_처방으로_표시():
    g = assemble_guide([_item("1", "가정500밀리그램")], [], dups=[{"kind": "SAMEDRUG", "seqs": ["1"], "label": None}])
    assert g["dup_groups"] and g["dup_groups"][0]["drugs"] == ["가정500밀리그램"]
    assert any(a.get("level") == "DUP" and "중복 처방" in a["question"] for a in g["ask_professional"])
