"""data/raw/dur_api/*.jsonl (8유형)을 dur_api_items / dur_api_pairs 에 적재.
- 기본 드라이런(DB 읽기만 없음, 파일 통계만). --apply 로만 기록.
- 완전히 같은 줄은 row_hash 로 1건만 보관. 재실행하면 기존 행은 last_batch 만 갱신.
- 값 추정 없음: 원문 필드를 그대로 옮기고 빈 문자열만 NULL.
사전: infra/db/patches/20261130_dur_api_tables.sql
사용: set -a; source .env; set +a; PYTHONPATH=. .venv/bin/python scripts/load_dur_api.py [--apply]
"""
import asyncio, hashlib, json, os, sys
from collections import Counter
from pathlib import Path
APPLY = "--apply" in sys.argv
D = Path("data/raw/dur_api")
n = lambda v: None if v is None or str(v).strip() == "" else str(v).strip()

def item_row(r, h):
    ty = n(r.get("TYPE_NAME")) or "분할주의"
    return (h, ty, n(r.get("ITEM_SEQ")), n(r.get("ITEM_NAME")), n(r.get("INGR_CODE")),
            n(r.get("INGR_NAME")) , n(r.get("MAIN_INGR")), n(r.get("MIX_TYPE") or r.get("MIX")),
            n(r.get("PROHBT_CONTENT")), n(r.get("REMARK")), n(r.get("EFFECT_NAME")),
            n(r.get("NOTIFICATION_DATE")), n(r.get("CHANGE_DATE")), n(r.get("CLASS_CODE")),
            n(r.get("ETC_OTC_NAME")), n(r.get("ENTP_NAME")))

def pair_row(r, h):
    return (h, n(r.get("DUR_SEQ")), n(r.get("ITEM_SEQ")), n(r.get("INGR_CODE")), n(r.get("MAIN_INGR")),
            n(r.get("MIXTURE_ITEM_SEQ")), n(r.get("MIXTURE_INGR_CODE")), n(r.get("MIXTURE_MAIN_INGR")),
            n(r.get("PROHBT_CONTENT")), n(r.get("REMARK")), n(r.get("NOTIFICATION_DATE")),
            n(r.get("CHANGE_DATE")), n(r.get("MIXTURE_CHANGE_DATE")))

def read(f):
    seen, dup, rows, bad = set(), 0, [], 0
    pair = f.stem == "병용금기"
    with open(f, encoding="utf-8") as fh:
        for l in fh:
            l = l.strip()
            if not l: continue
            h = hashlib.md5(l.encode()).hexdigest()
            if h in seen: dup += 1; continue
            seen.add(h)
            r = json.loads(l)
            row = pair_row(r, h) if pair else item_row(r, h)
            if not row[2]: bad += 1; continue      # item_seq 없음
            rows.append(row)
    return pair, rows, dup, bad

async def main():
    print("모드:", "APPLY" if APPLY else "드라이런")
    parsed = {}
    for f in sorted(D.glob("*.jsonl")):
        pair, rows, dup, bad = read(f)
        parsed[f.stem] = (pair, rows)
        print(f"  {f.stem}: 적재 대상 {len(rows):,} | 완전 중복 제외 {dup} | 품목코드 없음 제외 {bad}")
        if not pair:
            print("     item_seq 고유", len({r[2] for r in rows}), "| 성분코드 없음", sum(1 for r in rows if not r[4]))
    if not APPLY: print("드라이런 끝. 기록하려면 --apply"); return
    import asyncpg
    c = await asyncpg.connect(host=os.getenv("POSTGRES_HOST", "localhost"), port=int(os.getenv("POSTGRES_PORT", 5432)),
        user=os.getenv("POSTGRES_USER", "postgres"), password=os.getenv("POSTGRES_PASSWORD"), database=os.getenv("POSTGRES_DB", "ai_health"))
    async with c.transaction():
        b = await c.fetchval("INSERT INTO dur_api_loads(source_dir,note) VALUES($1,$2) RETURNING batch_id", str(D), "8유형 jsonl")
        for name, (pair, rows) in parsed.items():
            tbl = "dur_api_pairs" if pair else "dur_api_items"
            cols = ("row_hash,dur_seq,item_seq_a,ingr_code_a,main_ingr_a,item_seq_b,ingr_code_b,main_ingr_b,prohbt_content,remark,notification_date,change_date_a,change_date_b"
                    if pair else "row_hash,dur_type,item_seq,item_name,ingr_code,ingr_name,main_ingr,mix_type,prohbt_content,remark,effect_name,notification_date,change_date,class_code,etc_otc_name,entp_name")
            await c.execute(f"CREATE TEMP TABLE tmp_t AS SELECT {cols} FROM {tbl} WITH NO DATA")
            await c.copy_records_to_table("tmp_t", records=rows, columns=cols.split(","))
            new = await c.fetchval(f"WITH i AS (INSERT INTO {tbl}({cols},first_batch,last_batch) SELECT {cols},$1,$1 FROM tmp_t ON CONFLICT (row_hash) DO NOTHING RETURNING 1) SELECT count(*) FROM i", b)
            upd = await c.execute(f"UPDATE {tbl} x SET last_batch=$1 FROM tmp_t t WHERE x.row_hash=t.row_hash AND x.last_batch IS DISTINCT FROM $1", b)
            await c.execute("DROP TABLE tmp_t")
            print(f"  [{name}] 신규 {new:,} | 갱신 {upd}")
    for t in ("dur_api_items", "dur_api_pairs"):
        print(t, await c.fetchval(f"SELECT count(*) FROM {t}"))
    print(await c.fetch("SELECT dur_type,count(*),count(DISTINCT item_seq) FROM dur_api_items GROUP BY 1 ORDER BY 1"))
    await c.close()
asyncio.run(main())
