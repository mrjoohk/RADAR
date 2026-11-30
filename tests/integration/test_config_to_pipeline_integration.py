"""IF-01 chain: one ValidatedConfig drives IF-02 .. IF-07 (UF-01-06)."""
import json

from radarsim.config import validate_config
from radarsim.runner import last_trace, run_scenario
from radarsim.scenarios import geom0_config


def test_validated_config_drives_all_ifs(tmp_path):
    cfg = geom0_config("C", grid_cells=(8, 8), extra={"platform": {"n_pulses": 120}})
    vc = validate_config(cfg)
    res = run_scenario(cfg, output_dir=tmp_path / "run")
    tr = last_trace()
    order = ["IF-01.validate_config", "IF-02.build_platform_state", "IF-03.assemble_scatterers",
             "IF-04.synthesize_echo", "IF-05.form_slc", "IF-06.calibrate_slc", "IF-07.write_products"]
    ids = [m for m in tr.module_ids if m.startswith("IF-")]
    assert ids == order
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    assert md["config_hash"] == vc.config_hash == res.input_hash  # no external state vectors
    assert md["fast_time"]["t0_s"] == vc.derived.t_win_s and md["fast_time"]["n_samples"] == vc.derived.n_fast
    assert md["platform"]["n_pulses"] == vc.derived.n_pulses == 120
    assert md["imaging"]["upsample"] == vc["processing.upsample"]
    assert md["config_values"]["radar.look_angle_rad"] == vc["radar.look_angle_rad"]
