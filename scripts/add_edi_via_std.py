"""급여목록(최근 판)에는 있으나 medicine_edi_codes 에 행이 없는 EDI 를, 표준코드 파일의 대응으로 품목에 이어 행을 추가한다.
연결 키: BarCodeData '제품코드(개정후)'(=EDI) ↔ '품목기준코드'. 우리 의약품 DB에 그 품목이 있고 1:1 일 때만. 이름 비교는 쓰지 않는다.
기본은 드라이런(DB 쓰기 없음). --apply 를 붙이면 백업 테이블을 만들고 행을 추가하며, 되돌리기 SQL 파일을 쓴다.
사용: set -a && source .env && set +a && PYTHONPATH=. .venv/bin/python scripts/add_edi_via_std.py [--apply]
추가 행의 출처 표시: ingredient_source_list = 급여목록 판(예: 2026-11), ingredient_in_current_list = true. 가격(max_price)은 비운다(급여목록 적재본에 가격 열 없음).
medicines.edi_code 는 건드리지 않는다."""
import asyncio, csv, os, sys
from collections import defaultdict
import asyncpg

BAR = "data/raw/kpis/BarCodeData.txt"
REVERT = "scripts/revert_edi_via_std.sql"


def load_edi_map():
    m = defaultdict(set)
    with open(BAR, encoding="cp949", newline="") as f:
        for r in csv.DictReader(f, delimiter="|"):
            e = (r.get("제품코드(개정후)") or "").strip()
            k = (r.get("품목기준코드") or "").strip()
            if e and k:
                m[e].add(k)
    return m


async def main(apply: bool):
    emap = load_edi_map()
    con = await asyncpg.connect(host=os.getenv("POSTGRES_HOST", "localhost"), port=int(os.getenv("POSTGRES_PORT", "5432")),
                                database=os.environ["POSTGRES_DB"], user=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"])
    month = await con.fetchval("SELECT max(list_month) FROM benefit_list_versions")
    rows = await con.fetch("""SELECT e.edi_code, e.main_ingredient_code, e.product_name FROM benefit_list_entries e
                               WHERE e.list_month = $1
                                 AND NOT EXISTS (SELECT 1 FROM medicine_edi_codes m WHERE m.edi_code = e.edi_code)
                                 AND NOT EXISTS (SELECT 1 FROM medicines x WHERE x.edi_code = e.edi_code)""", month)
    meds = {r["item_seq"]: r["cancel_name"] for r in await con.fetch("SELECT item_seq::text AS item_seq, cancel_name FROM medicines")}
    plan = []
    for r in rows:
        ins = [k for k in emap.get(r["edi_code"], set()) if k in meds]
        if len(ins) == 1:
            plan.append((ins[0], r["edi_code"], r["main_ingredient_code"], r["product_name"]))
    n_code = sum(1 for p in plan if p[2])
    by_status = defaultdict(int)
    for p in plan:
        by_status[meds[p[0]] or "(없음)"] += 1
    print(f"기준 {month} · 대상 EDI {len(rows)}개 중 1:1 연결 {len(plan)}개 (주성분코드가 있는 행 {n_code}개)")
    print("  품목 상태:", dict(by_status))
    if not apply:
        print("\n드라이런입니다. DB에 쓰지 않았습니다. 적용하려면 --apply 를 붙이세요."); await con.close(); return
    async with con.transaction():
        await con.execute("CREATE TABLE IF NOT EXISTS medicine_edi_codes_bak_20261130 AS SELECT * FROM medicine_edi_codes")
        await con.executemany(
            """INSERT INTO medicine_edi_codes (item_seq, edi_code, main_ingredient_code, ingredient_group_code, product_name_hira,
                                               ingredient_source_list, ingredient_in_current_list)
               VALUES ($1::item_seq_t, $2::text, $3::text, left($3::text, 4), $4::text, $5::text, true)""",
            [(k, e, m, n, month) for k, e, m, n in plan])
    with open(REVERT, "w", encoding="utf-8") as f:
        f.write("-- add_edi_via_std.py 로 추가한 행을 지운다. 백업: medicine_edi_codes_bak_20261130\nBEGIN;\n")
        f.write("DELETE FROM medicine_edi_codes WHERE edi_code IN (" + ",".join(f"'{p[1]}'" for p in plan) + f") AND ingredient_source_list = '{month}';\nCOMMIT;\n")
    print(f"적용 완료: {len(plan)}행 추가. 되돌리기: {REVERT}")
    await con.close()


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
