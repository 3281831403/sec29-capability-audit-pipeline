"""Process table over admitted holdings.

A question spans every process and set, so the table keeps processes in the outer
map and sets in the inner one, with the holding ids in arrival order.  The packed
form keeps one flat list per holding: id, process slot, capability slot, set
slot, stamp and the dangerous mark.  Inner lists are rebuilt from that list, so
nothing is written twice.
"""

from __future__ import annotations

import json

from . import CAPS, FLAGS, Tally

_MAGIC = "CA1"


def build(records, tally=None):
    """Group admitted holdings by process, then by set."""
    tally = Tally() if tally is None else tally
    groups = {}
    for record in records:
        tally.charge(1)
        groups.setdefault(record["process"], {}).setdefault(record["flag"], [record["id"]])
        tally.charge(1)
    return {
        "records": list(records),
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "keys": sorted(groups),
    }


def serialize(index, tally=None):
    """Write the table out as bytes."""
    tally = Tally() if tally is None else tally
    names = index["keys"]
    place = {name: position for position, name in enumerate(names)}
    rows = []
    for record in index["records"]:
        tally.charge(1)
        rows.append(
            [
                record["id"],
                place[record["process"]],
                CAPS.index(record["cap"]),
                FLAGS.index(record["flag"]),
                record["seq"],
                record["high"],
            ]
        )
    packed = [
        {"id": row[0], "process": row[1], "cap": row[2], "flag": row[3], "seq": row[4], "high": row[5]}
        for row in rows
    ]
    payload = {
        "m": _MAGIC,
        "z": names,
        "r": packed,
        "g": {
            name: {flag: list(ids) for flag, ids in sorted(flags.items())}
            for name, flags in sorted(index["groups"].items())
        },
    }
    return json.dumps(payload, indent=1, sort_keys=True).encode("utf-8")


def deserialize(data):
    """Rebuild a table from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("m") != _MAGIC:
        raise ValueError("unknown table payload")
    names = list(payload["z"])
    records = []
    groups = {}
    for packed in payload["r"]:
        rid, process_slot, cap_slot, flag_slot, stamp, high = packed
        process = names[process_slot]
        records.append(
            {
                "id": int(rid),
                "process": process,
                "cap": CAPS[cap_slot],
                "flag": FLAGS[flag_slot],
                "seq": int(stamp),
                "high": int(high),
            }
        )
        groups.setdefault(process, {}).setdefault(FLAGS[flag_slot], []).append(int(rid))
    return {
        "records": records,
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "keys": sorted(groups),
    }
