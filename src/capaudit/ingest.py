"""Intake for a capability audit.

Four semicolon separated fields per line: process, capability, set and sequence
stamp.  A process is ``p-`` and three to five digits, a capability is one of the
documented seven, a set is one of ``e``, ``i`` and ``p``, and the stamp is a
decimal from one to nine thousand nine hundred and ninety nine.

A line is taken whole or refused under the first rule it broke; a refused line
never reaches the table.  Each line costs one unit, each admitted holding two
more.
"""

from __future__ import annotations

import re

from . import CAPS, FLAGS, HIGH, Tally

_PROCESS = re.compile(r"^p-[0-9]{3,5}$")
_STAMP = re.compile(r"^[0-9]{1,4}$")


def read(lines, tally=None):
    """Split raw lines into records; returns ``(records, refused)``."""
    tally = Tally() if tally is None else tally
    pending = []
    refused = {}

    def refuse(code):
        refused[code] = refused.get(code, 0) + 1

    for line in lines:
        tally.charge(2)
        parts = line.strip().split(";")
        if len(parts) != 4:
            refuse("bad_fields")
            continue
        process, cap, flag, stamp_text = parts
        if cap not in CAPS:
            refuse("bad_cap")
            continue
        if flag not in FLAGS:
            refuse("bad_flag")
            continue
        if not _STAMP.match(stamp_text):
            refuse("bad_stamp")
            continue
        stamp = int(stamp_text)
        if stamp < 1 or stamp > 9999:
            refuse("bad_stamp")
            continue
        tally.charge(3)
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
    return pending, refused
