"""IF-01 → IF-03 chain (IR:REQ-001 acceptance 1; UF-01-07 chain verification)."""
from __future__ import annotations

import copy
import json

from irsim.config.validate import validate_ir_config
from irsim.geometry.frames import build_frame_set
from irsim.scenarios import geom_ir0_config


def _reverse(d):
    if isinstance(d, dict):
        return {k: _reverse(d[k]) for k in reversed(list(d))}
    return d


def test_valid_configs_pass_and_hash_stable(tmp_path):
    hashes = set()
    for preset in ("SW0", "MW0", "LW0"):
        cfg = geom_ir0_config(preset, n_frames=3, frame_rate_hz=10.0)
        v = validate_ir_config(cfg)
        assert len(v.config_hash) == 64 and all(c in "0123456789abcdef" for c in v.config_hash)
        assert validate_ir_config(copy.deepcopy(cfg)).config_hash == v.config_hash
        assert validate_ir_config(_reverse(copy.deepcopy(cfg))).config_hash == v.config_hash
        path = tmp_path / f"{preset}.json"
        path.write_text(json.dumps(cfg), encoding="utf-8")
        assert validate_ir_config(path).config_hash == v.config_hash
        fs = build_frame_set(v)
        assert fs.k == 3 and fs.poses[0].nx == 640
        hashes.add(v.config_hash)
    assert len(hashes) == 3
