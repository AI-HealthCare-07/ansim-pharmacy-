"""활성 품목이 없을 때 공식 허가 상태만 알리는 규칙 검사. 가짜 연결을 쓴다."""
import asyncio

from app.services.inactive_status import official_status


class FakeConn:
    def __init__(self, rows):
        self.rows = rows
        self.calls = 0

    async def execute_query_dict(self, sql, values):
        self.calls += 1
        return self.rows


def run(rows, name="라니드정"):
    return asyncio.run(official_status(FakeConn(rows), name))


def test_expired():
    r = run([{"cancel_name": "유효기간만료", "n": 2}])
    assert "유효기간이 만료" in r["note"] and r["statuses"] == ["유효기간만료"]


def test_withdrawn():
    assert "취하" in run([{"cancel_name": "취하", "n": 1}])["note"]


def test_cancelled_variants_share_note():
    for st in ("폐업", "취소", "행정(취소)"):
        assert "취소되거나 폐업" in run([{"cancel_name": st, "n": 1}])["note"]


def test_empty_status_is_not_treated_as_normal():
    r = run([{"cancel_name": "", "n": 1}])
    assert "적혀 있지 않아요" in r["note"] and "정상" not in r["note"]


def test_mixed_statuses_say_only_that_they_differ():
    r = run([{"cancel_name": "취하", "n": 1}, {"cancel_name": "", "n": 1}])
    assert "여러 개" in r["note"]
    assert "취하" not in r["note"]


def test_not_found_and_short_name_return_none():
    assert run([]) is None
    conn = FakeConn([{"cancel_name": "취하", "n": 1}])
    assert asyncio.run(official_status(conn, "a")) is None and conn.calls == 0
    assert asyncio.run(official_status(conn, None)) is None
