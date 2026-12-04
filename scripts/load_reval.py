"""data/raw/reval/reval.jsonl 을 drug_reevaluation 에 적재. 기본 드라이런, --apply 로만 기록(같은 줄은 row_hash 로 1건).
사전: infra/db/patches/20261203_drug_reevaluation.sql
사용: set -a; source .env; set +a; PYTHONPATH=. .venv/bin/python scripts/load_reval.py [--apply]
"""
import asyncio, hashlib, json, os, sys
from collections import Counter
from pathlib import Path
APPLY = "--apply" in sys.argv
F = Path("data/raw/reval/reval.jsonl")
n = lambda v: None if v is None or str(v).strip() == "" else str(v).strip()
COLS = "row_hash,entp_name,entp_no,bizrno,item_name,item_no,class_no_nm,item_permit_date,submit_doc_nm,reevalt_year,result_date".split(",")


def main_rows():
    seen, rows, dup = set(), [], 0
    for l in open(F, encoding="utf-8"):
        l = l.strip()
        if not l: continue
        h = hashlib.md5(l.encode()).hexdigest()
        if h in seen: dup += 1; continue
        seen.add(h)
        r = json.loads(l)
        if not n(r.get("ITEM_NAME")): continue
        rows.append((h, n(r.get("ENTP_NAME")), n(r.get("ENTP_NO")), n(r.get("BIZRNO")), n(r.get("ITEM_NAME")), n(r.get("ITEM_NO")),
                     n(r.get("CLASS_NO_NM")), n(r.get("ITEM_PERMIT_DATE")), n(r.get("SUBMIT_DOC_CODE_NM")), n(r.get("REEVALT_YEAR")), n(r.get("RESULT_DATE"))))
    return rows, dup


async def main():
    rows, dup = main_rows()
    print("모드:", "APPLY" if APPLY else "드라이런", f"| 적재 대상 {len(rows):,} | 완전 중복 제외 {dup}")
    print("  재평가 연도:", sorted(Counter(r[9] for r in rows).items(), key=lambda x: str(x[0]))[-6:])
    print("  제출 구분:", Counter(r[8] for r in rows).most_common(5))
    if not APPLY: print("드라이런 끝. 기록하려면 --apply"); return
    import asyncpg
    c = await asyncpg.connect(host=os.getenv("POSTGRES_HOST", "localhost"), port=int(os.getenv("POSTGRES_PORT", 5432)),
        user=os.getenv("POSTGRES_USER", "postgres"), password=os.getenv("POSTGRES_PASSWORD"), database=os.getenv("POSTGRES_DB", "ai_health"))
    async with c.transaction():
        await c.execute("CREATE TEMP TABLE tmp_r AS SELECT " + ",".join(COLS) + " FROM drug_reevaluation WITH NO DATA")
        await c.copy_records_to_table("tmp_r", records=rows, columns=COLS)
        new = await c.fetchval("WITH i AS (INSERT INTO drug_reevaluation(" + ",".join(COLS) + ") SELECT " + ",".join(COLS) + " FROM tmp_r ON CONFLICT (row_hash) DO NOTHING RETURNING 1) SELECT count(*) FROM i")
    print("신규", f"{new:,}", "| 전체", f"{await c.fetchval('SELECT count(*) FROM drug_reevaluation'):,}")
    await c.close()

asyncio.run(main())
