import asyncio

from app.services import matching
from app.services.reread import find_by_reread

ROW = dict(item_seq="1", item_name="쎄레브렉스캡슐200밀리그램(세레콕시브)", entp_name="x", ingredient="y", has_ingr_code=True)


class Conn:
    def __init__(self, hit_name):
        self.hit_name = hit_name

    async def execute_query_dict(self, sql, values):
        if sql is matching.SQL_NAME_EXACT and values[0] == self.hit_name:
            return [ROW]
        return []


def test_finds_line_and_auto_rule():
    lines = ["약 이름", "쎄레브렉스캡슐200mg", "통증을 줄이는 약"]
    r = asyncio.run(find_by_reread(Conn("쎄레브렉스캡슐200mg"), "세레브렉스캡슬200mg", lines))
    assert r and r["matched_item_seq"] == "1" and r["read_name"] == "쎄레브렉스캡슐200mg"


def test_not_found_returns_none():
    assert asyncio.run(find_by_reread(Conn("x"), "세레브렉스캡슬200mg", ["엉뚱한 글자"])) is None


def test_unrelated_line_not_used_even_if_exact():
    r = asyncio.run(find_by_reread(Conn("울트라셋정"), "세레브렉스캡슬200mg", ["울트라셋정"]))
    assert r is None


def test_only_form_and_unit_similar_line_not_used():
    """록소닌정60mg 와 지르텍정10mg 는 '정'·'0mg'만 닮는다. 같은 줄로 보면 안 된다(2026-12-04 발견)."""
    r = asyncio.run(find_by_reread(Conn("지르텍정10mg"), "록소닌정60mg", ["지르텍정10mg"]))
    assert r is None


def test_partly_shared_syllables_not_same_line():
    """트원스타(트윈스타 오독)와 무코스타는 '스타'만 같다(2026-12-04 DB 점검에서 발견)."""
    assert asyncio.run(find_by_reread(Conn("무코스타정100mg"), "트원스타정40/5mg", ["무코스타정100mg"])) is None
    assert asyncio.run(find_by_reread(Conn("타이레놀정500밀리그람"), "에페리손정50mg", ["타이레놀정500밀리그람"])) is None
