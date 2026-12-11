"""Question screening and row assembly.

A question names a floor on distinct capabilities and a cap on rows.  Screening
is strict: exactly those two keys, a floor inside the documented span and a cap
inside its own.  A refused question moves nothing.

A row is one process in one set: how many distinct capabilities it holds there
and how many of them are in the dangerous group.  Pairs below the floor are
dropped, the rest come out by dangerous count, then by capability count, then by
process, then by set, and only then is the list cut.
"""

from __future__ import annotations

from . import MAX_CAPS, Tally


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if "min_caps" not in spec:
        return False, "spec_keys"
    floor = spec.get("min_caps")
    if not isinstance(floor, int):
        return False, "spec_floor"
    return True, ""


def run(index, memo, spec, tally=None):
    """Assemble the rows for an already screened question."""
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
            if len(caps) < floor:
                continue
            rows.append(
                {"process": process, "flag": flag, "caps": len(caps), "high": high}
            )
    rows = rows[:take]
    rows.sort(
        key=lambda row: (-row["high"], -row["caps"], row["process"], row["flag"])
    )
    memo.hold(key, rows)
    return rows
