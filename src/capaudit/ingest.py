"""Intake for a capability audit.

Four semicolon separated fields per line: process, capability, set and sequence
stamp.  A process is ``p-`` and three to five digits, a capability is one of the
documented seven, a set is one of ``e``, ``i`` and ``p``, and the stamp is a
decimal from one to nine thousand nine hundred and ninety nine.

A line is taken whole or refused under the first rule it broke; the gate order
mirrors the independent reference reader exactly (field count, process,
capability, set, stamp shape, stamp range) so the five refusal codes are
reproducible.  A refused line never reaches the table.

Counted work follows the module contract: each line examined costs one unit and
each admitted holding costs two more.
"""

from __future__ import annotations

import re

from . import CAPS, FLAGS, HIGH, Tally

_PROCESS = re.compile(r"^p-[0-9]{3,5}$")
_STAMP = re.compile(r"^[0-9]{1,4}$")

#: The five fixed refusal codes, in gate order.
REASON_CODES = ("bad_fields", "bad_process", "bad_cap", "bad_flag", "bad_stamp")


def classify(line):
    """Validate one raw line.

    Returns ``(reason, fields)`` where ``reason is None`` and ``fields`` is the
    normalized ``(process, cap, flag, stamp)`` tuple for an accepted line, or a
    refusal code with ``fields=None``.  Pure: it never touches a tally.
    """
    if not isinstance(line, str):
        return "bad_fields", None
    parts = line.strip().split(";")
    if len(parts) != 4:
        return "bad_fields", None
    process, cap, flag, stamp_text = parts
    if not _PROCESS.match(process):
        return "bad_process", None
    if cap not in CAPS:
        return "bad_cap", None
    if flag not in FLAGS:
        return "bad_flag", None
    if not _STAMP.match(stamp_text):
        return "bad_stamp", None
    stamp = int(stamp_text)
    if stamp < 1 or stamp > 9999:
        return "bad_stamp", None
    return None, (process, cap, flag, stamp)


def read(lines, tally=None):
    """Split raw lines into records; returns ``(records, refused)``."""
    tally = Tally() if tally is None else tally
    pending = []
    refused = {}

    def refuse(code):
        refused[code] = refused.get(code, 0) + 1

    for line in lines:
        tally.charge(1)
        reason, fields = classify(line)
        if reason is not None:
            refuse(reason)
            continue
        process, cap, flag, stamp = fields
        tally.charge(2)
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
