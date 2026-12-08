from pathlib import Path

GATE = "owner_check IN ('CONFIRMED_AUTO','CONFIRMED_SELF')"


def _src(p):
    return Path(p).read_text(encoding="utf-8")


def test_every_document_reader_requires_owner_check():
    assert _src("app/apis/v1/review_routers.py").count(GATE) == 1  # _get_doc: 항목·수정·확정이 모두 이걸 쓴다
    assert _src("app/apis/v1/guide_routers.py").count(GATE) == 3  # 안내서·쉬운 설명·시간표
    assert _src("app/apis/v1/chat_routers.py").count(GATE) == 1  # 상담방 만들기
