"""UF-09-05 / UF-09-07: after a successful run_scenario the output directory holds only the requested products,
platform_state and metadata.json. Intermediate ArrayStore arrays that were not requested (raw when only slc is
asked for, slc and beta0_db when only sigma0_db is asked for) are removed with the .partial directory."""
import pytest

from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config


@pytest.mark.parametrize("products", [("slc",), ("sigma0_db",), ("raw", "sigma0_db"), ("raw", "slc", "beta0_db", "sigma0_db")])
def test_successful_run_leaves_only_requested_products(tmp_path, products):
    """Given a CPU run whose product list leaves out some intermediate arrays,
    When run_scenario succeeds, Then the output directory has exactly the requested products, platform_state.npy
    and metadata.json, and no .partial directory."""
    out = tmp_path / "out"
    run_scenario(geom0_config("X", grid_cells=(10, 10), products=products), output_dir=out,
                 options={"backend": "cpu"})
    expected = {f"{p}.npy" for p in products} | {"platform_state.npy", "metadata.json"}
    assert {p.name for p in out.iterdir()} == expected
    assert not (out / ".partial").exists()


def test_evaluation_still_runs_when_intermediates_are_removed(tmp_path):
    """Given evaluation on and only sigma0_db requested, When run_scenario succeeds,
    Then metrics are written and the intermediate raw/slc/beta0_db arrays are gone."""
    out = tmp_path / "out"
    res = run_scenario(geom0_config("X", grid_cells=(10, 10), products=("sigma0_db",)), output_dir=out,
                       options={"backend": "cpu", "evaluate": True})
    assert res.metrics_path is not None and res.metrics_path.exists()
    assert not (out / ".partial").exists()
    assert not any((out / f"{n}.npy").exists() for n in ("raw", "slc", "beta0_db"))
