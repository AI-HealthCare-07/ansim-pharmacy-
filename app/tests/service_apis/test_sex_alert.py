from app.services.sex_alert import sex_alerts

SILDENAFIL = {"item_name": "자이그라정50밀리그램", "dur_items": [
    {"type": "임부금기", "text": "(폐동맥고혈압 치료시 제외)여성에게 사용할 수 없음동물실험에서 착상률 감소"}]}
TADALAFIL = {"item_name": "타다라필정", "dur_items": [{"type": "임부금기", "text": "여성에게 사용할 수 없음"}]}
GLIBEN = {"item_name": "글리벤클라미드정", "dur_items": [{"type": "임부금기", "text":
    "설포닐우레아계 약물은 태반을 통과한다.동물실험에서 기형발생 작용이 보고되고 있으므로 임부 또는 임신할 가능성이 있는 여성에게는 투여하지 않는다"}]}
PLAIN = {"item_name": "타이레놀", "dur_items": [{"type": "임부금기", "text": "임부에게 주의"}]}


def test_female_gets_alert_with_exception():
    r = sex_alerts([SILDENAFIL, PLAIN], "F")
    assert len(r) == 1 and r[0]["item_name"] == "자이그라정50밀리그램"
    assert r[0]["statement"].startswith("여성에게 사용할 수 없")
    assert r[0]["exception"] == "폐동맥고혈압 치료시 제외"


def test_other_ed_drugs_also_alert():
    assert [a["item_name"] for a in sex_alerts([SILDENAFIL, TADALAFIL], "FEMALE")] == ["자이그라정50밀리그램", "타다라필정"]


def test_pregnancy_wording_is_not_a_sex_alert():
    assert sex_alerts([GLIBEN], "F") == []


def test_male_unknown_and_empty_get_none():
    assert sex_alerts([SILDENAFIL], "M") == [] and sex_alerts([SILDENAFIL], None) == [] and sex_alerts([], "F") == []


def test_male_rule():
    it = {"item_name": "가상약", "dur_items": [{"type": "x", "text": "남성에게 투여하지 말 것"}]}
    assert len(sex_alerts([it], "M")) == 1 and sex_alerts([it], "F") == []
