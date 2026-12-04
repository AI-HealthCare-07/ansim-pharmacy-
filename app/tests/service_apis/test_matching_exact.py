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


def test_ingredient_base():
    assert matching.ingredient_base("디멘히드리네이트정 50mg") == "디멘히드리네이트"
    assert matching.ingredient_base("디멘히드리네이트정50밀리그람") == "디멘히드리네이트"
    assert matching.ingredient_base("정") is None and matching.ingredient_base("A정") is None


class ConnI(Conn):
    def __init__(self, ingr, **kw):
        super().__init__([], **kw)
        self.ingr = ingr

    async def execute_query_dict(self, sql, values):
        if sql is matching.SQL_NAME_INGR:
            return self.ingr
        return await super().execute_query_dict(sql, values)


def test_ingredient_name_unique_is_auto():
    r = run(ConnI([dict(ROW, item_name="보나링에이정(디멘히드리네이트)")]), name="디멘히드리네이트정 50mg")
    assert r["confirmed_by"] == "AUTO" and r["candidates"][0]["ingredient_name_match"] is True


def test_ingredient_name_two_items_candidates_only():
    r = run(ConnI([ROW, {**ROW, "item_seq": "2"}]), name="디멘히드리네이트정 50mg")
    assert r["confirmed_by"] is None and r["matched_item_seq"] is None and len(r["candidates"]) == 2


def test_loose_uses_ingredient_name():
    r = asyncio.run(matching.match_loose(ConnI([ROW]), "디멘히드리네이트정 50mg"))
    assert r and r["matched_item_seq"] == "1" and r["loose"] is True


def test_name_variants_글자_읽기_오류():
    from app.services.matching import name_variants
    v = name_variants("세레브렉스캡슬200mg")
    assert v[0] == "세레브렉스캡슬200mg"
    assert "세레브렉스캡슐200mg" in v and "쎄레브렉스캡슐200mg" in v
    assert name_variants("알레그라정180mg") == ["알레그라정180mg"]
    assert name_variants("") == [""]


class ConnP(Conn):
    def __init__(self, prefixed, name_rows=None):
        super().__init__([], name_rows)
        self.prefixed = prefixed

    async def execute_query_dict(self, sql, values):
        if sql is matching.SQL_NAME_PREFIXED:
            return self.prefixed
        return await super().execute_query_dict(sql, values)


def test_maker_prefixed_name_is_candidate_only():
    """처방전 '록소닌정60mg', 공식 '동화록소닌정'(제조사 동화약품): 후보로만 두고 자동 확인하지 않는다."""
    row = dict(ROW, item_seq="9", item_name="동화록소닌정(록소프로펜나트륨수화물)", entp_name="동화약품(주)")
    r = run(ConnP([row], [dict(ROW, item_seq="2", item_name="록소펜정60밀리그램", score=0.5)]), name="록소닌정60mg")
    assert r["confirmed_by"] is None and r["matched_item_seq"] is None
    assert r["candidates"][0]["item_seq"] == "9" and r["candidates"][0]["maker_prefix_match"] is True
