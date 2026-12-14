"""IF-10 mesh visibility and multi-bounce paths (P1-1, REQ-032 ~ REQ-036).

UF-10-01 blocks.plan_blocks            UF-10-02 bvh.build_bvh              UF-10-03 intersect.Intersector.query
UF-10-04 visibility.compute_visibility UF-10-05 equivalent.equivalent_position
UF-10-06 tubes.ray_tubes               UF-10-07/08 chains.trace_chains     UF-10-09 mixed.trace_mixed_paths
UF-10-11 equivalent.CellAccumulator    UF-10-10 scene.trace_scene (entry point)

The IF-08 predictions (radarsim.evaluation.raytracing_pred) must not import this package.
"""
from .blocks import plan_blocks
from .bvh import build_bvh
from .equivalent import equivalent_position
from .intersect import Intersector
from .scene import trace_scene
from .visibility import compute_visibility

__all__ = ["Intersector", "build_bvh", "compute_visibility", "equivalent_position", "plan_blocks", "trace_scene"]
