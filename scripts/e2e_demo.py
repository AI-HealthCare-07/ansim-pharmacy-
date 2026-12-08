"""가상 처방전 1장으로 업로드 → 글자 읽기 → 정리·약 연결 → 확인 → 확인 완료까지 한 번 돌린다.
서버가 떠 있어야 한다: .venv/bin/uvicorn app.main:app --port 8000
사용: .venv/bin/python scripts/e2e_demo.py /tmp/demo_prescription.png
확인 완료까지 가면 원본·OCR 원문이 즉시 지워진다(D-03). 개인 문서는 쓰지 말고 가상 문서만 쓴다."""
import json
import sys

import httpx

BASE = "http://localhost:8000/api/v1"


def show(title, r):
    print(f"\n== {title}  HTTP {r.status_code}")
    try:
        return r.json()
    except Exception:
        print(r.text[:300])
        return {}


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/demo_prescription.png"
    with httpx.Client(timeout=180) as c:
        with open(path, "rb") as fh:
            up = show("1 업로드·글자 읽기", c.post(f"{BASE}/documents",
                files={"file": ("demo.png", fh, "image/png")},
                data={"doc_type": "PRESCRIPTION", "consent_document_processing": "true",
                      "consent_health_sensitive": "true"}))
        print({k: up.get(k) for k in ("document_id", "status", "quality", "message", "error_code")})
        doc_id = up.get("document_id")
        if not doc_id or up.get("status") != "EXTRACTED":
            print("→ 여기서 멈춤: 글자 읽기가 끝나지 않았어요(다시 찍기/실패)."); return

        oc = c.post(f"{BASE}/documents/{doc_id}/owner-check", json={"is_mine": True})  # 가상 서류는 본인 것으로 답한다
        print("본인 확인:", oc.status_code, oc.text[:80])
        if oc.status_code >= 400:
            return
        st = show("2 정리·약 연결", c.post(f"{BASE}/documents/{doc_id}/structure"))
        if st.get("status") != "MATCHED":
            print(json.dumps(st, ensure_ascii=False)[:400]); return
        print("사용량:", st.get("usage"))

        rv = show("3 확인 화면용 목록", c.get(f"{BASE}/documents/{doc_id}/items"))
        print("요약:", rv.get("summary"), "| 진단:", [d.get("name") for d in rv.get("diagnoses", [])])
        for it in rv.get("items", []):
            top = (it["match_candidates"] or [{}])[0]
            stt = it.get("status") or {}
            print(f"  - {it.get('drug_name')}  → {top.get('item_name')} (점수 {top.get('score')}, 확인 {it.get('confirmed_by')})")
            print(f"      성분상태 {stt.get('ingredient_state')} / 연결 {stt.get('link')} | {stt.get('kind_note')}")
            print(f"      {stt.get('dur_note')}")

        for it in rv.get("items", []):
            if it["confirmed_by"] is not None:
                continue
            cands = it["match_candidates"] or []
            body = {"matched_item_seq": cands[0]["item_seq"]} if cands else {"unknown": True}
            show(f"4 선택(item {it['item_id']})", c.patch(f"{BASE}/documents/{doc_id}/items/{it['item_id']}", json=body))

        fin = show("5 확인 완료", c.put(f"{BASE}/documents/{doc_id}/confirmation"))
        print(json.dumps(fin, ensure_ascii=False)[:400])


if __name__ == "__main__":
    main()
