"""Shared IR test helpers (OBJ fixtures)."""
from __future__ import annotations

from pathlib import Path

CUBE_VERTS = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
              (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
# outward counter-clockwise quads (1-based)
CUBE_QUADS_SIDE = [(1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8)]
CUBE_QUADS_CAPS = [(1, 4, 3, 2), (5, 6, 7, 8)]


def write_cube_obj(path: Path, half: float = 1.0, negative_caps: bool = True) -> Path:
    """2·half cube centred at the origin, z-up in OBJ terms; sides 'paint', caps 'metal'."""
    lines = ["# cube", "o cube", "mtllib none.mtl"]
    lines += [f"v {x * half} {y * half} {z * half}" for x, y, z in CUBE_VERTS]
    lines += ["vn 0 0 1", "vt 0 0", "usemtl paint", "s off"]
    lines += [f"f {a}/1/1 {b}/1/1 {c}/1/1 {d}/1/1" for a, b, c, d in CUBE_QUADS_SIDE]
    lines.append("usemtl metal")
    for quad in CUBE_QUADS_CAPS:
        idx = [i - 9 for i in quad] if negative_caps else list(quad)      # −8 … −1 refer to the 8 vertices
        lines.append("f " + " ".join(f"{i}//1" for i in idx))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
