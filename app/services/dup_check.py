"""같은 성분·같은 효능군 약 찾기. 공식 데이터에 올라 있는 것만 돌려주고, 이름이나 성분을 추정하지 않는다.

- 같은 성분: 심평원 주성분코드(v_item_ingredients)가 같은 서로 다른 품목
- 같은 효능군: 식약처 DUR '효능군중복'(dur_api_items)의 효능군이 같은 서로 다른 품목
데이터가 없으면 빈 목록을 돌려준다(없다고 안전하다는 뜻은 아니다).
"""
from __future__ import annotations

import logging
import re

log = logging.getLogger(__name__)

SQL_EFFECT = ("SELECT item_seq, effect_name FROM dur_api_items WHERE dur_type = '효능군중복' "
              "AND item_seq = ANY($1::text[]) AND effect_name IS NOT NULL AND effect_name <> ''")
SQL_INGR = ("SELECT item_seq::text AS item_seq, main_ingredient_code FROM v_item_ingredients "
            "WHERE item_seq::text = ANY($1::text[])")


SQL_PERMIT_INGR = ("SELECT item_seq::text AS item_seq, main_item_ingr FROM medicine_permit_detail "
                   "WHERE item_seq::text = ANY($1::text[]) AND main_item_ingr IS NOT NULL")
M_RE = re.compile(r"\[(M\d+)\]([^|\[]+)")


def group_dups(effect_rows: list[dict], ingr_rows: list[dict], permit_rows: list[dict] | None = None) -> list[dict]:
    """[{kind: INGREDIENT|EFFECT, label, source, seqs}]. 같은 약 묶음이 두 근거로 나오면 성분 쪽만 남긴다.
    permit_rows: 식약처 허가정보 주성분 '[M코드]성분명|…'. 복합제는 성분 하나만 겹쳐도 같은 성분으로 본다."""
    out, taken = [], set()
    by_m: dict[str, tuple[str, set]] = {}
    for r in permit_rows or []:
        for code, nm in M_RE.findall(r.get("main_item_ingr") or ""):
            base = (nm.strip().split() or [""])[0]  # "아세트아미노펜 과립"처럼 공백 뒤에 붙은 제형 표시는 뺀다. 코드가 달라도 성분 이름이 같으면 같은 성분
            if base:
                by_m.setdefault(base, (base, set()))[1].add(str(r["item_seq"]))
    for code, (nm, s) in sorted(by_m.items()):
        if len(s) >= 2:
            taken.add(frozenset(s))
            out.append({"kind": "INGREDIENT", "label": nm, "source": "MFDS", "seqs": sorted(s)})
    by_code: dict[str, set] = {}
    for r in ingr_rows:
        if r.get("main_ingredient_code"):
            by_code.setdefault(r["main_ingredient_code"], set()).add(str(r["item_seq"]))
    for code, s in sorted(by_code.items()):
        if len(s) >= 2 and frozenset(s) not in taken:
            taken.add(frozenset(s))
            out.append({"kind": "INGREDIENT", "label": None, "source": "HIRA", "seqs": sorted(s)})
    by_eff: dict[str, set] = {}
    for r in effect_rows:
        if (r.get("effect_name") or "").strip():
            by_eff.setdefault(r["effect_name"].strip(), set()).add(str(r["item_seq"]))
    for eff, s in sorted(by_eff.items()):
        if len(s) >= 2 and frozenset(s) not in taken:
            taken.add(frozenset(s))
            out.append({"kind": "EFFECT", "label": eff, "source": "MFDS_DUR", "seqs": sorted(s)})
    return out


async def load_dups(conn, seqs: list[str]) -> list[dict]:
    seqs = sorted({str(s) for s in seqs if s})
    if len(seqs) < 2:
        return []
    try:
        eff = await conn.execute_query_dict(SQL_EFFECT, [seqs])
    except Exception:  # noqa: BLE001
        log.warning("효능군중복 조회 실패", exc_info=True)
        eff = []
    try:
        ing = await conn.execute_query_dict(SQL_INGR, [seqs])
    except Exception:  # noqa: BLE001
        log.warning("주성분 조회 실패", exc_info=True)
        ing = []
    try:
        per = await conn.execute_query_dict(SQL_PERMIT_INGR, [seqs])
    except Exception:  # noqa: BLE001
        log.warning("허가정보 주성분 조회 실패", exc_info=True)
        per = []
    return group_dups(eff, ing, per)
