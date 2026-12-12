"""Bounded store for answered row lists.

Keys are the ``(floor, take)`` pair a caller asks with.  The shelf is a strict
LRU: at most ``capacity`` keys are resident (capacity zero keeps nothing) and an
overflow evicts the least recently used entry.

A stored list never leaves the store by reference: both :meth:`take` and
:meth:`hold` copy the flat row lists (and their row dicts), so a caller that
clears, rewrites or appends to a returned list cannot change a later answer.
"""

from __future__ import annotations

from collections import OrderedDict


def _copy_rows(rows):
    """Copy a list of flat row dicts (all values are immutable)."""
    return [dict(row) for row in rows]


class Memo:
    """A bounded LRU store for assembled answers."""

    def __init__(self, capacity=8):
        self.capacity = int(capacity)
        self._items = OrderedDict()
        self.hits = 0
        self.misses = 0

    def take(self, key):
        if key in self._items:
            self.hits += 1
            self._items.move_to_end(key)
            return _copy_rows(self._items[key])
        self.misses += 1
        return None

    def hold(self, key, rows):
        if self.capacity <= 0:
            return
        if key in self._items:
            self._items.move_to_end(key)
            self._items[key] = _copy_rows(rows)
            return
        while len(self._items) >= self.capacity:
            self._items.popitem(last=False)
        self._items[key] = _copy_rows(rows)

    def __len__(self):
        return len(self._items)

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._items)}
