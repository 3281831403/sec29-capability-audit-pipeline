"""Capability holdings reported by a host audit.

Stages exchange plain dicts; these shapes are the frozen contract:

    Record = {"id": int, "process": str, "cap": str, "flag": str,
              "seq": int, "high": int}
    Row    = {"process": str, "flag": str, "caps": int, "high": int}
    Spec   = {"min_caps": int, "take": int}

One line is one holding: the process, the capability, the set it sits in and the
sequence stamp the audit put on it.  The seven capabilities are ``cap_chown``,
``cap_dac_override``, ``cap_net_bind_service``, ``cap_net_raw``, ``cap_setuid``,
``cap_sys_admin`` and ``cap_sys_ptrace``; the three sets are ``e`` (effective),
``i`` (inheritable) and ``p`` (permitted).

``HIGH`` marks the four capabilities that hand over the machine outright.  A row
is one process in one set: how many distinct capabilities it holds there and how
many of them are in ``HIGH``.

Every stage charges abstract work units for what it touches; a caller may hand
in a :class:`Tally`, otherwise the stage keeps a throw-away counter.
"""

from __future__ import annotations

__all__ = ["Tally", "CAPS", "FLAGS", "HIGH", "MAX_CAPS", "__version__"]

__version__ = "1"

CAPS = (
    "cap_chown",
    "cap_dac_override",
    "cap_net_bind_service",
    "cap_net_raw",
    "cap_setuid",
    "cap_sys_admin",
    "cap_sys_ptrace",
)
FLAGS = ("e", "i", "p")
HIGH = frozenset(
    ("cap_dac_override", "cap_net_raw", "cap_sys_admin", "cap_sys_ptrace")
)
MAX_CAPS = 7


class Tally:
    """Counts abstract work units charged by the stages that touch a line."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def charge(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def reset(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Tally(units=%d)" % self.units
