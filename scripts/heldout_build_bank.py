"""Build the held-out v2 question banks from EgoLife captions, auditable end to end.

Two steps, so curation is a committed, reviewable file rather than a judgement
hidden in a script:

1. ``--candidates`` lists every in-window caption line that places a
   vocabulary object (same verb and vocabulary rules as the v1 bank), plus each
   object's full placement history in that window for the invalidation check.
2. The default run reads ``evaluation/annotations/heldout/curation_v2.json``
   (each candidate accepted with its expected answer, or rejected with a
   reason) and writes the banks to ``evaluation/annotations/heldout_v2/``.

v2 = the frozen v1 queries (days 3, 6; copied unchanged) + new days 2, 5.
Question kinds (pre-registered before any v2 run):

- ``where``   last named placement in the window; scored by ``score_query``.
- ``abstain`` vocabulary object never mentioned in the whole caption hour.
- ``when``    same placement; correct if the answered time is within
              ``tolerance_s`` of the caption time.
- ``stale``   same placement re-asked at the wearer's next window (day 2->3,
              5->6): measures persistence across a day and whether an old
              sighting is reported with its time rather than as current.

    uv run python scripts/heldout_build_bank.py --candidates
    uv run python scripts/heldout_build_bank.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

WINDOWS = Path("evaluation/annotations/heldout_windows_v2.json")
V1_BANKS = Path("evaluation/annotations/heldout")
CURATION = Path("evaluation/annotations/heldout/curation_v2.json")
OUT = Path("evaluation/annotations/heldout_v2")
CAPTIONS = Path("outputs/evaluation/egolife/captions")
BASE_DATE = "2026-01-05"  # DAY1, same as egolife_fetch.py
NEW_DAYS = {2, 5}
WHEN_TOLERANCE_S = 120

VERB = re.compile(
    r"(放(到|在|进|回|入|下)|搁|摆(到|在)|扔(到|进|在)|挂(到|在)|插(到|在|进)|收(到|进))"
)
OBJ = {
    "手机": "cell phone", "水瓶": "bottle", "瓶": "bottle", "饮料": "bottle",
    "杯": "mug", "钥匙": "keys", "眼镜": "glasses", "钱包": "wallet",
    "书包": "backpack", "背包": "backpack", "包": "purse", "药": "medicine",
    "遥控器": "remote control", "手表": "watch", "充电": "charger",
    "数据线": "charger", "电脑": "laptop", "笔记本": "laptop", "书": "book",
    "锅": "cooking pot", "碗": "bowl", "盘": "plate", "碟": "plate",
    "筷": "cutlery", "勺": "cutlery", "叉": "cutlery", "刀": "cutlery",
    "盒": "box", "箱": "box", "篮": "basket", "纸": "paper",
    "垃圾袋": "garbage bag", "垃圾桶": "trash bin", "衣服": "clothes",
    "外套": "clothes", "毛巾": "towel", "鞋": "shoes", "外卖": "food",
}
PLACE = {
    "桌": "table", "柜": "storage cabinet", "冰箱": "refrigerator", "台": "counter",
    "水槽": "sink", "水池": "sink", "抽屉": "drawer", "床": "bed", "沙发": "sofa",
    "椅": "chair", "架": "shelf", "垃圾桶": "trash bin",
}
# Abstention candidates: vocabulary objects, Chinese caption words.
ABSENT = {
    "keys": "钥匙", "wallet": "钱包", "medicine": "药", "hearing aid": "助听器",
    "walking stick": "拐杖", "remote control": "遥控器", "watch": "手表",
}


def day_date(day: int) -> str:
    from datetime import date, timedelta

    y, m, d = (int(x) for x in BASE_DATE.split("-"))
    return (date(y, m, d) + timedelta(days=day - 1)).isoformat()


def caption_file(wearer: str, day: int, start: str) -> Path:
    return CAPTIONS / wearer / f"DAY{day}_{start[:2]}00.srt"


def lines_in_window(wearer: str, day: int, start: str, minutes: int):
    text = caption_file(wearer, day, start).read_text(encoding="utf-8")
    for block in text.strip().split("\n\n"):
        parts = block.strip().splitlines()
        if len(parts) < 3:
            continue
        stamp = parts[1].split(" --> ")[0]
        hh, mm, rest = stamp.split(":")
        if int(hh) * 60 + int(mm) >= minutes:
            continue
        clock = f"{int(start[:2]):02d}:{int(mm):02d}:{rest[:2]}"
        yield clock, " ".join(parts[2:])


def candidates(windows: list[dict]) -> list[dict]:
    out = []
    for w in windows:
        for clock, text in lines_in_window(w["wearer"], w["day"], w["start"], 30):
            m = VERB.search(text)
            if not m:
                continue
            before, after = text[: m.start()], text[m.start() :]
            objs = sorted({v for k, v in OBJ.items() if k in before or k in after[:4]})
            places = sorted({v for k, v in PLACE.items() if k in after})
            out.append(
                {
                    "wearer": w["wearer"], "day": w["day"], "time": clock, "caption": text,
                    "objects": objs, "places": places, "vocab_match": bool(objs and places),
                }
            )
    return out


def window_end(w: dict) -> str:
    hour = int(w["start"][:2])
    return f"{day_date(w['day'])}T{hour:02d}:30:00+00:00"


def build(windows: list[dict], curation: dict) -> dict[str, dict]:
    banks: dict[str, dict] = {}
    by_wearer: dict[str, list[dict]] = {}
    for w in windows:
        by_wearer.setdefault(w["wearer"], []).append(w)
    for wearer, ws in by_wearer.items():
        ws.sort(key=lambda w: w["day"])
        v1 = json.loads((V1_BANKS / f"{wearer}.json").read_text(encoding="utf-8"))
        queries = [{**q, "kind": "where" if q["expect_present"] else "abstain"} for q in v1["queries"]]
        placements = [
            {
                "item": a["item"], "day": a["day"], "place": a.get("place"),
                "room": a.get("room"), "observed_at": f"{day_date(a['day'])}T{a['time']}+00:00",
                "note": f"{a['caption']} (DAY{a['day']} {a['time']})"
                + (f"; {a['note']}" if a.get("note") else ""),
            }
            for a in curation["accept"]
            if a["wearer"] == wearer
        ]
        # v1 placements (days 3, 6) also feed the when/stale questions.
        for q in v1["queries"]:
            if q["expect_present"]:
                placements.append(
                    {
                        "item": q["item"], "day": q["asked_day"], "place": q.get("expect_place"),
                        "room": q.get("expect_room"), "observed_at": q["observed_at"],
                        "note": q.get("note"),
                    }
                )
        for w in ws:
            if w["day"] not in NEW_DAYS:
                continue
            for p in [p for p in placements if p["day"] == w["day"]]:
                queries.append(
                    {
                        "id": f"{p['item'].replace(' ', '_')}_d{w['day']}", "kind": "where",
                        "item": p["item"], "asked_day": w["day"], "asked_at": window_end(w),
                        "expect_present": True, "expect_place": p["place"],
                        "expect_room": p["room"], "observed_at": p["observed_at"], "note": p["note"],
                    }
                )
            hour_text = caption_file(wearer, w["day"], w["start"]).read_text(encoding="utf-8")
            for item, zh in ABSENT.items():
                if zh in hour_text:
                    continue
                queries.append(
                    {
                        "id": f"{item.replace(' ', '_')}_absent_d{w['day']}", "kind": "abstain",
                        "item": item, "asked_day": w["day"], "asked_at": window_end(w),
                        "expect_present": False,
                        "note": f"zero mentions of {zh} in the whole {w['start'][:2]}:00 caption hour (DAY{w['day']})",
                    }
                )
        extra = []
        for p in placements:
            w = next(x for x in ws if x["day"] == p["day"])
            extra.append(
                {
                    "id": f"when_{p['item'].replace(' ', '_')}_d{p['day']}", "kind": "when",
                    "item": p["item"], "asked_day": p["day"], "asked_at": window_end(w),
                    "expect_time": p["observed_at"], "tolerance_s": WHEN_TOLERANCE_S,
                }
            )
            nxt = next((x for x in ws if x["day"] == p["day"] + 1), None)
            if nxt is not None:
                extra.append(
                    {
                        "id": f"stale_{p['item'].replace(' ', '_')}_d{p['day']}_to_d{nxt['day']}",
                        "kind": "stale", "item": p["item"], "asked_day": nxt["day"],
                        "asked_at": window_end(nxt), "placed_at": p["observed_at"],
                        "expect_place": p["place"], "expect_room": p["room"],
                    }
                )
        banks[wearer] = {
            "_instructions": [
                "Held-out v2 bank: frozen v1 queries (days 3, 6) unchanged plus days 2, 5.",
                "Ground truth only from lmms-lab/EgoLife DenseCaption; curation decisions in "
                "evaluation/annotations/heldout/curation_v2.json. Frozen before any v2 run.",
                "queries: where/abstain (scored by score_query). extra: when (±tolerance_s) and "
                "stale (persistence and freshness across a day).",
            ],
            "wearer": wearer,
            "queries": queries,
            "extra": extra,
        }
    return banks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", action="store_true")
    args = parser.parse_args(argv)
    windows = json.loads(WINDOWS.read_text(encoding="utf-8"))["windows"]

    if args.candidates:
        new = [w for w in windows if w["day"] in NEW_DAYS]
        for c in candidates(new):
            flag = "*" if c["vocab_match"] else " "
            print(f"{flag} {c['wearer'][:2]} D{c['day']} {c['time']} {c['caption']} "
                  f"{c['objects']}@{c['places']}")
        return 0

    curation = json.loads(CURATION.read_text(encoding="utf-8"))
    banks = build(windows, curation)
    OUT.mkdir(parents=True, exist_ok=True)
    sums = []
    for wearer, bank in sorted(banks.items()):
        path = OUT / f"{wearer}.json"
        path.write_text(json.dumps(bank, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        sums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
        kinds: dict[str, int] = {}
        for q in bank["queries"] + bank["extra"]:
            kinds[q["kind"]] = kinds.get(q["kind"], 0) + 1
        print(wearer, kinds)
    (OUT / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
