"""이름 정확 일치 자동 확인 규칙. DB 대신 가짜 연결을 쓴다."""
import asyncio

from app.services import matching


class Conn:
    def __init__(self, exact, name_rows=None, base=None, form=None):
        self.exact, self.name_rows, self.base, self.form = exact, name_rows or [], base or [], form or []

    async def execute_query_dict(self, sql, values):
        if sql is matching.SQL_NAME_EXACT:
            return self.exact
        if sql is matching.SQL_NAME_FORM:
            return self.form
        if sql is matching.SQL_NAME_BASE:
            return self.base
        if sql is matching.SQL_NAME:
            return self.name_rows
        return []


ROW = dict(item_seq="1", item_name="클라리틴정10mg", entp_name="x", ingredient="y", has_ingr_code=True)


def run(conn, name="클라리틴정10mg", edi=None):
    return asyncio.run(matching.match_one(conn, {"name": name, "edi_code": edi}))


def test_single_exact_name_is_auto():
    r = run(Conn([ROW]))
    assert r["confirmed_by"] == "AUTO" and r["matched_item_seq"] == "1" and r["needs_review"] is False


def test_two_same_names_not_auto():
    r = run(Conn([ROW, {**ROW, "item_seq": "2"}], [dict(ROW, score=0.9)]))
    assert r["confirmed_by"] is None


def test_no_exact_goes_to_review():
    r = run(Conn([], [dict(ROW, score=0.5)]))
    assert r["confirmed_by"] is None and r["needs_review"] is True


def test_base_name_unique_is_auto_with_strength_flag():
    r = run(Conn([], base=[ROW]), name="무코스타정100mg")
    assert r["confirmed_by"] == "AUTO" and r["candidates"][0]["strength_unchecked"] is True


def test_base_name_two_items_not_auto():
    r = run(Conn([], [dict(ROW, score=0.5)], base=[ROW, {**ROW, "item_seq": "2"}]), name="무코스타정100mg")
    assert r["confirmed_by"] is None


def test_form_missing_unique_is_auto():
    r = run(Conn([], form=[ROW]), name="노바스크5mg")
    assert r["confirmed_by"] == "AUTO" and r["candidates"][0]["form_unchecked"] is True


def test_form_two_items_not_auto():
    r = run(Conn([], [dict(ROW, score=0.5)], form=[ROW, {**ROW, "item_seq": "2"}]), name="노바스크5mg")
    assert r["confirmed_by"] is None
