"""글자 읽기 설정을 바꿔 가며 같은 이미지를 읽어 본다(읽기 전용, DB 없음).
사용: .venv/bin/python scripts/ocr_probe.py /tmp/demo_prescription.png
각 변형에서 줄별 신뢰도와 결과를 보여 준다. 실제 서비스 설정(app/services/ocr.py)은 바꾸지 않는다."""
import sys
from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType

BASE = {"Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE}
VARIANTS = {
    "A 현재 설정": {},
    "B 방향 판별 끔(use_cls=False)": {"Global.use_cls": False},
    "C 큰 변 한도 1280": {"Det.limit_side_len": 1280},
    "D 방향 판별 끔 + 큰 변 한도 1280": {"Global.use_cls": False, "Det.limit_side_len": 1280},
}

path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/demo_prescription.png"
for name, extra in VARIANTS.items():
    try:
        eng = RapidOCR(params={**BASE, **extra})
        r = eng(path)
        print(f"\n### {name}")
        for t, s in zip(r.txts or [], r.scores or []):
            print(f"{float(s):.2f} {t}")
    except Exception as e:
        print(f"\n### {name}  오류: {type(e).__name__}: {e}")
