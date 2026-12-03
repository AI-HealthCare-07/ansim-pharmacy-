"""data/raw/maxdose/maxdose.jsonl 을 drug_max_dose 에 적재. 기본 드라이런, --apply 로만 기록.
사전: infra/db/patches/20261203_drug_max_dose.sql
사용: set -a; source .env; set +a; PYTHONPATH=. .venv/bin/python scripts/load_maxdose.py [--apply]
"""
import asyncio, hashlib, json, os, sys
from collections import Counter
from pathlib import Path
APPLY = "--apply" in sys.argv
F = Path("data/raw/maxdose/maxdose.jsonl")
n = lambda v: None if v is None or str(v).strip() == "" else str(v).strip()
COLS = "row_hash,cpnt_cd,cpnt_kor_nm,cpnt_eng_nm,foml_cd,foml_nm,route,max_qy_unit,max_qy".split(",")


def rows():
    seen, out, dup = set(), [], 0
    for l in open(F, encoding="utf-8"):
        l = l.strip()
        if not l: continue
        h = hashlib.md5(l.encode()).hexdigest()
        if h in seen: dup += 1; continue
        seen.add(h)
        r = json.loads(l)
        q = n(r.get("DAY_MAX_DOSG_QY"))
        out.append((h, n(r.get("CPNT_CD")), n(r.get("DRUG_CPNT_KOR_NM")), n(r.get("DRUG_CPNT_ENG_NM")), n(r.get("FOML_CD")),
                    n(r.get("FOML_NM")), n(r.get("DOSAGE_ROUTE_CODE")), n(r.get("DAY_MAX_DOSG_QY_UNIT")), float(q) if q else None))
    return out, dup


async def main():
    rs, dup = rows()
    print("모드:", "APPLY" if APPLY else "드라이런", f"| 적재 대상 {len(rs):,} | 완전 중복 제외 {dup}")
    print("  성분 수", len({r[1] for r in rs}), "| 값 0 또는 없음", sum(1 for r in rs if not r[8]), "| 단위 상위", Counter(r[7] for r in rs).most_common(5))
    if not APPLY: print("드라이런 끝. 기록하려면 --apply"); return
    import asyncpg
    c = await asyncpg.connect(host=os.getenv("POSTGRES_HOST", "localhost"), port=int(os.getenv("POSTGRES_PORT", 5432)),
        user=os.getenv("POSTGRES_USER", "postgres"), password=os.getenv("POSTGRES_PASSWORD"), database=os.getenv("POSTGRES_DB", "ai_health"))
    async with c.transaction():
        await c.execute("CREATE TEMP TABLE tmp_m AS SELECT " + ",".join(COLS) + " FROM drug_max_dose WITH NO DATA")
        await c.copy_records_to_table("tmp_m", records=rs, columns=COLS)
        new = await c.fetchval("WITH i AS (INSERT INTO drug_max_dose(" + ",".join(COLS) + ") SELECT " + ",".join(COLS) + " FROM tmp_m ON CONFLICT (row_hash) DO NOTHING RETURNING 1) SELECT count(*) FROM i")
    print("신규", f"{new:,}", "| 전체", f"{await c.fetchval('SELECT count(*) FROM drug_max_dose'):,}")
    await c.close()

asyncio.run(main())
