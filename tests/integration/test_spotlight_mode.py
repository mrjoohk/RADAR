"""Integration test for spotlight mode pipeline."""
import numpy as np
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from sar_imaging.pipeline.e2e import run_pipeline


def test_spotlight_pipeline_runs():
    """Spotlight mode pipeline should complete without errors."""
    results = run_pipeline(
        config_path='configs/exp/exp_spotlight_point.yaml',
        config_override={
            'output': {'run_id': 'test_spotlight', 'root_dir': 'results'},
        }
    )

    # Basic checks
    assert 'metrics' in results
    metrics = results['metrics']

    # Image should have nonzero dynamic range
    dr = metrics.get('dynamic_range_db', 0)
    assert dr > 10.0, f"Dynamic range {dr:.1f} dB too low"

    # Check output files exist
    assert os.path.exists(os.path.join(results['output_dir'], 'slc.npy'))
    assert os.path.exists(os.path.join(results['output_dir'], 'intensity.png'))

    # Check stage timings are recorded
    assert 'stage_timings' in metrics

    total = results.get('total_time_s', float('inf'))
    assert total < 60, f"Pipeline too slow: {total:.1f}s > 60s"

    print(f"  PASS: Spotlight pipeline, DR={dr:.1f} dB, "
          f"time={total:.2f}s")


def test_spotlight_vs_stripmap_comparison():
    """Compare spotlight and stripmap outputs on same scene."""
    # Spotlight mode
    results_spot = run_pipeline(
        config_path='configs/exp/exp_spotlight_point.yaml',
        config_override={
            'output': {'run_id': 'test_spot_compare', 'root_dir': 'results'},
        }
    )

    # Stripmap mode (same config but mode=stripmap)
    results_strip = run_pipeline(
        config_path='configs/exp/exp_spotlight_point.yaml',
        config_override={
            'output': {'run_id': 'test_strip_compare', 'root_dir': 'results'},
            'platform': {'mode': 'stripmap'},
        }
    )

    dr_spot = results_spot['metrics']['dynamic_range_db']
    dr_strip = results_strip['metrics']['dynamic_range_db']

    # Both should have reasonable dynamic range
    assert dr_spot > 10.0, f"Spotlight DR {dr_spot:.1f} dB too low"
    assert dr_strip > 10.0, f"Stripmap DR {dr_strip:.1f} dB too low"

    print(f"  PASS: Spotlight DR={dr_spot:.1f} dB, Stripmap DR={dr_strip:.1f} dB")


if __name__ == '__main__':
    test_spotlight_pipeline_runs()
    test_spotlight_vs_stripmap_comparison()
    print("All spotlight integration tests passed.")
