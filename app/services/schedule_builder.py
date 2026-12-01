"""복약 시간표: 처방 원문(복용 시점 글자·하루 횟수)을 칸에 옮기기만 한다. AI·추정 없음.

규칙(위에서부터 먼저 맞는 하나, docs/wireframe_5screens_초안.md 9-6 / D-01)
1. '필요시' 같은 글자 → 필요할 때 칸
2. 처방 글자에 아침·점심·저녁·취침(자기 전)이 있으면 그 칸. 하루 횟수와 칸 수가 다르면 나누지 않고 '나누지 못한 약'으로 둔다.
3. 시점 글자가 없으면 하루 횟수: 2번 = 아침·저녁, 3번 = 아침·점심·저녁, 4번 = 아침·점심·저녁·자기 전
4. 시점 글자 없는 하루 1번 = '하루 1번 · 시간은 처방 안내대로' 칸(시간을 정해 주지 않는다)
5. 그 밖(횟수 없음, 5번 이상)은 칸에 넣지 않고 이유를 적는다.
시각을 새로 정하지 않고, 식사와의 관계는 처방 원문을 그대로 보여 준다. 고정 문구는 약사 확인 대상이다.
"""
from __future__ import annotations

import re

SLOT_ORDER = ["MORNING", "LUNCH", "DINNER", "BEDTIME", "DAILY_UNSPECIFIED", "AS_NEEDED"]
SLOT_LABELS = {"MORNING": "아침", "LUNCH": "점심", "DINNER": "저녁", "BEDTIME": "자기 전",
               "DAILY_UNSPECIFIED": "하루 1번 · 시간은 처방 안내대로", "AS_NEEDED": "필요할 때"}
NOTE = "처방에 적힌 횟수와 복용 시점을 칸에 옮긴 표예요. 정확한 복용 시간은 처방한 의사·약사의 안내를 따르세요."
AS_NEEDED_RE = re.compile(r"필요\s*시|필요할\s*때|증상\s*시")
TEXT_SLOTS = [("MORNING", re.compile(r"아침")), ("LUNCH", re.compile(r"점심")),
              ("DINNER", re.compile(r"저녁")), ("BEDTIME", re.compile(r"취침|자기\s*전|잠자리"))]
BY_COUNT = {2: ["MORNING", "DINNER"], 3: ["MORNING", "LUNCH", "DINNER"], 4: ["MORNING", "LUNCH", "DINNER", "BEDTIME"]}


def dose_label(dose, unit) -> str | None:
    if dose is None:
        return None
    d = float(dose)
    n = str(int(d)) if d == int(d) else f"{d:g}"
    return f"{n}{unit or ''}"


def place(item: dict) -> tuple[list[str], str | None, str | None]:
    """(칸 목록, 적용 규칙, 칸에 못 넣은 이유)"""
    text = item.get("timing_text") or ""
    times = item.get("times_per_day")
    if AS_NEEDED_RE.search(text):
        return ["AS_NEEDED"], "AS_NEEDED_TEXT", None
    found = [k for k, rx in TEXT_SLOTS if rx.search(text)]
    if found:
        if times is None or times == len(found):
            return found, "TIMING_TEXT", None
        return [], None, "처방에 적힌 복용 시점과 하루 횟수가 달라서 칸에 나누지 못했어요. 약사에게 확인해 주세요."
    if times in BY_COUNT:
        return BY_COUNT[times], f"TIMES_{times}", None
    if times == 1:
        return ["DAILY_UNSPECIFIED"], "TIMES_1", None
    if times is None:
        return [], None, "하루 복용 횟수가 처방에 보이지 않아 칸에 나누지 못했어요."
    return [], None, f"하루 {times}번은 칸에 나누지 않았어요. 처방 안내를 확인해 주세요."


def build_schedule(items: list[dict]) -> dict:
    """items: [{item_id, drug_name, item_name, dose_per_time, dose_unit, times_per_day, total_days, timing_text, include_in_analysis}]"""
    slots = {k: [] for k in SLOT_ORDER}
    unscheduled = []
    for it in items:
        if it.get("include_in_analysis") is False:  # 진료기록에서 고르지 않은 과거 약
            continue
        name = it.get("item_name") or it["drug_name"]
        keys, rule, why = place(it)
        if not keys:
            unscheduled.append({"item_id": it.get("item_id"), "drug_name": name, "reason": why})
            continue
        for k in keys:
            slots[k].append({"item_id": it.get("item_id"), "drug_name": name,
                             "dose_label": dose_label(it.get("dose_per_time"), it.get("dose_unit")),
                             "source_text": (it.get("timing_text") or "").strip() or None,
                             "times_per_day": it.get("times_per_day"), "total_days": it.get("total_days"), "slot_source": "PRESCRIPTION", "rule": rule})
    return {"slot_order": [{"key": k, "label": SLOT_LABELS[k]} for k in SLOT_ORDER], "slots": slots,
            "unscheduled": unscheduled, "note": NOTE, "ai_generated": False,
            "empty": not any(slots.values()) and not unscheduled}


# ───────── 날짜별 표(처방일 기준) ─────────
import datetime as _dt

EXAMPLE_TIMES = {"MORNING": "08:00", "LUNCH": "12:00", "DINNER": "18:00", "BEDTIME": "22:00"}  # 예시, 약사 확인 대상
MEAL_RE = re.compile(r"식후|식전|식사|공복|식간")
DOSE_RE = re.compile(r"\d\s*(?:mg|g|mL|ml|μg|㎎|밀리그램|정|캡슐|포|회)")
NO_MEAL_NOTE = "식사와의 관계는 처방에 적혀 있지 않아요. 약사에게 확인해 주세요."
NO_PAIR_NOTE = "올려 주신 약끼리는 식약처 금기·주의 정보에서 같은 칸에 함께 먹으면 안 되는 조합이 확인되지 않았어요. 안전하다는 뜻은 아니에요."
NO_DAYS_NOTE = "처방 일수가 보이지 않아 모든 날에 표시했어요."
TABLE_KEYS = ["MORNING", "LUNCH", "DINNER", "BEDTIME", "DAILY_UNSPECIFIED", "AS_NEEDED"]
MAX_DAYS = 120


def meal_sentences(paragraphs: list[str]) -> list[str]:
    """식약처 용법 원문 문단 중 식사·공복이 나오는 문장만(원문 그대로, 최대 2개)."""
    out = []
    for p in paragraphs:
        for sent in re.split(r"(?<=[.다])\s+", p):
            if MEAL_RE.search(sent) and not DOSE_RE.search(sent) and sent.strip() not in out:  # 허가문서의 일반 용량 문장은 처방 용량과 다를 수 있어 뺀다
                out.append(sent.strip())
    return out[:2]


def build_table(items: list[dict], start_date=None, pair_rows: list[dict] | None = None,
                permit_usage: dict | None = None) -> dict:
    """items: build_schedule과 같은 줄 + item_seq(없을 수 있음). permit_usage: {item_id: [허가 용법 문단]}.
    pair_rows: [{item_seq_a, item_seq_b, prohbt_content, remark}] (식약처 함께 복용 금기)."""
    pair_rows = pair_rows or []
    permit_usage = permit_usage or {}
    usable = [it for it in items if it.get("include_in_analysis") is not False]
    placed = {}
    for it in usable:
        keys, rule, _ = place(it)
        if keys:
            placed[it["item_id"]] = keys
    cols_used = [k for k in TABLE_KEYS if any(k in v for v in placed.values())]
    # 각주: 약별 식사 기준(처방 원문 > 식약처 용법 원문 > 없음)
    notes: list[dict] = []
    ref_of: dict[int, list[int]] = {}

    def add(kind, drug, text, source=None):
        n = len(notes) + 1
        notes.append({"n": n, "kind": kind, "drug": drug, "text": text, "source": source})
        return n
    no_meal: list[tuple[int, str]] = []
    for it in usable:
        if it["item_id"] not in placed:
            continue
        name = it.get("item_name") or it["drug_name"]
        tt = (it.get("timing_text") or "").strip()
        if tt and MEAL_RE.search(tt):
            ref_of.setdefault(it["item_id"], []).append(add("MEAL", name, tt, "처방 원문"))
        else:
            sents = meal_sentences(permit_usage.get(it["item_id"], []))
            if sents:
                for s in sents:
                    ref_of.setdefault(it["item_id"], []).append(add("MEAL", name, s, f"식약처 의약품 제품 허가정보 – {name}"))
            else:
                no_meal.append((it["item_id"], name))
    if no_meal:  # 처방에 식사 기준이 없는 약은 주석 한 줄로 묶는다
        n = add("MEAL", ", ".join(nm for _, nm in no_meal), NO_MEAL_NOTE, None)
        for iid, _ in no_meal:
            ref_of.setdefault(iid, []).append(n)
    # 날짜별 칸(같은 날 같은 칸 = 같이 먹는 약)
    max_days = min(MAX_DAYS, max([it.get("total_days") or 1 for it in usable if it["item_id"] in placed] or [0]))
    no_days = any(it.get("total_days") is None for it in usable if it["item_id"] in placed)
    by_id = {it["item_id"]: it for it in usable}
    seq_of = {it["item_id"]: it.get("item_seq") for it in usable}
    pair_ids = set()
    pair_note_n = {}
    for pr in pair_rows:
        a = next((i for i, s in seq_of.items() if s and s == pr["item_seq_a"]), None)
        b = next((i for i, s in seq_of.items() if s and s == pr["item_seq_b"]), None)
        if a in placed and b in placed and set(placed[a]) & set(placed[b]):
            na = by_id[a].get("item_name") or by_id[a]["drug_name"]
            nb = by_id[b].get("item_name") or by_id[b]["drug_name"]
            n = add("PAIR", f"{na} + {nb}", (pr.get("prohbt_content") or "").strip() or "식약처 금기·주의 정보에 함께 복용 금기로 올라 있어요.",
                    "식약처 고시 의약품 적정사용(DUR) 정보")
            pair_ids |= {a, b}
            pair_note_n[a] = pair_note_n.get(a, []) + [n]
            pair_note_n[b] = pair_note_n.get(b, []) + [n]
    day_cells = []
    for d in range(1, max_days + 1):
        cells = {k: [] for k in cols_used}
        for it in usable:
            iid = it["item_id"]
            if iid not in placed:
                continue
            td = it.get("total_days")
            if td is not None and d > td:
                continue
            for k in placed[iid]:
                cells[k].append(iid)
        day_cells.append(cells)
    rows = []
    for d, cells in enumerate(day_cells, start=1):
        sig = tuple(tuple(cells[k]) for k in cols_used)
        if rows and rows[-1]["sig"] == sig:
            rows[-1]["day_to"] = d
        else:
            rows.append({"sig": sig, "day_from": d, "day_to": d, "cells": cells})
    sd = start_date if isinstance(start_date, _dt.date) else (_dt.date.fromisoformat(start_date) if start_date else None)
    out_rows = []
    for r in rows:
        cells = {}
        for k in cols_used:
            cells[k] = [{"item_id": i, "drug_name": by_id[i].get("item_name") or by_id[i]["drug_name"],
                         "dose_label": dose_label(by_id[i].get("dose_per_time"), by_id[i].get("dose_unit")),
                         "notes": ref_of.get(i, []) + pair_note_n.get(i, []), "warn": i in pair_ids}
                        for i in r["cells"][k]]
        out_rows.append({"day_from": r["day_from"], "day_to": r["day_to"],
                         "date_from": (sd + _dt.timedelta(days=r["day_from"] - 1)).isoformat() if sd else None,
                         "date_to": (sd + _dt.timedelta(days=r["day_to"] - 1)).isoformat() if sd else None,
                         "cells": cells})
    if no_days:
        add("DAYS", "", NO_DAYS_NOTE, None)
    return {"start_date": sd.isoformat() if sd else None,
            "start_note": None if sd else "처방일이 문서에서 읽히지 않아 날짜 대신 1일차, 2일차로 보여 드려요.",
            "columns": [{"key": k, "label": SLOT_LABELS[k], "example_time": EXAMPLE_TIMES.get(k)} for k in cols_used],
            "rows": out_rows, "footnotes": notes,
            "pair_note": None if pair_ids else NO_PAIR_NOTE,
            "time_note": "표의 시각은 일반적인 식사·취침 시간에 맞춘 예시예요. 처방 안내가 우선이고, 직접 바꿀 수 있어요."}
