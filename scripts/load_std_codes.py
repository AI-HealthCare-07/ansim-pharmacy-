"""표준코드 파일(data/raw/kpis/BarCodeData.txt)의 품목기준코드 ↔ 일반명코드(성분명코드)를 medicine_std_codes 에 적재.
기본은 드라이런(DB 쓰기 없음). --apply 를 붙여야 적재한다. 이름 비교·추정은 쓰지 않는다.
사용: set -a && source .env && set +a && PYTHONPATH=. .venv/bin/python scripts/load_std_codes.py [--apply]
되돌리기: DROP TABLE medicine_std_codes; (패치 infra/db/patches/20261130_medicine_std_codes.sql)"""
import asyncio, csv, os, sys
from collections import defaultdict
import asyncpg

BAR = "data/raw/kpis/BarCodeData.txt"


def load_pairs():
    pairs = defaultdict(set)
    with open(BAR, encoding="cp949", newline="") as f:
        for r in csv.DictReader(f, delimiter="|"):
            k = (r.get("품목기준코드") or "").strip()
            g = (r.get("일반명코드(성분명코드)") or "").strip()
            if k and g:
                pairs[k].add(g)
    return pairs


async def main(apply: bool):
    pairs = load_pairs()
    con = await asyncpg.connect(host=os.getenv("POSTGRES_HOST", "localhost"), port=int(os.getenv("POSTGRES_PORT", "5432")),
                                database=os.environ["POSTGRES_DB"], user=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"])
    meds = {r["item_seq"]: r["cancel_name"] for r in await con.fetch("SELECT item_seq::text AS item_seq, cancel_name FROM medicines")}
    have = {r["item_seq"] for r in await con.fetch("SELECT DISTINCT item_seq::text AS item_seq FROM v_item_ingredients")}
    multi = sum(1 for v in pairs.values() if len(v) > 1)
    in_db = [k for k in pairs if k in meds]
    normal = [k for k in in_db if meds[k] == "정상"]
    gain = [k for k in normal if k not in have]
    print(f"파일 품목 {len(pairs):,}개 · 쌍 {sum(len(v) for v in pairs.values()):,}개 · 일반명코드가 2개 이상인 품목 {multi:,}")
    print(f"우리 DB에 있는 품목 {len(in_db):,} (정상 {len(normal):,}) · 파일에만 있는 품목 {len(pairs)-len(in_db):,}")
    print(f"정상 품목 중 주성분코드가 없는데 일반명코드는 생기는 품목 {len(gain):,}")
    if not apply:
        print("\n드라이런입니다. DB에 쓰지 않았습니다. 적재하려면 --apply 를 붙이세요.")
        await con.close(); return
    rows = [(k, g, "BarCodeData.txt") for k in in_db for g in sorted(pairs[k])]
    before = await con.fetchval("SELECT count(*) FROM medicine_std_codes")
    async with con.transaction():
        await con.executemany("INSERT INTO medicine_std_codes (item_seq, generic_code, source_file) VALUES ($1::item_seq_t,$2,$3) ON CONFLICT DO NOTHING", rows)
    after = await con.fetchval("SELECT count(*) FROM medicine_std_codes")
    print(f"적재 완료: 시도 {len(rows):,}행, 신규 {after-before:,}행, 총 {after:,}행")
    await con.close()


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
