from app.services.schedule_builder import build_schedule, dose_label, place


def _it(**kw):
    base = {"item_id": 1, "drug_name": "가정", "item_name": None, "dose_per_time": 1, "dose_unit": "정",
            "times_per_day": 3, "total_days": 7, "timing_text": None, "include_in_analysis": True}
    base.update(kw)
    return base


def test_dose_label():
    assert dose_label(1, "정") == "1정" and dose_label(0.5, "캡슐") == "0.5캡슐" and dose_label(None, "정") is None


def test_by_count_and_never_invent_time_for_once_a_day():
    assert place(_it(times_per_day=2))[0] == ["MORNING", "DINNER"]
    assert place(_it(times_per_day=3))[0] == ["MORNING", "LUNCH", "DINNER"]
    assert place(_it(times_per_day=4))[0][-1] == "BEDTIME"
    assert place(_it(times_per_day=1))[0] == ["DAILY_UNSPECIFIED"]  # 아침으로 옮기지 않는다(D-01)


def test_text_beats_count_and_mismatch_is_not_guessed():
    assert place(_it(times_per_day=1, timing_text="취침 전"))[0] == ["BEDTIME"]
    assert place(_it(times_per_day=2, timing_text="아침 저녁 식후 30분"))[0] == ["MORNING", "DINNER"]
    keys, rule, why = place(_it(times_per_day=3, timing_text="아침 식후"))
    assert keys == [] and why
    assert place(_it(times_per_day=None, timing_text="필요시"))[0] == ["AS_NEEDED"]


def test_unscheduled_reasons_and_skip_unselected():
    r = build_schedule([_it(times_per_day=None), _it(item_id=2, times_per_day=6), _it(item_id=3, include_in_analysis=False)])
    assert len(r["unscheduled"]) == 2 and all(u["reason"] for u in r["unscheduled"])
    assert not any(r["slots"].values()) and r["ai_generated"] is False


def test_slot_entry_keeps_prescription_text():
    r = build_schedule([_it(times_per_day=2, timing_text="식후 30분", item_name="화록소정")])
    e = r["slots"]["MORNING"][0]
    assert e["drug_name"] == "화록소정" and e["dose_label"] == "1정" and e["source_text"] == "식후 30분" and e["total_days"] == 7
    assert [s["key"] for s in r["slot_order"]][-2:] == ["DAILY_UNSPECIFIED", "AS_NEEDED"]


def test_build_table_ranges_and_notes():
    from app.services.schedule_builder import build_table
    items = [{"item_id": 1, "drug_name": "A", "item_name": "에이정", "item_seq": "1", "dose_per_time": 1, "dose_unit": "정",
              "times_per_day": 2, "total_days": 2, "timing_text": "식후 30분", "include_in_analysis": True},
             {"item_id": 2, "drug_name": "B", "item_name": "비정", "item_seq": "2", "dose_per_time": 1, "dose_unit": "정",
              "times_per_day": 2, "total_days": 5, "timing_text": None, "include_in_analysis": True}]
    t = build_table(items, "2026-12-01", [{"item_seq_a": "1", "item_seq_b": "2", "prohbt_content": "금기"}], {})
    assert [(r["day_from"], r["day_to"]) for r in t["rows"]] == [(1, 2), (3, 5)]
    assert t["rows"][0]["date_from"] == "2026-12-01"
    kinds = [f["kind"] for f in t["footnotes"]]
    assert kinds.count("PAIR") == 1 and kinds.count("MEAL") == 2
    t2 = build_table(items, None, [], {})
    assert t2["rows"][0]["date_from"] is None and t2["pair_note"]
