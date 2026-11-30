"""개발용(v2) 가상 처방 N건을 그려 글자 읽기 설정을 비교한다(읽기 전용, DB 없음, API 호출 없음).
비교: A 방향 판별 켬(이전 설정) / B 방향 판별 끔(현재 기본, 신뢰도가 낮으면 켠 설정으로 재시도)
지표: 약 이름이 읽힌 비율(유사도 0.9 이상), 줄 신뢰도 최저값 평균, 상병 코드가 읽힌 비율
사용: .venv/bin/python scripts/ocr_batch_check.py [N=10] [시작위치=0]   (개발용만. 테스트용 v2_test 는 쓰지 않는다)"""
import difflib, os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from make_demo_prescription import load_records, render
from app.services.ocr import get_engine, run_ocr


def read_with(use_cls, path):
    r = get_engine(use_cls)(path)
    return list(r.txts or []), [float(s) for s in (r.scores or [])]


def drug_hits(rec, lines):
    n = 0
    for dr in rec["drugs"]:
        best = max((difflib.SequenceMatcher(None, dr["printed_name"].replace(" ", ""), l.replace(" ", "")).ratio() for l in lines), default=0)
        n += best >= 0.9
    return n, len(rec["drugs"])


def main():
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    recs = load_records()[start:start + N]
    tot = {"A": [0, 0, 0.0, 0, 0], "B": [0, 0, 0.0, 0, 0]}  # 약 일치, 약 전체, 최저 신뢰도 합, 상병 일치, 상병 전체
    tmp = tempfile.mkdtemp()
    for i, rec in enumerate(recs):
        p = os.path.join(tmp, f"r{i}.png"); render(rec, p)
        for key in ("A", "B"):
            if key == "A":
                lines, scores = read_with(True, p)
            else:
                res = run_ocr(p); lines, scores = res.lines, res.scores
            h, n = drug_hits(rec, lines)
            t = tot[key]; t[0] += h; t[1] += n; t[2] += min(scores) if scores else 0
            for dx in rec["diagnoses"]:
                t[4] += 1; t[3] += any(dx["kcd_code"] in l for l in lines)
        print(f"{rec['record_id']} 약 {len(rec['drugs'])}종 완료", flush=True)
    print("\n설정 | 약 이름 읽힘 | 줄 신뢰도 최저(평균) | 상병 코드 읽힘")
    for key, label in (("A", "A 방향 판별 켬(이전)"), ("B", "B 현재 기본(끔, 낮으면 재시도)")):
        t = tot[key]
        print(f"{label} | {t[0]}/{t[1]} ({t[0]/max(t[1],1):.0%}) | {t[2]/len(recs):.2f} | {t[3]}/{t[4]}")
    print(f"\n대상 {len(recs)}건(개발용 v2, 가상 데이터, 한 가지 글꼴). 실제 사진 결과가 아님.")


main()
