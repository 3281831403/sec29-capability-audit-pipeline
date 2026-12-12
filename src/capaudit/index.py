"""Process table over admitted holdings.

A question spans every process and set, so the table keeps processes in the
outer map and sets in the inner one, with **every** holding id in arrival order
under its slot: one process in one set can hold many distinct capabilities and
several dangerous ones, and collapsing the slot to a single id would shrink both
counts.

The packed form is a compact, self-describing text frame: the sorted process
vocabulary and one frame row per holding with ``process, capability, set,
stamp, dangerous`` slot indices/values.  Capability and set slots index the
frozen :data:`capaudit.CAPS` / :data:`capaudit.FLAGS` tuples, so no names are
repeated.  Postings (the group maps) are rebuilt from the rows on load rather
than stored twice; serializing a deserialized table restores the exact bytes.
"""

from __future__ import annotations

import json

from . import CAPS, FLAGS, Tally

_MAGIC = "CA2"


def build(records, tally=None):
    """Group admitted holdings by process, then by set.

    Each record is charged twice (once for being read, once for being filed);
    the charge schedule is part of the stage's counted work.
    """
    tally = Tally() if tally is None else tally
    groups = {}
    for record in records:
        tally.charge(1)
        process_map = groups.setdefault(record["process"], {})
        slot = process_map.get(record["flag"])
        if slot is None:
            slot = []
            process_map[record["flag"]] = slot
        slot.append(record["id"])
        tally.charge(1)
    return {
        "records": list(records),
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "keys": sorted(groups),
    }


def serialize(index, tally=None):
    """Write the table out as compact, deterministic bytes."""
    tally = Tally() if tally is None else tally
    names = list(index["keys"])
    place = {name: position for position, name in enumerate(names)}
    frame_rows = []
    cap_pos = {name: position for position, name in enumerate(CAPS)}
    flag_pos = {name: position for position, name in enumerate(FLAGS)}
    for record in index["records"]:
        tally.charge(1)
        frame_rows.append(
            "%d,%d,%d,%d,%d"
            % (
                place[record["process"]],
                cap_pos[record["cap"]],
                flag_pos[record["flag"]],
                record["seq"],
                record["high"],
            )
        )
    payload = {
        "m": _MAGIC,
        "p": names,
        "r": ";".join(frame_rows),
    }
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def deserialize(data):
    """Rebuild a table from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("m") != _MAGIC:
        raise ValueError("unknown table payload")
    names = list(payload["p"])
    records = []
    groups = {}
    frame = payload.get("r", "")
    if frame:
        for rid, cell in enumerate(frame.split(";")):
            process_slot, cap_slot, flag_slot, stamp_text, high_text = cell.split(",")
            process = names[int(process_slot)]
            flag = FLAGS[int(flag_slot)]
            record = {
                "id": rid,
                "process": process,
                "cap": CAPS[int(cap_slot)],
                "flag": flag,
                "seq": int(stamp_text),
                "high": int(high_text),
            }
            records.append(record)
            groups.setdefault(process, {}).setdefault(flag, []).append(rid)
    return {
        "records": records,
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "keys": sorted(groups),
    }
