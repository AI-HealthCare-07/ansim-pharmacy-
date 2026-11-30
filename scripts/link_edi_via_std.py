"""최근 급여목록에는 있으나 medicine_edi_codes 에 행이 없는 EDI 를, 표준코드 파일(BarCodeData)의
'제품코드(개정후)' ↔ '품목기준코드' 대응으로 잇는 방법을 점검한다. 이름 비교는 쓰지 않는다.
읽기 전용(DB 읽기만, 파일 읽기만). 사용: set -a && source .env && set +a && PYTHONPATH=. .venv/bin/python scripts/link_edi_via_std.py
결과 분류: 1:1 연결(우리 약 DB에 그 품목 있음) / 품목 여러 개 / 표준코드에 품목은 있으나 우리 DB에 없음 / 표준코드에도 없음"""
import asyncio, csv, os
from collections import defaultdict
import asyncpg

BAR = "data/raw/kpis/BarCodeData.txt"


def load_edi_map():
    m = defaultdict(set)
    with open(BAR, encoding="cp949", newline="") as f:
        for r in csv.DictReader(f, delimiter="|"):
            e = (r.get("제품코드(개정후)") or "").strip()
            k = (r.get("품목기준코드") or "").strip()
            if e and k:
                m[e].add(k)
    return m


async def main():
    emap = load_edi_map()
    con = await asyncpg.connect(host=os.getenv("POSTGRES_HOST", "localhost"), port=int(os.getenv("POSTGRES_PORT", "5432")),
                                database=os.environ["POSTGRES_DB"], user=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"])
    month = await con.fetchval("SELECT max(list_month) FROM benefit_list_versions")
    rows = await con.fetch("""SELECT e.edi_code, e.main_ingredient_code, e.product_name, e.company_name
                                FROM benefit_list_entries e
                               WHERE e.list_month = $1
                                 AND NOT EXISTS (SELECT 1 FROM medicine_edi_codes m WHERE m.edi_code = e.edi_code)
                                 AND NOT EXISTS (SELECT 1 FROM medicines x WHERE x.edi_code = e.edi_code)""", month)
    meds = {r["item_seq"]: (r["item_name"], r["cancel_name"]) for r in
            await con.fetch("SELECT item_seq::text AS item_seq, item_name, cancel_name FROM medicines")}
    await con.close()
    out = defaultdict(list)
    for r in rows:
        ks = emap.get(r["edi_code"], set())
        ins = [k for k in ks if k in meds]
        if not ks: out["표준코드에도 없음"].append((r, ks))
        elif len(ins) == 1: out["1:1 연결(우리 DB에 품목 있음)"].append((r, ins))
        elif len(ins) > 1: out["품목 여러 개"].append((r, ins))
        else: out["표준코드에 품목은 있으나 우리 DB에 없음"].append((r, ks))
    print(f"기준 급여목록 {month} · 우리 DB에 EDI 행이 없는 EDI {len(rows)}개")
    for k, v in out.items():
        print(f"  {k}: {len(v)}")
    for k in ("1:1 연결(우리 DB에 품목 있음)",):
        for r, ins in out.get(k, [])[:5]:
            print(f"   예) {r['edi_code']} {r['product_name']} → 품목기준코드 {ins[0]} ({meds[ins[0]][0]}, {meds[ins[0]][1]})")
    print("\n이 결과는 연결 후보입니다. DB에는 아무것도 쓰지 않았습니다.")

asyncio.run(main())
