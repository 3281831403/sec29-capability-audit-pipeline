"""Question screening and row assembly.

A question names a floor on distinct capabilities and a cap on rows.  Screening
is strict: exactly the two keys ``min_caps`` and ``take``, a real integer floor
inside the documented capability span (``0..MAX_CAPS``) and a real integer cap
inside its own span (``1..MAX_TAKE``).  Booleans and floats are not integers
here.  A refused question moves nothing: the caller (pipeline) returns before
this module runs, so no cache, tally or counter is touched.

A row is one process in one set: how many *distinct* capabilities it holds
there and how many of its holdings are in the dangerous group (dangerous
holdings count per holding, including repeated capabilities).  Pairs below the
floor are dropped, the rest are ordered by dangerous count, then capability
count, then process, then set, and only **after** that ordering is the list
cut to ``take``.
"""

from __future__ import annotations

from . import MAX_CAPS, Tally

#: Largest row cap accepted by the door; ``take = MAX_TAKE + 1`` is the
#: out-of-range probe in the shipped question suite.
MAX_TAKE = 12

_REQUIRED_KEYS = frozenset(("min_caps", "take"))


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if frozenset(spec.keys()) != _REQUIRED_KEYS:
        return False, "spec_keys"
    floor = spec["min_caps"]
    if isinstance(floor, bool) or not isinstance(floor, int):
        return False, "spec_floor"
    if not 0 <= floor <= MAX_CAPS:
        return False, "spec_floor"
    take = spec["take"]
    if isinstance(take, bool) or not isinstance(take, int):
        return False, "spec_take"
    if not 1 <= take <= MAX_TAKE:
        return False, "spec_take"
    return True, ""


def _rank(row):
    return (-row["high"], -row["caps"], row["process"], row["flag"])


def run(index, memo, spec, tally=None):
    """Assemble the rows for an already screened question.

    Cache hits return a private copy of the stored answer and charge nothing;
    a miss scans every process/set slot, charging one unit per process touched,
    one per slot and one per holding id.  The assembled list is sorted before
    the cap is applied.
    """
    tally = Tally() if tally is None else tally
    floor = spec["min_caps"]
    take = spec["take"]
    key = (floor, take)
    ready = memo.take(key)
    if ready is not None:
        return ready
    by_id = index["by_id"]
    rows = []
    for process, flags in index["groups"].items():
        tally.charge(1)
        for flag, ids in flags.items():
            tally.charge(1)
            caps = set()
            high = 0
            for rid in ids:
                tally.charge(1)
                record = by_id[rid]
                caps.add(record["cap"])
                high += record["high"]
            cap_count = len(caps)
            if cap_count < floor:
                continue
            rows.append(
                {
                    "process": process,
                    "flag": flag,
                    "caps": cap_count,
                    "high": high,
                }
            )
    rows.sort(key=_rank)
    rows = rows[:take]
    memo.hold(key, rows)
    return rows
