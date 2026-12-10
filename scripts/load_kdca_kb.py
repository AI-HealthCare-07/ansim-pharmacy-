"""질병청 건강정보 XML(data/raw/kdca_health/*.xml)을 kb_documents / kb_chunks 에 적재한다. 기본은 점검만(쓰기 없음).

사용:  set -a; source .env; set +a
       PYTHONPATH=. .venv/bin/python scripts/load_kdca_kb.py                      # 점검만(DB 접속 없음)
       PYTHONPATH=. .venv/bin/python scripts/load_kdca_kb.py --apply \
           --url-template 'https://…{sn}…' [--license-note '…']                   # 적재

원칙: 문장을 지어내지 않는다(원문 문단 그대로, HTML 태그만 걷어낸다). 본문이 없는 콘텐츠는 건너뛴다.
임베딩(embedding)은 이 스크립트에서 만들지 않는다(NULL). 별도 단계에서 채운다.
다시 돌려도 안전하다: source_url 이 같으면 문서를 갱신하고 그 문서의 문단을 지우고 다시 넣는다.
"""
import argparse
import asyncio
import collections
import datetime as dt
import html
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

SRC = Path("data/raw/kdca_health")
MAX_CHARS = 700          # 문단 하나의 최대 글자 수(넘으면 줄 단위로 쪼갠다)
MIN_CHARS = 40           # 이보다 짧은 조각은 앞 문단에 붙인다
JUNK_INLINE = re.compile(r"(혐오\s*)?이미지\s*펼치기")
SKIP_FROM_CHUNKS = {"참고문헌"}   # 근거 검색에 쓰지 않는 섹션(원문 raw_text 에는 남긴다)


class _Text(HTMLParser):
    """HTML 을 글자로 바꾼다. 표는 한 줄에 '칸 | 칸' 으로."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.row = [], None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("br", "p", "div", "li"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            pass
        elif tag == "tr" and self.row is not None:
            self.out.append(" | ".join(c for c in self.row if c) + "\n")
            self.row = None
        elif tag in ("p", "div", "li"):
            self.out.append("\n")

    def handle_data(self, data):
        d = re.sub(r"\s+", " ", data).strip()
        if not d:
            return
        if self.row is not None:
            self.row.append(d)
        else:
            self.out.append(d)


def to_text(raw: str) -> str:
    raw = raw.replace("\r\n", "\n")
    raw = JUNK_INLINE.sub("", raw)   # 화면 부품 문구(이미지 펼치기 버튼, 번역 위젯)
    raw = re.sub(r"\s*TRANSLATE with\s*$", "", raw)
    if "<" in raw and ">" in raw:
        p = _Text()
        p.feed(raw)
        raw = "".join(p.out)
    raw = html.unescape(raw)
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in raw.split("\n")]
    out, blank = [], 0
    for ln in lines:
        if ln:
            out.append(ln)
            blank = 0
        elif out and blank == 0:
            out.append("")
            blank = 1
    return "\n".join(out).strip()


def _cdata(tag: str, s: str):
    m = re.search(rf"<{tag}>\s*(?:<!\[CDATA\[(.*?)\]\]>|(.*?))\s*</{tag}>", s, re.S)
    return (m.group(1) if m and m.group(1) is not None else (m.group(2) if m else None))


def parse(path: Path):
    """XML 한 개 -> dict(sn, title, sections[(이름, 본문)]). 본문이 없으면 None."""
    t = path.read_text(encoding="utf8", errors="ignore")
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)
    sn = _cdata("CNTNTS_SN", t.split("<cntntsClList>")[0])
    title = (_cdata("CNTNTSSJ", t) or "").strip()
    secs = []
    for c in re.findall(r"<cntntsCl>(.*?)</cntntsCl>", t, re.S):
        nm = (_cdata("CNTNTS_CL_NM", c) or "").strip()
        body = to_text(_cdata("CNTNTS_CL_CN", c) or "")
        if body:
            secs.append((nm or "본문", body))
    if not (sn and title and secs):
        return None
    cls = _cdata("LCLASSN", t)
    return {"sn": int(sn), "title": title, "sections": secs, "lclass": cls}


def split_section(body: str):
    """섹션 본문을 문단 단위로 묶어 MAX_CHARS 이하 조각으로 나눈다. 원문 줄은 바꾸지 않는다."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    units = []
    for p in paras:                      # 한 문단이 너무 길면 줄 단위로 쪼갠다
        if len(p) <= MAX_CHARS:
            units.append(p)
        else:
            cur = ""
            for ln in p.split("\n"):
                if cur and len(cur) + len(ln) + 1 > MAX_CHARS:
                    units.append(cur)
                    cur = ln
                else:
                    cur = f"{cur}\n{ln}" if cur else ln
            if cur:
                units.append(cur)
    chunks = []
    for u in units:                      # 문단을 이어 붙여 MAX_CHARS 안에서 채운다
        if chunks and (len(chunks[-1]) < MIN_CHARS or len(chunks[-1]) + len(u) + 2 <= MAX_CHARS // 2):
            chunks[-1] = chunks[-1] + "\n\n" + u
        else:
            chunks.append(u)
    return chunks


def build(doc):
    raw_text = "\n\n".join(f"[{nm}]\n{body}" for nm, body in doc["sections"])
    chunks, no = [], 0
    for nm, body in doc["sections"]:
        if nm in SKIP_FROM_CHUNKS:
            continue
        for c in split_section(body):
            no += 1
            chunks.append((no, nm, c))
    return raw_text, chunks


async def apply(docs, url_template, license_note, version_id):
    import asyncpg
    from dotenv import dotenv_values
    env = dotenv_values(Path(".env"))
    g = lambda k, d=None: os.getenv(k) or env.get(k) or d
    con = await asyncpg.connect(host=g("POSTGRES_HOST", "localhost"), port=int(g("POSTGRES_PORT", "5432")),
                                database=g("POSTGRES_DB"), user=g("POSTGRES_USER"), password=g("POSTGRES_PASSWORD"))
    try:
        n_doc = n_chunk = 0
        async with con.transaction():
            for d, raw_text, chunks, fetched in docs:
                url = url_template.format(sn=d["sn"])
                doc_id = await con.fetchval(
                    """INSERT INTO kb_documents (data_version_id, disease_name, title, source_url, license_note, raw_text, fetched_at)
                       VALUES ($1,$2,$3,$4,$5,$6,$7)
                       ON CONFLICT (source_url) DO UPDATE SET data_version_id=EXCLUDED.data_version_id,
                         disease_name=EXCLUDED.disease_name, title=EXCLUDED.title, license_note=EXCLUDED.license_note,
                         raw_text=EXCLUDED.raw_text, fetched_at=EXCLUDED.fetched_at
                       RETURNING kb_doc_id""",
                    version_id, d["title"], d["title"], url, license_note, raw_text, fetched)
                await con.execute("DELETE FROM kb_chunks WHERE kb_doc_id=$1", doc_id)
                await con.executemany(
                    "INSERT INTO kb_chunks (kb_doc_id, chunk_no, section_title, content, token_count) VALUES ($1,$2,$3,$4,$5)",
                    [(doc_id, no, nm, c, len(c)) for no, nm, c in chunks])
                n_doc += 1
                n_chunk += len(chunks)
        print(f"적재 완료: 문서 {n_doc:,}건, 문단 {n_chunk:,}개 (임베딩은 비어 있음)")
    finally:
        await con.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="DB 에 적재(없으면 점검만)")
    ap.add_argument("--url-template", help="출처 주소 형식. 번호 자리는 {sn} (예: https://…?cntnts_sn={sn})")
    ap.add_argument("--license-note", help="이용 조건 확인 결과(kb_documents.license_note)")
    ap.add_argument("--version-id", type=int, help="data_versions.data_version_id (없으면 NULL)")
    a = ap.parse_args()

    files = sorted((p for p in SRC.glob("*.xml") if p.stem.isdigit()), key=lambda p: int(p.stem))
    docs, skipped = [], []
    for p in files:
        d = parse(p)
        if d is None:
            skipped.append(p.stem)
            continue
        raw_text, chunks = build(d)
        fetched = dt.datetime.fromtimestamp(p.stat().st_mtime, tz=dt.timezone.utc)
        docs.append((d, raw_text, chunks, fetched))

    lens = sorted(len(c) for _, _, ch, _ in docs for _, _, c in ch)
    secs = collections.Counter(nm for _, _, ch, _ in docs for _, nm, _ in ch)
    print(f"파일 {len(files)}개 → 문서 {len(docs)}건, 본문 없음으로 건너뜀 {len(skipped)}건 ({', '.join(skipped)})")
    if lens:
        print(f"문단 {len(lens):,}개 | 글자 수 중앙값 {lens[len(lens)//2]}, 최대 {lens[-1]}, 최소 {lens[0]} | 700자 초과 {sum(l > MAX_CHARS for l in lens)}개")
    print("섹션별 문단 수 상위:", ", ".join(f"{k} {v}" for k, v in secs.most_common(8)))
    if not a.apply:
        d, _, ch, _ = docs[0]
        print(f"\n[예시] {d['sn']} {d['title']} → 문단 {len(ch)}개, 첫 문단:\n  ({ch[0][1]}) {ch[0][2][:160].replace(chr(10), ' / ')}")
        print("\n점검만 했습니다. 적재하려면 --apply --url-template '...{sn}...' 를 붙이세요.")
        return
    if not a.url_template or "{sn}" not in a.url_template:
        sys.exit("--url-template 이 필요합니다(번호 자리에 {sn}).")
    asyncio.run(apply(docs, a.url_template, a.license_note, a.version_id))


if __name__ == "__main__":
    main()
