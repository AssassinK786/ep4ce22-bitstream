"""Relative source labels for routing nodes."""
import re


def src_label(node, x, y):
    """Source name relative to the destination LAB."""
    m = re.match(r"^(\w+?)_X(\d+)_Y(\d+)_N(\d+)(?:_I(\d+))?(?:\.(\w+))?$", node)
    if not m:
        return node
    kind, sx, sy, sn, si, port = m.groups()
    same = int(sx) == x and int(sy) == y
    tag = kind if same else f"{kind}@{int(sx)-x},{int(sy)-y}"
    if si is not None:
        tag += f"_I{si}"
    if kind in ("FF", "LCCOMB", "LOCAL_LINE"):
        tag += f"_N{sn}"
    return tag


def relbyte(hb, lane, db):
    """Absolute (frame byte, bit) of LAB-relative byte db for a row with high byte hb on bit lane.
    Rows run downward through frame bytes 295..1 and continue on the next lane (byte 295) when they pass byte 1 (295 bytes per lane; fixed 2026-11-26 from 294 with bl3, row Y30)."""
    import os
    period, dl = WRAP
    b = hb - db
    while b < LO:
        lane += dl
        b += period - gap(lane)
    while b >= LO + period:
        b -= period - gap(lane)
        lane -= dl
    return b, lane


def gap(lane):
    """Lanes 3 and up start one byte later: in lab_grid.json the row steps 21->20, 17->16, 13->12, 8->7 and 4->3 are 71 bytes, all
    others 70. Found with the column-36 bisect (2026-12-16): the LEs of row 21 past byte 1 sat one byte off. WRAPGAP=0 = old rule."""
    return 1 if GAP and lane >= 3 else 0


import os as _os
WRAP = tuple(int(v) for v in _os.environ.get("WRAP", "295,1").split(","))
LO = int(_os.environ.get("WRAPLO", "1"))
GAP = int(_os.environ.get("WRAPGAP", "1"))
