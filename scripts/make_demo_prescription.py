"""개발용(v2) 가상 처방 1건을 처방전 모양의 PNG로 그린다. 실제 문서·개인정보는 쓰지 않는다.
사용: .venv/bin/python scripts/make_demo_prescription.py [--record SYN2-00001] [--out /tmp/demo_prescription.png] [--stroke 1]
테스트용(v2_test)은 쓰지 않는다(12/21 한 번만 채점)."""
import argparse
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONTS = [
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
    "/Library/Fonts/AppleGothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]


def load_font(size: int):
    for p in FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    raise SystemExit("한글 글꼴을 찾지 못했어요. FONTS 목록에 글꼴 경로를 추가해 주세요.")


def load_records():
    return json.load(open(ROOT / "data/synthetic/v2/prescriptions.json", encoding="utf-8"))


def render(rec: dict, out: str, stroke: int = 0) -> None:
    def T(d, xy, text, **kw):
        d.text(xy, text, stroke_width=stroke, stroke_fill=kw.get("fill", "black"), **kw)

    W, H = 1240, 1754
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f_title, f_body, f_small = load_font(56), load_font(34), load_font(28)
    y = 80
    T(d, (W // 2, y), "처 방 전", font=f_title, fill="black", anchor="mm")
    y += 90
    d.line((80, y, W - 80, y), fill="black", width=3)
    y += 30
    T(d, (90, y), f"가상 문서(연구용)   환자: {rec['patient_name_masked']}   연령대: {rec['age_band']}", font=f_body, fill="black")
    y += 60
    T(d, (90, y), f"진료일: {rec['visit_date']}", font=f_body, fill="black")
    y += 60
    for dx in rec["diagnoses"]:
        T(d, (90, y), f"상병: [{dx['kcd_code']}] {dx['name']}", font=f_body, fill="black")
        y += 56
    y += 20
    d.line((80, y, W - 80, y), fill="black", width=2)
    y += 24
    T(d, (90, y), "처방 의약품의 명칭   1회량  횟수  일수", font=f_small, fill="black")
    y += 52
    for dr in rec["drugs"]:
        T(d, (90, y), dr["printed_name"], font=f_body, fill="black")
        y += 50
        T(d, (130, y), f"{dr['dose_per_time']}{dr['dose_unit']}   하루 {dr['times_per_day']}회   {dr['total_days']}일   {dr.get('timing') or ''}",
          font=f_small, fill="black")
        y += 70
        if y > H - 120:
            break
    img.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", default="SYN2-00001")
    ap.add_argument("--out", default="/tmp/demo_prescription.png")
    ap.add_argument("--stroke", type=int, default=0, help="글자 굵기 보정(0=기본, 1~2=굵게)")
    a = ap.parse_args()
    rec = next((r for r in load_records() if r["record_id"] == a.record), None)
    if rec is None:
        raise SystemExit(f"{a.record} 를 찾지 못했어요(개발용 v2 기준).")
    render(rec, a.out, a.stroke)
    print(f"저장: {a.out}  (약 {len(rec['drugs'])}종, 정답 품목 코드는 화면에 쓰지 않음)")


if __name__ == "__main__":
    main()
