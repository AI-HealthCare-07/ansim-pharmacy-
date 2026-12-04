"""확인 목록에 붙는 약 상태(medicine_status) 검사. DB 대신 가짜 연결을 쓴다."""
import asyncio

from app.apis.v1.review_routers import medicine_status


class FakeConn:
    def __init__(self, rows):
        self.rows = rows

    async def execute_query_dict(self, sql, values):
        return self.rows


BASE = dict(item_seq="1", item_name="x", cancel_name="정상", hira_codes=[], has_hira_code=False,
            permit_m_count=0, has_permit_text=False, dur_direct_types=[], rule_linked_codes=0,
            rule_total_codes=0, dur_ingr_codes=[], kind=None, kind_source=None, dur_kinds=[],
            dur_m_codes=[], dur_types_no_code=[], std_generic_codes=[])


def run(**kw):
    return asyncio.run(medicine_status(FakeConn([{**BASE, **kw}]), "1"))


def test_no_row_returns_none():
    assert asyncio.run(medicine_status(FakeConn([]), "1")) is None


def test_unresolved_has_no_dur_word_and_says_unknown():
    s = run()
    assert s["ingredient_state"] == "UNRESOLVED" and s["link"] == "NONE"
    assert "DUR" not in " ".join(str(v) for v in s.values())
    assert "확인할 수 없어요" in s["kind_note"]


def test_direct_item_shown_but_link_stays_none():
    s = run(dur_direct_types=["분할주의"], dur_types_no_code=["분할주의"], std_generic_codes=["123"])
    assert s["ingredient_state"] == "CONFIRMED_STD" and s["link"] == "NONE"
    assert "분할주의" in s["dur_note"] and "DUR" not in s["dur_note"]


def test_kind_note_has_source():
    s = run(kind="전문의약품", kind_source="허가정보 SPCLTY_PBLC(전문/일반구분, 공식 정의 확인)")
    assert "전문의약품" in s["kind_note"] and "SPCLTY_PBLC" in s["kind_note"]
