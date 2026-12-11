"""Public checks for the capability audit report.

The audit is generated deterministically, so a failure is reproducible.  These
checks pin what a batch says about itself, what a row looks like, how the floor
trims a row list, and that a broken line never reaches the table.
"""

from __future__ import annotations

import json
import random
import re

from capaudit import CAPS, FLAGS, HIGH, pipeline

CORPUS = 260
BAD = 13

SUBJECTS = ("p-101", "p-202", "p-303", "p-404", "p-505", "p-606")
FLOORS = (0, 2, 4, 6)

ROW_FIELDS = ("process", "flag", "caps", "high")

EXPECTED_FIELDS = {
    "accepted",
    "rejected",
    "reject_reasons",
    "records",
    "processes",
    "requests",
    "served",
    "memo_hits",
    "memo_misses",
    "top_caps",
    "version",
}

PROCESS_RE = re.compile(r"^p-[0-9]{3,5}$")
STAMP_RE = re.compile(r"^[0-9]{1,4}$")


def make_lines(seed, n):
    rng = random.Random(seed)
    out = []
    for seat in range(n):
        process = SUBJECTS[seat] if seat < len(SUBJECTS) else rng.choice(SUBJECTS)
        out.append(
            "%s;%s;%s;%d" % (process, rng.choice(CAPS), rng.choice(FLAGS), seat + 1)
        )
    return out


def bad_lines():
    return [
        "p-101;cap_net_raw;e",
        "",
        "p-101;cap_net_raw;e;1;x",
        "P-101;cap_net_raw;e;1",
        "p-;cap_net_raw;e;1",
        "p-101;cap_mmap;e;1",
        "p-101;CAP_NET_RAW;e;1",
        "p-101;cap_net_raw;E;1",
        "p-101;cap_net_raw;x;1",
        "p-101;cap_net_raw;e;0",
        "p-101;cap_net_raw;e;10000",
        "p-101;cap_net_raw;e;1.0",
        "p-101;;e;1",
    ]


def parse_reference(lines):
    pending = []
    for line in lines:
        parts = line.strip().split(";")
        if len(parts) != 4:
            continue
        process, cap, flag, stamp_text = parts
        if not PROCESS_RE.match(process):
            continue
        if cap not in CAPS or flag not in FLAGS:
            continue
        if not STAMP_RE.match(stamp_text):
            continue
        stamp = int(stamp_text)
        if not 1 <= stamp <= 9999:
            continue
        pending.append(
            {
                "id": len(pending),
                "process": process,
                "cap": cap,
                "flag": flag,
                "seq": stamp,
                "high": 1 if cap in HIGH else 0,
            }
        )
    return pending


def rank(row):
    return (-row["high"], -row["caps"], row["process"], row["flag"])


def reference_rows(records, spec):
    slots = {}
    for record in records:
        slot = slots.setdefault(
            (record["process"], record["flag"]), {"caps": set(), "high": 0}
        )
        slot["caps"].add(record["cap"])
        slot["high"] += record["high"]
    rows = [
        {
            "process": process,
            "flag": flag,
            "caps": len(slot["caps"]),
            "high": slot["high"],
        }
        for (process, flag), slot in slots.items()
        if len(slot["caps"]) >= spec["min_caps"]
    ]
    rows.sort(key=rank)
    return rows[: spec["take"]]


def spec_at(process, floor, take):
    return {"min_caps": floor, "take": take}


def test_batch_counts_taken_and_refused_lines():
    lines = make_lines(11, 48) + bad_lines()
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == 48
    assert report["rejected"] == BAD
    assert report["records"] == 48
    assert sum(report["reject_reasons"].values()) == BAD


def test_row_shape_and_ranking():
    lines = make_lines(12, CORPUS)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    spec = spec_at(SUBJECTS[0], 2, 5)
    answer = pipeline.ask(state, spec)
    assert answer["ok"] is True
    rows = answer["rows"]
    assert isinstance(rows, list)
    assert rows
    assert len(rows) <= 5
    for row in rows:
        assert set(row) == set(ROW_FIELDS)
        assert isinstance(row["caps"], int) and not isinstance(row["caps"], bool)
        assert isinstance(row["high"], int)
        assert row["caps"] >= 2
        assert row["high"] >= 0
    assert [tuple(row[k] for k in ROW_FIELDS) for row in rows] == [
        tuple(row[k] for k in ROW_FIELDS) for row in reference_rows(reference, spec)
    ]
    order = [rank(row) for row in rows]
    assert order == sorted(order)


def test_floor_narrows_the_row_list():
    lines = make_lines(13, 220)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    for floor in FLOORS:
        spec = spec_at(SUBJECTS[1], floor, 3)
        got = pipeline.ask(state, spec)["rows"]
        assert got == reference_rows(reference, spec), floor
        assert all(row["caps"] >= floor for row in got), floor


def test_refused_lines_stay_out_of_the_table():
    good = make_lines(14, 32)
    lines = good[:16] + bad_lines() + good[16:]
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == 32
    assert report["rejected"] == BAD
    assert report["records"] == 32
    assert len(state["index"]["records"]) == 32


def test_summary_columns():
    lines = make_lines(15, 64)
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["version"] == "1"
    assert report["accepted"] == 64
    assert isinstance(report["top_caps"], list)
    assert len(report["top_caps"]) <= 3
    assert json.loads(pipeline.text(state)) == report
