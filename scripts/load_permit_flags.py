"""허가 상세 파일에서 희귀의약품 여부·ATC 코드를 medicine_permit_flags에 적재한다. 기본은 점검만(쓰기 없음).
사용: set -a; source .env; set +a
      PYTHONPATH=. .venv/bin/python scripts/load_permit_flags.py            # 점검만
      PYTHONPATH=. .venv/bin/python scripts/load_permit_flags.py --apply    # 적재(다시 돌려도 안전: 있으면 덮어씀)
먼저 DB 표를 만든다: docker exec -i postgres psql -U $POSTGRES_USER -d $POSTGRES_DB < infra/db/patches/20261202_medicine_permit_flags.sql"""
import argparse, asyncio, collections, json, os
from pathlib import Path
import asyncpg
from dotenv import dotenv_values

SRC = Path("data/raw/permit_detail/detail.jsonl")
SQL = """INSERT INTO medicine_permit_flags (item_seq, rare_drug_yn, atc_code, newdrug_class_name)
         VALUES ($1, $2, $3, $4)
         ON CONFLICT (item_seq) DO UPDATE SET rare_drug_yn = EXCLUDED.rare_drug_yn, atc_code = EXCLUDED.atc_code,
              newdrug_class_name = EXCLUDED.newdrug_class_name, loaded_at = now()"""


def rows():
    last = {}
    with SRC.open(encoding="utf-8") as f:  # 같은 품목이 여러 번 있으면 마지막 값을 쓴다
        for line in f:
            o = json.loads(line)
            r = o.get("row") or {}
            seq = str(o.get("_item_seq") or r.get("ITEM_SEQ") or "").strip()
            if seq:
                last[seq] = (seq, (r.get("RARE_DRUG_YN") or None), (r.get("ATC_CODE") or None), (r.get("NEWDRUG_CLASS_NAME") or None))
    return list(last.values())


async def main(apply):
    data = rows()
    cnt = collections.Counter(d[1] for d in data)
    onco = sum(1 for d in data if (d[2] or "").startswith("L01"))
    print(f"품목 {len(data):,}건 | 희귀의약품 Y {cnt.get('Y', 0):,} / N {cnt.get('N', 0):,} / 없음 {cnt.get(None, 0):,} | 항악성종양제(ATC L01) {onco:,}건")
    if not apply:
        print("점검만 했어요. 적재하려면 --apply")
        return
    env = dotenv_values(Path(".env"))
    g = lambda k, d=None: os.getenv(k) or env.get(k) or d
    con = await asyncpg.connect(host=g("POSTGRES_HOST", "localhost"), port=int(g("POSTGRES_PORT", "5432")),
                                database=g("POSTGRES_DB"), user=g("POSTGRES_USER"), password=g("POSTGRES_PASSWORD"))
    try:
        for i in range(0, len(data), 2000):
            await con.executemany(SQL, data[i:i + 2000])
            print(f"  {min(i + 2000, len(data)):,}/{len(data):,}건 처리 중…", flush=True)
        print("적재 완료, 표의 행 수:", await con.fetchval("SELECT count(*) FROM medicine_permit_flags"))
    finally:
        await con.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--apply", action="store_true")
    asyncio.run(main(ap.parse_args().apply))
