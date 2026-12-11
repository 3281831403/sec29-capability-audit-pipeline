"""Print every counted target beside its limit for this repository.

Usage, from the repository root::

    python tools/bench.py

The material is generated here, so a reading moves only when the implementation
moves.  One line per target: value, comparison, limit, verdict.  The last line
repeats the readings as JSON.
"""

from __future__ import annotations

import gc
import json
import random
import re
import sys
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from capaudit import Tally, cache, index, pipeline, query  # noqa: E402
from capaudit import CAPS, FLAGS, HIGH, MAX_CAPS  # noqa: E402

import re

CORPUS = 260
BAD = 13
QUERIES = 32
CAPACITY = 8

LARGE_CORPUS = 2600
LARGE_BAD = 130
LARGE_QUERIES = 320

ACCEPTED = CORPUS - BAD
LARGE_ACCEPTED = LARGE_CORPUS - LARGE_BAD

SUBJECTS = ("p-101", "p-202", "p-303", "p-404", "p-505", "p-606")
FLOORS = (0, 2, 4, 6)
TAKES = (1, 2, 3, 5)
CAPACITIES = (0, 1, 2, 8)

CODES = ("bad_fields", "bad_process", "bad_cap", "bad_flag", "bad_stamp")
SCOPE = "processes"
TOPS = "top_caps"
ROW_FIELDS = ("process", "flag", "caps", "high")
FLOOR_FIELD = "caps"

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

LIMITS = {"units": 5691, "take1": 1139, "intake": 1311, "bytes": 4514, "large": 450417, "peak": 1308857}

def f1(got, want):
    """Overlap of two row lists on the documented row fields."""
    got_items = {tuple(row[field] for field in ROW_FIELDS) for row in got}
    want_items = {tuple(row[field] for field in ROW_FIELDS) for row in want}
    if not want_items:
        return 1.0 if not got_items else 0.0
    if not got_items:
        return 0.0
    common = len(got_items & want_items)
    if not common:
        return 0.0
    precision = common / len(got_items)
    recall = common / len(want_items)
    return 2 * precision * recall / (precision + recall)


def floor_ok(rows, floor):
    """Every returned row must respect the floor it was asked under."""
    return all(row[FLOOR_FIELD] >= floor for row in rows)


def batch_with_rejects(seed, total, bad):
    """A batch of ``total`` lines with ``bad`` broken lines mixed in."""
    good = make_lines(seed, total - bad)
    half = len(good) // 2
    noisy = (bad_lines() * (bad // len(bad_lines()) + 1))[:bad]
    return good[:half] + noisy + good[half:]


def parse_reference(lines):
    """Independent reading: admit a holding and mark the dangerous six."""
    pending = []
    for line in lines:
        parts = line.strip().split(";")
        if len(parts) != 4:
            continue
        process, cap, flag, stamp_text = parts
        if not PROCESS_RE.match(process):
            continue
        if cap not in CAPS:
            continue
        if flag not in FLAGS:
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
    """Independent answer: one row per process and set, cut after ordering."""
    slots = {}
    for record in records:
        slot = slots.setdefault(
            (record["process"], record["flag"]),
            {"caps": set(), "high": 0},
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


def top_of(records):
    counts = {}
    for record in records:
        if not record["high"]:
            continue
        counts[record["cap"]] = counts.get(record["cap"], 0) + 1
    return sorted(counts, key=lambda name: (-counts[name], name))[:3]


def scope_of(records):
    return len({record["process"] for record in records})


def spec_at(process, floor, take):
    return {"min_caps": floor, "take": take}


def make_specs(seed, n, take=None):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        out.append(
            spec_at(
                rng.choice(SUBJECTS),
                rng.choice(FLOORS),
                take if take is not None else rng.choice(TAKES),
            )
        )
    return out

def make_lines(seed, n):
    """Deterministic audit: holdings spread over six processes and three sets."""
    rng = random.Random(seed)
    out = []
    for seat in range(n):
        process = SUBJECTS[seat] if seat < len(SUBJECTS) else rng.choice(SUBJECTS)
        out.append(
            "%s;%s;%s;%d" % (process, rng.choice(CAPS), rng.choice(FLAGS), seat + 1)
        )
    return out


def bad_lines():
    """Thirteen broken holdings spread over the five refusal codes."""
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


def malformed():
    """Twenty four broken holdings spread over the same five codes."""
    return [
        "a;b;c",
        "",
        "   ",
        "p-101;cap_net_raw;e",
        "p-101;cap_net_raw;e;1;x",
        "P-101;cap_net_raw;e;1",
        "p-;cap_net_raw;e;1",
        "p-1234567;cap_net_raw;e;1",
        "p-101;cap_mmap;e;1",
        "p-101;;e;1",
        "p-101;CAP_NET_RAW;e;1",
        "p-101;cap_net_raw;E;1",
        "p-101;cap_net_raw;x;1",
        "p-101;cap_net_raw; e;1",
        "p-101;cap_net_raw;e;0",
        "p-101;cap_net_raw;e;99999",
        "p-101;cap_net_raw;e;-1",
        "p-101;cap_net_raw;e; 1",
        "p-101;cap_net_raw;e;1.0",
        "p-101;cap_net_raw;e;+1",
        "p-101;cap_net_raw;e;0x1",
        "p-101;cap_net raw;e;1",
        "p-101;cap_net_raw;e;00001",
        "p-101;cap_net_raw;ee;1",
    ]


BAD_SPECS = [
    "not a question",
    None,
    7,
    {},
    {"min_caps": 2},
    {"min_caps": 2, "take": 3, "process": SUBJECTS[0]},
    {"caps": 2, "take": 3},
    {"min_caps": -1, "take": 3},
    {"min_caps": 8, "take": 3},
    {"min_caps": 2, "take": 0},
    {"min_caps": 2, "take": 13},
    {"min_caps": True, "take": 3},
    {"min_caps": 2.0, "take": 3},
    {"min_caps": "2", "take": 3},
]

def readings():
    """Every counted reading this repository is judged on, in one pass."""
    out = []
    lines = batch_with_rejects(21, CORPUS, BAD)
    reference = parse_reference(lines)

    tally = Tally()
    state = pipeline.open_batch(lines, capacity=CAPACITY, tally=tally)
    out.append(("intake units", tally.units, "<=", LIMITS["intake"]))
    report = pipeline.summary(state)
    out.append(("accepted lines", report["accepted"], "==", ACCEPTED))
    out.append(("rejected lines", report["rejected"], "==", BAD))
    out.append(("summary keys", len(report), "==", len(EXPECTED_FIELDS)))
    try:
        data = index.serialize(state["index"])
        again = index.serialize(state["index"])
        stable = 1 if data == again else 0
    except Exception:
        data = b""
        stable = 0
    out.append(("payload bytes", len(data), "<=", LIMITS["bytes"]))
    out.append(("stable payload", stable, "==", 1))

    asked = pipeline.open_batch(lines, capacity=CAPACITY)
    scores = []
    for spec in make_specs(31, QUERIES):
        scores.append(f1(pipeline.ask(asked, spec)["rows"], reference_rows(reference, spec)))
    out.append(("mean overlap", round(sum(scores) / len(scores), 4), ">=", 0.95))
    out.append(("question units", asked["tally"].units, "<=", LIMITS["units"]))

    tight = pipeline.open_batch(lines, capacity=CAPACITY)
    tight_scores = []
    for spec in make_specs(32, QUERIES, take=1):
        tight_scores.append(f1(pipeline.ask(tight, spec)["rows"], reference_rows(reference, spec)))
    out.append(("cap-one units", tight["tally"].units, "<=", LIMITS["take1"]))
    out.append(("cap-one overlap", round(sum(tight_scores) / len(tight_scores), 4), ">=", 0.95))

    warm = pipeline.open_batch(lines, capacity=CAPACITY)
    warm_specs = [
        spec_at(SUBJECTS[position % 3], FLOORS[position % len(FLOORS)], 5)
        for position in range(max(1, CAPACITY - 1))
    ]
    before = warm["tally"].units
    first = [pipeline.ask(warm, spec)["rows"] for spec in warm_specs]
    first_cost = warm["tally"].units - before
    before = warm["tally"].units
    second = [pipeline.ask(warm, spec)["rows"] for spec in warm_specs]
    second_cost = warm["tally"].units - before
    out.append(("warm cost ratio", round(0.0 if not first_cost else second_cost / first_cost, 3), "<=", 0.05))
    wrong = sum(1 for spec, rows in zip(warm_specs, second) if rows != reference_rows(reference, spec))
    out.append(("warm mismatch", wrong + (0 if first == second else 1), "==", 0))

    large_lines = batch_with_rejects(71, LARGE_CORPUS, LARGE_BAD)
    large_reference = parse_reference(large_lines)
    large = pipeline.open_batch(large_lines, capacity=CAPACITY)
    large_scores = [
        f1(pipeline.ask(large, spec)["rows"], reference_rows(large_reference, spec))
        for spec in make_specs(201, LARGE_QUERIES)
    ]
    out.append(("tenfold overlap", round(sum(large_scores) / len(large_scores), 4), ">=", 0.95))
    out.append(("tenfold units", large["tally"].units, "<=", LIMITS["large"]))

    memory_lines = batch_with_rejects(72, LARGE_CORPUS, LARGE_BAD)
    gc.collect()
    tracemalloc.start()
    memory_state = pipeline.open_batch(memory_lines, capacity=CAPACITY)
    for spec in make_specs(202, 100):
        pipeline.ask(memory_state, spec)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    out.append(("tenfold peak", peak, "<=", LIMITS["peak"]))

    faulty = pipeline.open_batch(bad_lines())
    out.append(("broken batch refused", pipeline.summary(faulty)["rejected"], "==", BAD))

    probe = pipeline.open_batch(make_lines(22, 80), capacity=CAPACITY)
    leaked = 0
    for spec in BAD_SPECS[:12]:
        try:
            answer = pipeline.ask(probe, spec)
            if answer.get("ok"):
                leaked += 1
        except Exception:
            leaked += 1
    out.append(("malformed questions taken", leaked, "==", 0))

    one = pipeline.open_batch(make_lines(23, CORPUS), capacity=CAPACITY)
    two = pipeline.open_batch(make_lines(23, CORPUS), capacity=CAPACITY)
    out.append(("same summary text", 1 if pipeline.text(one) == pipeline.text(two) else 0, "==", 1))

    try:
        restored = index.deserialize(data)
    except Exception:
        restored = None
    mismatch = 0
    for spec in make_specs(33, 6):
        try:
            if restored is None:
                mismatch += 1
            elif query.run(restored, cache.Memo(4), spec) != reference_rows(reference, spec):
                mismatch += 1
        except Exception:
            mismatch += 1
    out.append(("rebuild mismatch", mismatch, "==", 0))
    return out


def main():
    print("%-24s %14s   %-12s %s" % ("target", "value", "threshold", "verdict"))
    failures = 0
    try:
        measured = readings()
    except Exception as exc:  # pragma: no cover - a shipped build may raise
        print("measurement failed: %r" % (exc,))
        return 1
    metrics = {}
    for name, value, op, limit in measured:
        if op == "<=":
            ok = value <= limit
        elif op == ">=":
            ok = value >= limit
        else:
            ok = value == limit
        failures += 0 if ok else 1
        metrics[name] = value
        print("%-24s %14s   %-12s %s" % (name, value, op + " " + str(limit), "PASS" if ok else "FAIL"))
    print("\n%d/%d targets met" % (len(measured) - failures, len(measured)))
    print("METRICS " + json.dumps(metrics, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())

