"""시연 처방전 점검: 파일을 차례로 올려 시간과 약 연결 결과를 표로 보여 준다.

서버가 켜져 있어야 한다(기본 http://127.0.0.1:8000).
사용: PYTHONPATH=. .venv/bin/python scripts/demo_check.py 파일 또는 폴더 ... [--pairs-only: 병용 주의가 나오는 문서만 표시]
올린 문서는 시연 사용자 기록으로 남는다(삭제하지 않음).
"""
import re
import sys
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000/api/v1"
# 합성(가짜) 시험 처방전만 허용한다. 본인·가족의 실제 기록(약봉투 사진 등)은 이 스크립트로 올리지 않는다.
PAIRS_ONLY = "--pairs-only" in sys.argv
SYNTHETIC_RE = re.compile(r"^DRV-\d+_I\d+\.(jpg|png)$")


def check(client: httpx.Client, path: Path) -> None:
    t0 = time.perf_counter()
    with path.open("rb") as fh:
        r = client.post(f"{BASE}/documents", files={"file": (path.name, fh, "image/jpeg")},
                        data={"doc_type": "PRESCRIPTION", "consent_document_processing": "true",
                              "consent_health_sensitive": "true"})
    r.raise_for_status()
    doc = r.json()["document_id"]
    t1 = time.perf_counter()
    # 본인 확인 단계: 가상 시험 서류는 본인 것으로 답한다(서버가 다른 사람으로 판단하면 여기서 막힌다)
    client.post(f"{BASE}/documents/{doc}/owner-check", json={"is_mine": True}).raise_for_status()
    rs = client.post(f"{BASE}/documents/{doc}/structure")
    if rs.status_code >= 400:
        raise RuntimeError(f"정리 단계 오류 {rs.status_code}: {rs.text[:300]}")
    t2 = time.perf_counter()
    d = client.get(f"{BASE}/documents/{doc}/items").json()
    s = d["summary"]
    if PAIRS_ONLY and not (client.get(f"{BASE}/documents/{doc}/guide").json().get("pairs")):
        return
    print(f"\n== {path.name}  올리기 {t1 - t0:.1f}초 · 정리와 약 연결 {t2 - t1:.1f}초 · 약 {s['total']}개 "
          f"(자동 {s['auto']} / 확인 필요 {s['undecided']} / 모름 {s['unknown']})")
    tm = (rs.json() or {}).get("timing")
    if tm:
        print(f"  └ 서버 안: AI 약 정리 {tm['ai_sec']}초 · 약 찾기 {tm['match_sec']}초")
    for it in d["items"]:
        mark = {"AUTO": "자동", "USER": "직접", "UNKNOWN": "모름", None: "미정"}.get(it["confirmed_by"], "?")
        print(f"  [{mark}] {it['drug_name']} -> {it.get('matched_item_seq') or '연결 없음'}")
    g = client.get(f"{BASE}/documents/{doc}/guide").json()
    print(f"  안내서: 병용 주의 {len(g.get('pairs') or [])}건 · 문서 {doc}")


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--pairs-only"]
    files = []
    for a in args:  # 폴더를 주면 안의 jpg·png를 모두 쓴다
        p = Path(a).expanduser()
        files += sorted(p.rglob("DRV-*")) if p.is_dir() else [p]
    if not files:
        sys.exit(__doc__)
    bad = [p.name for p in files if not SYNTHETIC_RE.match(p.name)]
    if bad:
        sys.exit(f"합성 시험 처방전(DRV-####_I##)만 올릴 수 있어요. 제외하세요: {', '.join(bad)}")
    with httpx.Client(timeout=120) as client:
        for p in files:
            try:
                check(client, p)
            except Exception as e:  # noqa: BLE001
                print(f"\n== {p.name} 실패: {e}")


if __name__ == "__main__":
    main()
