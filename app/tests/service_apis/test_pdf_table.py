"""심평원 처방조제정보 PDF(합성) 표 읽기. 실제 개인 기록은 쓰지 않는다."""
import json
from pathlib import Path

import pytest

from app.services.pdf_table import UnsupportedPdf, parse_prescription_pdf

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "hira_pdf"


@pytest.mark.parametrize("rid", ["PB-1627", "PB-0161", "PB-0714"])
def test_rows_and_names_match_truth(rid):
    truth = json.loads((FIX / f"{rid}_truth.json").read_text(encoding="utf-8"))
    r = parse_prescription_pdf((FIX / f"{rid}.pdf").read_bytes())
    assert r["row_count"] == sum(len(v["items"]) for v in truth["visits"])
    assert {d["name"] for d in r["drugs"]} == {n.replace(" ", "") for n in truth["drugs_in_document"]}


def test_not_a_prescription_table():
    import pymupdf
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "hello")
    with pytest.raises(UnsupportedPdf):
        parse_prescription_pdf(doc.tobytes())


def test_gov24_treatment_history_format():
    """정부24 '진료받은 내역' 서식(합성): 투약 약품명·투약일수만 있다."""
    r = parse_prescription_pdf((FIX / "gov24_PB-1873.pdf").read_bytes())
    assert r["row_count"] == 14
    assert {d["name"] for d in r["drugs"]} == {
        "리리카캡슐75mg", "쎄레브렉스캡슐200mg", "에페리손정50mg", "자누비아정100mg", "다이아벡스정500mg"}
    assert r["visit_date"] == "2026-08-23"


@pytest.mark.parametrize("fname,rows,names,visit", [
    ("mychart_PB-1300.pdf", 22, {"넥시움정20mg", "리피토정10mg", "무코스타정100mg", "슈다페드정60mg",
                                "아모잘탄정5/50mg", "크레스토정10mg", "페니라민정2mg"}, "2026-10-31"),   # 나의건강기록
    ("hira_meds_PB-1116.pdf", 2, {"카두라엑스엘서방정4mg"}, "2026-10-01"),                              # 내가 먹는 약 한눈에
    ("nhis_PB-1625.pdf", 10, {"넥시움정20mg", "노바스크정5mg", "란스톤LFDT정15mg", "렉사프로정10mg",
                              "무코스타정100mg"}, "2026-11-12"),                                         # 건보공단 진료내역
])
def test_other_formats(fname, rows, names, visit):
    r = parse_prescription_pdf((FIX / fname).read_bytes())
    assert r["row_count"] == rows and {d["name"] for d in r["drugs"]} == names and r["visit_date"] == visit


def test_mychart_usage_is_split():
    r = parse_prescription_pdf((FIX / "mychart_PB-1300.pdf").read_bytes())
    d = next(x for x in r["drugs"] if x["name"] == "넥시움정20mg")
    assert d["times_per_day"] == 1 and d["total_days"] == 84


def test_diagnosis_only_pdf_is_read_as_diagnoses():
    """심평원 기본진료정보: 약 이름은 없고 진단만 있다. 약 줄은 비고 진단은 읽는다."""
    r = parse_prescription_pdf((FIX / "hira_basic_info_no_drugs.pdf").read_bytes())
    assert r["drugs"] == [] and r["diagnoses"] and r["visit_date"]


def test_nhis_has_codes_with_diagnoses():
    r = parse_prescription_pdf((FIX / "nhis_PB-1625.pdf").read_bytes())
    assert r["diagnoses"] and all(d["kcd_code"] for d in r["diagnoses"])
