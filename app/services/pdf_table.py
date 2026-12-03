"""글자가 든 PDF의 처방 표에서 약 목록을 직접 읽는다(AI 구조화·OCR 없이).

- 대상: 심평원 '내 진료정보 열람'의 처방조제정보 표(2026-11-17 팀이 받은 파일 서식). 머리글 이름으로 칸을 찾는다.
- 머리글을 못 찾으면 UnsupportedPdf. 호출한 쪽은 "이 형식은 아직 읽지 못해요. 사진으로 올려 주세요"로 안내한다.
- 약 이름은 표에 적힌 글자만 쓴다. 성분명은 화면 참고용이며 약 연결(매칭)에는 쓰지 않는다.
"""
from __future__ import annotations

import re
from datetime import date

import pymupdf

MAX_ROWS = 500


class UnsupportedPdf(Exception):
    """처방 표를 찾지 못했거나 필요한 머리글이 없다."""


def _squash(s) -> str:
    return re.sub(r"\s+", "", str(s or ""))


# 머리글(공백 제거) -> 내부 키. 앞부분이 맞으면 같은 칸으로 본다.
HEADERS = {
    # 머리글(공백 제거)에 이 글자가 들어 있으면 해당 칸으로 본다(합성·인쇄 잡음에 약하도록 '포함'으로 비교)
    "진료시작일": "date", "진료일자": "date", "조제일자": "date", "진료개시일": "date",
    "병·의원&약국": "clinic", "의료기관": "clinic", "처방기관": "clinic",
    "처방/조제": "kind", "진료형태": "kind",
    "약품명": "name",           # 약품명, 처방약품명, 투약약품명
    "성분명": "ingredient_en",
    "1회투약량": "dose", "1일투여횟수": "freq", "투약일수": "days",
    "용법": "usage",            # '3회/일 90일'
    "주상병코드": "kcd", "주상병명": "dz_name", "상병명": "dz_name",   # 진단명이 있는 표(기본진료정보·진료내역·내원이력)
}
NAME_RE = re.compile(r"^(?P<name>[^()]+?)(?:\((?P<ingr>.*)\))?_\((?P<strength>[^()]*)\)$")
USAGE_RE = re.compile(r"(?P<n>\d+)회/일(?P<d>\d+)일")
UNIT_RE = re.compile(r"^(?P<n>\d+(?:\.\d+)?)?(?P<unit>[가-힣A-Za-z]+)$")


def _col_map(header_row) -> dict[int, str] | None:
    m = {}
    for i, c in enumerate(header_row):
        h = _squash(c)
        for k, v in HEADERS.items():
            if k in h:
                m[i] = v
    return m if {"name", "kcd", "dz_name"} & set(m.values()) else None


def parse_drug_cell(cell: str) -> dict:
    """'리피토정(아토르바스타틴칼슘)_(10mg/1정)' -> 이름·성분·함량. 형식이 다르면 원문만 돌려준다."""
    raw = _squash(cell)
    m = NAME_RE.match(raw)
    if not m:
        return {"raw": raw, "name": raw, "ingredient_kr": None, "strength": None, "dose_unit": None}
    strength = m["strength"]
    core, _, per = strength.rpartition("/")
    u = UNIT_RE.match(per) if core else None
    if not u:
        core, unit = strength, None
    else:
        unit = u["unit"]
    return {"raw": raw, "name": m["name"] + (core or ""), "base_name": m["name"], "ingredient_kr": m["ingr"] or None,
            "strength": core or None, "dose_unit": unit}


def _num(v):
    try:
        return float(re.sub(r"[^\d.]", "", str(v)))
    except ValueError:
        return None


def _page_chars(page) -> list[tuple[float, float, str]]:
    chars = []
    for b in page.get_text("rawdict")["blocks"]:
        for ln in b.get("lines", []):
            dx, dy = ln.get("dir", (1, 0))
            if abs(dy) > 0.05 or dx < 0.99:  # 비스듬한 워터마크 글자는 표 내용이 아니다
                continue
            for sp in ln["spans"]:
                for ch in sp["chars"]:
                    if ch["c"].strip():
                        x0, y0, x1, y1 = ch["bbox"]
                        chars.append(((x0 + x1) / 2, (y0 + y1) / 2, ch["c"]))
    return chars


def _cell_text(chars, cell) -> str:
    """'글자 중심이 그 칸 안에 있는 글자'만 모은다(칸 경계에 걸친 옆 칸 글자가 섞이는 것을 막는다)."""
    cx0, cy0, cx1, cy1 = cell
    inside = sorted((y, x, c) for x, y, c in chars if cx0 <= x < cx1 and cy0 <= y < cy1)
    # 같은 줄(세로 위치가 가까운 것)끼리 왼쪽부터 이어 붙인다
    lines, cur, last_y = [], [], None
    for y, x, c in inside:
        if last_y is not None and abs(y - last_y) > 3:
            lines.append(cur); cur = []
        cur.append((x, c)); last_y = y
    if cur:
        lines.append(cur)
    return "\n".join("".join(c for _, c in sorted(l)) for l in lines)


def _grid_text(page, table, chars=None) -> list[list[str]]:
    chars = chars if chars is not None else _page_chars(page)
    return [["" if cell is None else _cell_text(chars, cell) for cell in row.cells] for row in table.rows]


def _merged_header(header_row) -> bool:
    """헤더 칸 하나에 서로 다른 헤더 이름이 둘 이상 들어 있으면 pymupdf가 칸을 잘못 합친 것이다."""
    for c in header_row:
        h = _squash(c)
        if len({v for k, v in HEADERS.items() if k in h}) >= 2:
            return True
    return False


def _col_bounds(page, table) -> list[float] | None:
    """헤더 줄을 가로지르는 세로선의 x 위치. 버전에 따라 find_tables가 칸을 합칠 때 쓰는 대체 경계."""
    r0 = table.rows[0].bbox
    y0, y1 = r0[1], r0[3]
    xs = []
    for dr in page.get_drawings():
        for it in dr["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                if abs(a.x - b.x) > 0.6:
                    continue
                x, lo, hi = a.x, min(a.y, b.y), max(a.y, b.y)
            elif it[0] == "re" and it[1].width <= 1.5:
                r = it[1]
                x, lo, hi = (r.x0 + r.x1) / 2, r.y0, r.y1
            else:
                continue
            if lo <= y0 + 2 and hi >= y1 - 2 and table.bbox[0] - 12 <= x <= table.bbox[2] + 12:
                xs.append(x)
    out = []
    for x in sorted(xs):
        if not out or x - out[-1] > 1.5:
            out.append(x)
    return out if len(out) >= 4 else None


def _grid_text_by_lines(page, table, chars, xs) -> list[list[str]]:
    grid = []
    for row in table.rows:
        _, ry0, _, ry1 = row.bbox
        for sy0, sy1 in _split_by_seq(chars, xs, ry0, ry1):
            grid.append([_cell_text(chars, (xa, sy0, xb, sy1)) for xa, xb in zip(xs, xs[1:])])
    return grid


def _split_by_seq(chars, xs, ry0, ry1) -> list[tuple[float, float]]:
    """pymupdf 2.x가 여러 행을 한 칸으로 합친 경우: 첫 칸(순번)에 숫자만 있는 줄이 둘 이상이면 그 줄마다 나눈다."""
    ys = sorted(y for x, y, c in chars if xs[0] <= x < xs[1] and ry0 <= y < ry1 and c.isdigit())
    anchors = []
    for y in ys:  # 같은 줄의 숫자(두 자리 순번)는 하나로
        if not anchors or y - anchors[-1] > 3:
            anchors.append(y)
    if len(anchors) < 2:
        return [(ry0, ry1)]
    step = min(b - a for a, b in zip(anchors, anchors[1:]))
    cuts = [ry0] + [(a + b) / 2 for a, b in zip(anchors, anchors[1:])] + [min(ry1, anchors[-1] + step / 2)]
    return list(zip(cuts, cuts[1:]))


def extract_records(data: bytes) -> tuple[list[dict], list[dict]]:
    """표를 읽어 (약 줄, 진단 줄)을 돌려준다. 어느 쪽도 없으면 UnsupportedPdf."""
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:  # noqa: BLE001
        raise UnsupportedPdf("PDF를 열 수 없어요") from e
    drug_rows, dx_rows = [], []
    for page in doc:
        chars = _page_chars(page)
        for t in page.find_tables():
            tab = _grid_text(page, t, chars)
            if not tab:
                continue
            cm = _col_map(tab[0])
            xs = _col_bounds(page, t)  # 세로선 기준 칸 경계
            # pymupdf 2.x가 칸을 합친 표(세로선 칸 수가 find_tables 칸 수보다 확실히 많음)는 세로선으로 다시 나눈다
            if not cm or _merged_header(tab[0]) or (xs and len(xs) - 1 > len(t.rows[0].cells) + 1):
                if xs:
                    tab2 = _grid_text_by_lines(page, t, chars, xs)
                    cm2 = _col_map(tab2[0])
                    if cm2 and not _merged_header(tab2[0]):
                        tab, cm = tab2, cm2
            if not cm:
                continue
            for r in tab[1:]:
                rec = {k: (r[i] if i < len(r) else None) for i, k in cm.items()}
                if "name" in cm.values():
                    nm = _squash(rec.get("name"))
                    if nm and "약품명" not in nm:
                        drug_rows.append(rec)
                elif _squash(rec.get("kcd")) or _squash(rec.get("dz_name")):
                    dx_rows.append(rec)
                if len(drug_rows) + len(dx_rows) > MAX_ROWS:
                    raise UnsupportedPdf("표가 너무 길어요")
    if not drug_rows and not dx_rows:
        raise UnsupportedPdf("처방·진단 표를 찾지 못했어요")
    return drug_rows, dx_rows


def extract_rows(data: bytes) -> list[dict]:
    return extract_records(data)[0]


KCD_CELL_RE = re.compile(r"^[A-Z]\d{2}(?:\.?\d{1,3})?$")


def _kcd_code(raw) -> str | None:
    """표의 주상병코드. '나의건강기록' 표는 양방 코드 앞에 A를 붙이므로(AN40 → N40) 그 경우에만 A를 뗀다."""
    code = _squash(raw).upper()
    if KCD_CELL_RE.match(code):
        c = code
    elif re.match(r"^A[A-Z]\d{2}", code) and KCD_CELL_RE.match(code[1:]):
        c = code[1:]
    else:
        return None
    return c if "." in c or len(c) <= 3 else c[:3] + "." + c[3:]


def _visits(dx_rows: list[dict]) -> list[dict]:
    """진료 한 건마다 날짜·병원·병명(같은 날짜·병원·병명은 1건). 날짜별 분석에 쓴다."""
    seen, out = set(), []
    for r in dx_rows:
        d = _squash(r.get("date"))
        d = d if re.match(r"\d{4}-\d{2}-\d{2}$", d) else None
        code = _kcd_code(r.get("kcd"))
        name = re.sub(r"[\r\n]+", "", str(r.get("dz_name") or "")).strip() or None
        clinic = _squash(r.get("clinic")) or None
        if not code and not name or (d, clinic, code, name) in seen:
            continue
        seen.add((d, clinic, code, name))
        out.append({"date": d, "clinic": clinic, "kcd_code": code, "name": name})
    return sorted(out, key=lambda x: x["date"] or "", reverse=True)


def _diagnoses(dx_rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in dx_rows:
        code = _kcd_code(r.get("kcd"))
        name = re.sub(r"[\r\n]+", "", str(r.get("dz_name") or "")).strip() or None  # 표 안에서 줄이 바뀐 곳만 이어 붙인다
        if not code and not name or (code, name) in seen:
            continue
        seen.add((code, name))
        out.append({"kcd_code": code, "name": name, "kcd_autocorrected": False})
    return out


def parse_prescription_pdf(data: bytes) -> dict:
    """약 줄(처방 한 건마다)과, 같은 약을 묶은 목록을 만든다. 묶음은 가장 최근 처방 기준."""
    rows, dx_rows = extract_records(data)
    items = []
    for r in rows:
        d = parse_drug_cell(r["name"])
        d.update(date=_squash(r.get("date")), clinic=_squash(r.get("clinic")), kind=_squash(r.get("kind")),
                 dose_per_time=_num(r.get("dose")), times_per_day=int(_num(r.get("freq")) or 0) or None,
                 total_days=int(_num(r.get("days")) or 0) or None)
        u = USAGE_RE.search(_squash(r.get("usage")))  # 나의건강기록: '3회/일 90일'
        if u:
            d["times_per_day"], d["total_days"] = int(u["n"]), int(u["d"])
        items.append(d)
    by = {}
    for it in sorted(items, key=lambda x: x["date"], reverse=True):  # 최근 날짜가 먼저
        e = by.setdefault(it["name"], dict(it, prescription_count=0))
        e["prescription_count"] += 1
    drugs = [{"name": e["name"], "edi_code": None, "dose_per_time": e["dose_per_time"], "dose_unit": e["dose_unit"],
              "times_per_day": e["times_per_day"], "total_days": e["total_days"], "timing": None,
              "last_date": e["date"], "prescription_count": e["prescription_count"], "ingredient_kr": e["ingredient_kr"]}
             for e in by.values()]
    dates = [i["date"] for i in items if re.match(r"\d{4}-\d{2}-\d{2}$", i["date"] or "")]
    dx = _diagnoses(dx_rows)
    if not dates:  # 진단만 있는 문서: 진료일 칸에서 가져온다
        dates = [d for d in (_squash(r.get("date")) for r in dx_rows) if re.match(r"\d{4}-\d{2}-\d{2}$", d)]
    return {"format": "HIRA_PRESCRIPTION", "row_count": len(items), "rows": items, "drugs": drugs,
            "diagnoses": dx, "visits": _visits(dx_rows), "visit_date": max(dates) if dates else None}
