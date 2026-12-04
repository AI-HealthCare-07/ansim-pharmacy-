"""2018년 복약안내서·약봉투 샘플 3장(data/samples/old_guide_2018)에 OCR을 돌려 날짜·약품명·용법이 읽히는지 본다.
외부 API 호출 없음, DB 쓰기 없음. 사용: PYTHONPATH=. .venv/bin/python scripts/try_old_guide_sample.py
"""
import re
from pathlib import Path
from app.services.ocr import judge_quality, run_ocr

DATE = re.compile(r"(20\d{2})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})")
KEYS = ("처방일", "조제일", "투약번호", "서방정", "식후", "1일", "일분", "총")

for p in sorted(Path("data/samples/old_guide_2018").glob("*.jpg")):
    res = run_ocr(str(p)); v = judge_quality(res)
    print(f"\n=== {p.name} | 읽은 줄 {len(res.lines)} | 글자 {v.char_count} | 평균 신뢰도 {v.avg_score} | 품질 {'통과' if v.ok else '재촬영 판정: ' + str(v.reason)}")
    for t, s in zip(res.lines, res.scores):
        hit = DATE.search(t) or any(k in t for k in KEYS)
        if hit: print(f"  {'★' if DATE.search(t) else '·'} {t}  ({s:.2f})")
    dates = sorted({"-".join(m) for t in res.lines for m in DATE.findall(t)})
    print("  날짜 후보:", dates or "없음")
