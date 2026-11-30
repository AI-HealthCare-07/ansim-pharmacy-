"""자동 확인 규칙(app/services/matching.match_one)의 자동률·정밀도·속도를 개발용(v2) 가상 처방으로 잰다.
읽기 전용(DB 조회만). 테스트용(v2_test)은 쓰지 않는다.
- 자동률: 약 줄 중 confirmed_by='AUTO' 비율, 미리 선택/후보만/후보 없음 비율
- 정밀도: AUTO 중 정답(같은 품목이거나 정규화 이름이 같은 동명 제품) 비율  ← 안전 지표, 높아야 한다
- 속도: match_one 한 줄당 평균·최대 밀리초
사용: .venv/bin/python scripts/eval_auto_rules.py [--records 300]"""
import argparse, asyncio, json, re, sys, time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from tortoise import Tortoise, connections  # noqa: E402
from app.core.db.databases import TORTOISE_ORM  # noqa: E402
from app.services.matching import match_one  # noqa: E402
from data_guard import assert_not_protected  # noqa: E402

SRC = ROOT / "data/synthetic/v2/prescriptions.json"
assert_not_protected(SRC)


def norm(s):
    s = re.sub(r"\([^)]*\)", "", s or ""); s = re.sub(r"\s+", "", s)
    return s.replace("밀리그램", "mg").replace("밀리그람", "mg").lower()


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--records", type=int, default=300)
    a = ap.parse_args()
    recs = json.loads(SRC.read_text(encoding="utf-8"))[: a.records]
    await Tortoise.init(config=TORTOISE_ORM); conn = connections.get("default")
    kinds, ok, bad, ms, wrong = Counter(), 0, 0, [], []
    for r in recs:
        for d in r["drugs"]:
            t0 = time.perf_counter()
            m = await match_one(conn, {"name": d["printed_name"], "edi_code": d.get("edi_code")})
            ms.append((time.perf_counter() - t0) * 1000)
            kinds[m["kind"]] += 1
            if m["kind"] == "AUTO":
                c = m["candidates"][0]
                good = m["matched_item_seq"] == d["truth_item_seq"] or norm(c["item_name"]) == norm(d["truth_item_name"])
                ok += good; bad += (not good)
                if not good and len(wrong) < 10:
                    wrong.append((d["printed_name"], c["item_name"], d["truth_item_name"]))
    n = sum(kinds.values())
    print(f"약 줄 {n}개 (처방 {len(recs)}건, 개발용 v2)")
    for k in ("AUTO", "PRESELECTED", "CANDIDATES", "NO_CANDIDATE"):
        print(f"  {k:13s} {kinds[k]:5d}  {kinds[k]/max(n,1):6.1%}")
    print(f"AUTO 정밀도: {ok}/{ok+bad}" + (f" = {ok/(ok+bad):.1%}" if ok + bad else ""))
    for w in wrong:
        print("  오답 예:", w)
    ms.sort()
    print(f"속도: 평균 {sum(ms)/len(ms):.0f}ms, 중앙 {ms[len(ms)//2]:.0f}ms, 최대 {ms[-1]:.0f}ms")
    await Tortoise.close_connections()

asyncio.run(main())
