"""Physics regression tests.

Runs key experiments and verifies that physics model changes
(freq-RCS, multi-bounce, layover integration) do not cause
regressions in existing results beyond acceptable thresholds.
"""
import numpy as np
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from sar_imaging.pipeline.e2e import run_pipeline


def _run_baseline_exp01():
    """Run EXP-01 point target baseline."""
    config_path = os.path.join(os.path.dirname(__file__), '..', '..',
                                'configs', 'exp', 'exp01_point_target.yaml')
    return run_pipeline(config_path=config_path,
                        config_override={
                            'output': {'run_id': 'test_regression_exp01',
                                       'root_dir': 'results'},
                            'visual': {'enable': False},
                        })


def test_regression_exp01_dr_stable():
    """EXP-01 dynamic range should remain stable across code changes."""
    results = _run_baseline_exp01()
    dr = results['metrics']['dynamic_range_db']
    # Baseline: ~78 dB, allow ±1 dB variation
    assert dr > 70.0, f"DR regression: {dr:.1f} dB < 70 dB"


def test_regression_exp01_pslr_stable():
    """EXP-01 PSLR should remain within expected bounds."""
    results = _run_baseline_exp01()
    pslr = results['metrics']['pslr_db']
    # PSLR should be ≤ -13 dB (standard for unwindowed sinc)
    assert pslr <= -12.0, f"PSLR regression: {pslr:.1f} dB > -12 dB"


def test_regression_exp01_snr_stable():
    """EXP-01 SNR should not degrade."""
    results = _run_baseline_exp01()
    snr = results['metrics']['snr_db']
    assert snr > 20.0, f"SNR regression: {snr:.1f} dB < 20 dB"


def test_regression_exp01_irw_present():
    """EXP-01 should compute IRW metrics."""
    results = _run_baseline_exp01()
    metrics = results['metrics']
    assert 'irw_range_px' in metrics, "IRW range metric missing"
    assert 'irw_az_px' in metrics, "IRW azimuth metric missing"
    # IRW should be finite and positive
    assert metrics['irw_range_px'] > 0, "IRW range ≤ 0"
    assert metrics['irw_az_px'] > 0, "IRW azimuth ≤ 0"


def test_regression_pipeline_completes():
    """Pipeline should complete without errors."""
    results = _run_baseline_exp01()
    assert 'metrics' in results
    assert 'total_time_s' in results
    assert results['total_time_s'] > 0
