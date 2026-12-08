"""시연·시험용 가상 서류 4종(진단서·처방전·약봉투·복약지도서)을 한 사람 몫으로 그린다. 실제 환자·병원 정보는 쓰지 않는다.
사용: python scripts/make_person_docs.py --name 김가상 --birth 1985-03-12 --record SYN2-00001 --out ~/Desktop/가상서류
이름·생년월일을 로그인한 회원의 이름·출생 연도와 맞추면 '본인 서류', 다르게 쓰면 '다른 사람 서류'로 시험된다."""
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
NOTE = "시연용 가상 서류 · 실제 환자·병원이 아닙니다"
W, H = 1240, 1754


def font(size):
    for p in FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    raise SystemExit("한글 글꼴을 찾지 못했어요. FONTS 목록에 글꼴 경로를 추가해 주세요.")


def load_record(rid):
    recs = json.load(open(ROOT / "data/synthetic/v2/prescriptions.json", encoding="utf-8"))
    r = next((x for x in recs if x["record_id"] == rid), None)
    if r is None:
        raise SystemExit(f"{rid} 를 찾지 못했어요.")
    return r


class Page:
    def __init__(self, title):
        self.img = Image.new("RGB", (W, H), "white")
        self.d = ImageDraw.Draw(self.img)
        self.f_t, self.f_b, self.f_s = font(56), font(34), font(28)
        self.d.text((W // 2, 90), title, font=self.f_t, fill="black", anchor="mm")
        self.d.line((80, 150, W - 80, 150), fill="black", width=3)
        self.d.text((W // 2, 190), NOTE, font=self.f_s, fill=(90, 90, 90), anchor="mm")
        self.y = 250

    def line(self, text, small=False, gap=58):
        self.d.text((90, self.y), text, font=self.f_s if small else self.f_b, fill="black")
        self.y += gap

    def rule(self):
        self.d.line((80, self.y, W - 80, self.y), fill="black", width=2)
        self.y += 24

    def save(self, path):
        self.img.save(path)


def person(p, name, birth, with_birth=True):
    p.line(f"성 명 : {name}")
    if with_birth:
        p.line(f"생년월일 : {birth}")


def dx_lines(p, rec):
    for dx in rec["diagnoses"]:
        p.line(f"병명 : [{dx['kcd_code']}] {dx['name']}")


def drug_lines(p, rec, usage=True):
    for dr in rec["drugs"][:5]:
        p.line(dr["printed_name"], gap=50)
        if usage:
            p.line(f"    {dr['dose_per_time']}{dr['dose_unit']}  하루 {dr['times_per_day']}회  {dr['total_days']}일  {dr.get('timing') or ''}", small=True, gap=64)


def build(name, birth, rec, out):
    out.mkdir(parents=True, exist_ok=True)
    date = rec["visit_date"]
    p = Page("진 단 서")
    person(p, name, birth); p.line(f"진단일 : {date}"); dx_lines(p, rec); p.rule()
    p.line("위와 같이 진단함.", small=True); p.line("가상의원  의사 홍가상", small=True)
    p.save(out / f"1_진단서_{name}.png")

    p = Page("처 방 전")
    person(p, name, birth); p.line(f"진료일 : {date}"); dx_lines(p, rec); p.rule()
    p.line("처방 의약품의 명칭   1회량  횟수  일수", small=True); drug_lines(p, rec)
    p.save(out / f"2_처방전_{name}.png")

    p = Page("약 봉 투")
    person(p, name, birth, with_birth=False); p.line(f"조제일 : {date}"); p.rule()  # 약봉투는 보통 이름만 적힌다
    drug_lines(p, rec); p.line("가상약국", small=True)
    p.save(out / f"3_약봉투_{name}.png")

    p = Page("복약지도서")
    person(p, name, birth); p.line(f"조제일 : {date}"); p.rule()
    drug_lines(p, rec, usage=False)
    p.line("정해진 시간에 물과 함께 드세요. 궁금한 점은 약사에게 문의하세요.", small=True)
    p.save(out / f"4_복약지도서_{name}.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--birth", required=True, help="예: 1985-03-12")
    ap.add_argument("--record", default="SYN2-00001")
    ap.add_argument("--out", default=str(Path.home() / "Desktop/가상서류"))
    a = ap.parse_args()
    out = Path(a.out).expanduser() / a.name
    build(a.name, a.birth, load_record(a.record), out)
    print("저장:", out)


if __name__ == "__main__":
    main()
