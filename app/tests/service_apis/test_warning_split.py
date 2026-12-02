import pytest

from app.services.warning_split import classify_title, split_nb

XML = """<DOC title="사용상의주의사항" type="NB"><SECTION title="">
<ARTICLE title="1. 다음 환자에게는 투여하지 말 것"><PARAGRAPH><![CDATA[1) 과민증 환자]]></PARAGRAPH><PARAGRAPH><![CDATA[2) 사구체여과율 &lt;60mL/min/1.73m<sup>2</sup>]]></PARAGRAPH></ARTICLE>
<ARTICLE title="2. 일반적 주의"><PARAGRAPH><![CDATA[졸음이 올 수 있으므로 운전을 하지 말 것]]></PARAGRAPH></ARTICLE>
<ARTICLE title="3. 과량투여시의 처치"><PARAGRAPH><![CDATA[처치]]></PARAGRAPH></ARTICLE>
</SECTION></DOC>"""


@pytest.mark.parametrize("title,expected", [
    ("1. 다음 환자에게는 투여하지 말 것.", ("CONTRAINDICATION", False)),
    ("다음 환자에는 신중히 투여할 것", ("CAUTION", False)),
    ("다음과 같은 사람은 이 약을 복용하기 전에 의사, 치과의사, 약사와 상의할 것.", ("CAUTION", False)),
    ("다음과 같은 경우 이 약의 복용을 즉각 중지하고 의사, 약사와 상의할 것.", ("CAUTION", True)),
    ("이 약을 복용하는 동안 다음 의약을 복용하지 말 것.", ("INTERACTION", False)),
    ("이상반응", ("ADVERSE", False)), ("일반적 주의", ("DAILY_LIFE", False)),
    ("상호작용", ("INTERACTION", False)), ("임부 및 수유부에 대한 투여", ("SPECIAL_POP", False)),
    ("고령자에 대한 투여", ("SPECIAL_POP", False)),
    ("과량투여시의 처치", None), ("경고", None), ("기타", None), ("", None),
])
def test_classify_title(title, expected):
    assert classify_title(title) == expected


def test_split_keeps_original_text_and_skips_unknown():
    ws, skipped = split_nb(XML)
    assert skipped == 1
    assert [w.warning_type for w in ws] == ["CONTRAINDICATION", "CONTRAINDICATION", "DAILY_LIFE"]
    assert ws[1].sentence == "2) 사구체여과율 <60mL/min/1.73m2"   # 태그 제거, 엔티티 복원, 내용은 그대로
    assert ws[2].life_flags == ["DROWSY", "DRIVING"] and ws[0].sentence_seq == 1 and ws[1].sentence_seq == 2


def test_broken_xml():
    with pytest.raises(ValueError):
        split_nb("<DOC><ARTICLE>")


def test_표_문단은_건너뛰고_응급은_문장단위():
    from app.services.warning_split import split_nb
    xml = ("<DOC><CHAPTER><ARTICLE title='1. 다음과 같은 경우 복용을 즉각 중지하고 의사와 상의할 것'>"
           "<PARAGRAPH><![CDATA[호흡곤란이 나타나면 즉시 복용을 중지하고 의사와 상의한다.]]></PARAGRAPH>"
           "<PARAGRAPH><![CDATA[과량을 투여했을 때에는 대증요법을 시작한다.]]></PARAGRAPH>"
           "<PARAGRAPH><![CDATA[<tbody><tr><td>가려움</td></tr></tbody>]]></PARAGRAPH>"
           "<PARAGRAPH>13) 세티리진 투여 중단 후 가려움증이 보고되었다.</PARAGRAPH>"
           "<PARAGRAPH>피부가 가려울 수 있다.</PARAGRAPH>"
           "</ARTICLE></CHAPTER></DOC>")
    ws, _ = split_nb(xml)
    by = {w.sentence: w.is_emergency for w in ws}
    assert not any("tbody" in w.sentence for w in ws)
    assert by["호흡곤란이 나타나면 즉시 복용을 중지하고 의사와 상의한다."] is True
    assert by["과량을 투여했을 때에는 대증요법을 시작한다."] is False
    assert by["피부가 가려울 수 있다."] is False
    assert by["13) 세티리진 투여 중단 후 가려움증이 보고되었다."] is False
