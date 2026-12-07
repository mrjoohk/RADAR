"""UF-08-20 project_face: radar-geometry projection of a planar face onto the image grid (REQ-014, REQ-017)."""
import math

import numpy as np
import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation.face_projection import project_face

TRACK = np.column_stack([np.linspace(-150, 150, 301), np.full(301, 5000.0), np.full(301, 5000.0)])
X = np.arange(-60, 60.01, 0.5)
Y = np.arange(-40, 40.01, 0.2)


def _inside_rect(xx, yy, x0, x1, y0, y1):
    return (xx >= x0) & (xx <= x1) & (yy >= y0) & (yy <= y1)


def test_horizontal_face_projects_to_itself():
    poly = np.array([[-30.0, -20.0, 0.0], [30.0, -20.0, 0.0], [30.0, 20.0, 0.0], [-30.0, 20.0, 0.0]])
    mask, h = project_face(poly, TRACK, X, Y, 0.0, (0.35, 1.0), inset_res=0.0)
    yy, xx = np.meshgrid(Y, X, indexing="ij")
    ref = _inside_rect(xx, yy, -30, 30, -20, 20)
    assert mask.shape == (Y.size, X.size) and h.shape == mask.shape
    edge = ~_inside_rect(xx, yy, -29.6, 29.6, -19.85, 19.85) & _inside_rect(xx, yy, -30.4, 30.4, -20.15, 20.15)
    assert not np.any((mask ^ ref) & ~edge)                                  # differences on the boundary only
    assert np.allclose(h[mask], 0.0, atol=1e-6) and np.all(np.isnan(h[~mask]))


def test_tilted_face_layover_matches_range_geometry():
    """Points on a +20° face (normal towards the radar) map to the ground pixel with the same along-track
    coordinate and distance to the track; that pixel is in the mask and carries the point height."""
    d = math.radians(20)
    half = 15.0
    poly = np.array([[-half, -half * math.cos(d), half * math.sin(d)], [half, -half * math.cos(d), half * math.sin(d)],
                     [half, half * math.cos(d), -half * math.sin(d)], [-half, half * math.cos(d), -half * math.sin(d)]])
    mask, h = project_face(poly, TRACK, X, Y, 0.0, (0.35, 1.0), inset_res=0.0)
    rng = np.random.default_rng(0)
    u = rng.uniform(-0.8 * half, 0.8 * half, (200, 2))
    pts = np.column_stack([u[:, 0], u[:, 1] * math.cos(d), -u[:, 1] * math.sin(d)])
    rho = np.hypot(pts[:, 1] - 5000.0, pts[:, 2] - 5000.0)
    yg = 5000.0 - np.sqrt(rho ** 2 - 5000.0 ** 2)                 # same distance to the track line at z = 0
    ix = np.rint((pts[:, 0] - X[0]) / 0.5).astype(int)
    iy = np.rint((yg - Y[0]) / 0.2).astype(int)
    assert np.all(mask[iy, ix])
    # height per ground metre on this face is about 0.6, so half a 0.2 m pixel moves h by < 0.1 m
    assert np.max(np.abs(h[iy, ix] - pts[:, 2])) <= 0.15
    # foreshortening: the +20° face covers fewer ground pixels than its horizontal footprint
    flat = project_face(np.column_stack([poly[:, :2], np.zeros(4)]), TRACK, X, Y, 0.0, (0.35, 1.0), 0.0)[0]
    assert np.count_nonzero(mask) < np.count_nonzero(flat)


def test_projection_inset_erodes_three_resolution_units():
    poly = np.array([[-30.0, -20.0, 0.0], [30.0, -20.0, 0.0], [30.0, 20.0, 0.0], [-30.0, 20.0, 0.0]])
    m0, _ = project_face(poly, TRACK, X, Y, 0.0, (0.35, 1.0), inset_res=0.0)
    m3, h3 = project_face(poly, TRACK, X, Y, 0.0, (0.35, 1.0))            # default inset 3
    rows0, cols0 = np.nonzero(m0)
    rows3, cols3 = np.nonzero(m3)
    ry, rx = math.ceil(3 * 0.35 / 0.2), math.ceil(3 * 1.0 / 0.5)
    assert rows3.min() - rows0.min() == ry and rows0.max() - rows3.max() == ry
    assert cols3.min() - cols0.min() == rx and cols0.max() - cols3.max() == rx
    assert np.all(np.isnan(h3[~m3]))
    # a face outside the grid gives an empty mask (the caller records skipped)
    far = poly + np.array([500.0, 0.0, 0.0])
    assert not project_face(far, TRACK, X, Y, 0.0, (0.35, 1.0))[0].any()


def test_projection_rejects_curved_track():
    poly = np.array([[-30.0, -20.0, 0.0], [30.0, -20.0, 0.0], [30.0, 20.0, 0.0], [-30.0, 20.0, 0.0]])
    bent = TRACK.copy()
    bent[:, 1] += 0.005 * np.sin(np.linspace(0, np.pi, bent.shape[0]))
    with pytest.raises(EvaluationError) as ei:
        project_face(poly, bent, X, Y, 0.0, (0.35, 1.0))
    assert (ei.value.metric, ei.value.detail) == ("face_projection", "trajectory not straight")
    warped = poly.copy()
    warped[0, 2] = 0.01
    with pytest.raises(EvaluationError) as ei:
        project_face(warped, TRACK, X, Y, 0.0, (0.35, 1.0))
    assert ei.value.metric == "face_projection"
