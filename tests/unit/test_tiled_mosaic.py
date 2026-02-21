"""Tests for tiled mosaic stripmap processing.

Tests the tile layout, auto-PRF, blend weights, and end-to-end tiled mosaic pipeline.
"""
import numpy as np
import pytest

from sar_imaging.pipeline.e2e import (
    _compute_tile_auto_prf,
    _compute_tile_layout,
    _compute_mosaic_blend_weight_1d,
    _run_tiled_mosaic_pipeline,
    run_pipeline,
)
from sar_imaging.data_contracts import BPGrid, Scatterers, RadarMeta


# --- Test auto PRF ---

class TestAutoTilePRF:
    def test_auto_prf_satisfies_nyquist(self):
        """PRF must satisfy Doppler Nyquist for given tile width."""
        tile_width = 800.0
        velocity = 100.0
        wavelength = 0.031  # X-band
        slant_range = 7071.0  # 5000m alt, 45 deg look
        margin = 1.5

        prf = _compute_tile_auto_prf(tile_width, velocity, wavelength,
                                      slant_range, margin)

        # Max Doppler from tile edge: f_D = 2*v*offset / (lambda*R)
        max_doppler = 2 * velocity * (tile_width / 2) / (wavelength * slant_range)
        # PRF must be > 2 * max_doppler (Nyquist)
        assert prf > 2 * max_doppler, \
            f"PRF {prf:.0f} does not satisfy Nyquist (need > {2*max_doppler:.0f})"

    def test_auto_prf_scales_with_tile_width(self):
        """Larger tile width requires higher PRF."""
        v, lam, R, m = 100.0, 0.031, 7071.0, 1.5
        prf_small = _compute_tile_auto_prf(400.0, v, lam, R, m)
        prf_large = _compute_tile_auto_prf(1200.0, v, lam, R, m)
        assert prf_large > prf_small

    def test_auto_prf_reasonable_range(self):
        """PRF should be in a reasonable range for typical parameters."""
        prf = _compute_tile_auto_prf(800.0, 100.0, 0.031, 7071.0, 1.5)
        assert 500 < prf < 10000, f"PRF {prf:.0f} outside reasonable range"


# --- Test tile layout ---

class TestTileLayout:
    def test_tile_layout_basic(self):
        """Basic tile layout covers the full scene."""
        y_axis = np.arange(0, 5000, 3.0)  # 5km scene, 3m spacing
        tiles = _compute_tile_layout(y_axis, tile_width_m=800.0,
                                      overlap_m=100.0)

        # Check tiles cover full scene
        assert tiles[0]['bp_idx_start'] == 0
        assert tiles[-1]['bp_idx_end'] == len(y_axis)

        # Check we have multiple tiles
        assert len(tiles) >= 5

        # Check overlaps exist for interior tiles
        for t in tiles[1:]:
            assert t['overlap_prev_px'] > 0
        for t in tiles[:-1]:
            assert t['overlap_next_px'] > 0

    def test_tile_layout_single_tile(self):
        """Small scene that fits in one tile."""
        y_axis = np.arange(0, 500, 3.0)
        tiles = _compute_tile_layout(y_axis, tile_width_m=800.0,
                                      overlap_m=100.0)
        assert len(tiles) == 1
        assert tiles[0]['bp_idx_start'] == 0
        assert tiles[0]['bp_idx_end'] == len(y_axis)
        assert tiles[0]['overlap_prev_px'] == 0
        assert tiles[0]['overlap_next_px'] == 0

    def test_tile_layout_no_gaps(self):
        """Adjacent tiles must not have gaps in BP index coverage."""
        y_axis = np.arange(0, 3000, 3.0)
        tiles = _compute_tile_layout(y_axis, tile_width_m=800.0,
                                      overlap_m=100.0)

        for i in range(len(tiles) - 1):
            # Next tile must start before current tile ends (overlap)
            assert tiles[i + 1]['bp_idx_start'] < tiles[i]['bp_idx_end'], \
                f"Gap between tile {i} and {i+1}"

    def test_tile_layout_scatterer_margin(self):
        """Scatterer bounds should be wider than BP bounds."""
        y_axis = np.arange(0, 3000, 3.0)
        margin = 50.0
        tiles = _compute_tile_layout(y_axis, tile_width_m=800.0,
                                      overlap_m=100.0,
                                      scatterer_margin_m=margin)

        for t in tiles:
            assert t['scat_y_min'] < t['y_min']
            assert t['scat_y_max'] > t['y_max']


# --- Test blend weights ---

class TestBlendWeights:
    def test_blend_weight_sums_to_one(self):
        """Adjacent tile weights should sum to approximately 1.0 in overlap."""
        ny = 267  # ~800m / 3m
        overlap = 34  # ~100m / 3m

        # First tile (no prev overlap, has next overlap)
        w1 = _compute_mosaic_blend_weight_1d(ny, overlap_prev=0,
                                              overlap_next=overlap)
        # Second tile (has prev overlap, has next overlap)
        w2 = _compute_mosaic_blend_weight_1d(ny, overlap_prev=overlap,
                                              overlap_next=overlap)

        # In the overlap zone between tile 1 and tile 2:
        # w1's tail + w2's head should sum to ~1.0
        sum_overlap = w1[-overlap:] + w2[:overlap]
        np.testing.assert_allclose(sum_overlap, 1.0, atol=0.02)

    def test_blend_weight_center_is_one(self):
        """Center of tile (away from overlap) should have weight 1.0."""
        ny = 267
        overlap = 34
        w = _compute_mosaic_blend_weight_1d(ny, overlap_prev=overlap,
                                             overlap_next=overlap)
        center = ny // 2
        assert w[center] == 1.0

    def test_blend_weight_no_overlap(self):
        """No overlap means all weights are 1.0."""
        w = _compute_mosaic_blend_weight_1d(100, overlap_prev=0,
                                             overlap_next=0)
        np.testing.assert_array_equal(w, 1.0)

    def test_blend_weight_hann(self):
        """Hann blend method should produce smooth ramps."""
        ny = 100
        overlap = 20
        w = _compute_mosaic_blend_weight_1d(ny, overlap_prev=overlap,
                                             overlap_next=overlap,
                                             method='hann')
        # Start should be near 0
        assert w[0] < 0.1
        # End should be near 0
        assert w[-1] < 0.1
        # Center should be 1
        assert w[ny // 2] == 1.0


# --- Test single-tile equivalence ---

class TestSingleTileEquivalence:
    """When the scene fits in one tile, tiled mosaic should produce
    a similar result to standard single-pass processing."""

    def test_single_tile_point_target(self):
        """Point target with single tile should have reasonable DR."""
        result = run_pipeline(config_override={
            'scene': {
                'synthetic': {'type': 'flat', 'size': [64, 64], 'spacing_m': 1.0},
                'point_targets': [{'x': 0, 'y': 0, 'z': 0, 'rcs': 100.0}],
            },
            'radar': {
                'fc_hz': 9.65e9,
                'bandwidth_hz': 300e6,
                'prf_hz': 500.0,
                'tp_s': 10e-6,
            },
            'platform': {
                'altitude_m': 5000.0,
                'velocity_m_s': 100.0,
                'look_angle_deg': 45.0,
                'num_pulses': 256,
                'stripmap': {
                    'enable_beam_gain': False,
                    'tile_mosaic': {
                        'enable': True,
                        'tile_width_m': 200.0,  # larger than scene
                        'overlap_m': 10.0,
                        'aperture_time_s': 0.5,
                        'auto_prf': True,
                        'prf_nyquist_margin': 1.5,
                    },
                },
            },
            'scatter': {'model': 'centroid', 'enable_shadow': False,
                        'enable_layover': False, 'enable_power_norm': False},
            'visual': {'enable': False},
            'output': {'run_id': 'test_tiled_single', 'root_dir': '/tmp/sar_test_tiled'},
        })

        dr = result['metrics']['dynamic_range_db']
        assert dr > 20.0, f"DR={dr:.1f} dB too low for point target"


# --- Test multi-tile point target ---

class TestMultiTilePointTarget:
    """Point target PSF quality should be maintained across tiles."""

    def test_multi_tile_point_target(self):
        """Two tiles, point target in overlap zone."""
        result = run_pipeline(config_override={
            'scene': {
                'synthetic': {'type': 'flat', 'size': [64, 128], 'spacing_m': 1.0},
                'point_targets': [{'x': 0, 'y': 0, 'z': 0, 'rcs': 100.0}],
            },
            'radar': {
                'fc_hz': 9.65e9,
                'bandwidth_hz': 300e6,
                'prf_hz': 500.0,
                'tp_s': 10e-6,
            },
            'platform': {
                'altitude_m': 5000.0,
                'velocity_m_s': 100.0,
                'look_angle_deg': 45.0,
                'num_pulses': 256,
                'stripmap': {
                    'enable_beam_gain': False,
                    'tile_mosaic': {
                        'enable': True,
                        'tile_width_m': 80.0,
                        'overlap_m': 20.0,
                        'aperture_time_s': 0.3,
                        'auto_prf': True,
                        'prf_nyquist_margin': 1.5,
                    },
                },
            },
            'scatter': {'model': 'centroid', 'enable_shadow': False,
                        'enable_layover': False, 'enable_power_norm': False},
            'visual': {'enable': False},
            'output': {'run_id': 'test_tiled_multi', 'root_dir': '/tmp/sar_test_tiled'},
        })

        dr = result['metrics']['dynamic_range_db']
        assert dr > 15.0, f"DR={dr:.1f} dB too low for multi-tile point target"


# --- Test pipeline integration ---

class TestTiledMosaicPipelineE2E:
    """Integration test: run_pipeline dispatches to tiled mosaic."""

    def test_tiled_mosaic_dispatches(self):
        """Tiled mosaic should produce valid image when enabled."""
        result = run_pipeline(config_override={
            'scene': {
                'synthetic': {'type': 'box', 'size': [64, 64], 'spacing_m': 1.0,
                              'box_height_m': 20.0, 'box_width_m': 20.0},
            },
            'radar': {
                'fc_hz': 9.65e9,
                'bandwidth_hz': 300e6,
                'prf_hz': 500.0,
                'tp_s': 10e-6,
            },
            'platform': {
                'altitude_m': 5000.0,
                'velocity_m_s': 100.0,
                'look_angle_deg': 45.0,
                'num_pulses': 256,
                'stripmap': {
                    'enable_beam_gain': False,
                    'tile_mosaic': {
                        'enable': True,
                        'tile_width_m': 200.0,
                        'overlap_m': 20.0,
                        'aperture_time_s': 0.5,
                        'auto_prf': True,
                    },
                },
            },
            'scatter': {'model': 'facet_brdf', 'enable_shadow': True,
                        'enable_layover': True, 'enable_power_norm': True},
            'visual': {'enable': False},
            'output': {'run_id': 'test_tiled_e2e', 'root_dir': '/tmp/sar_test_tiled'},
        })

        assert 'metrics' in result
        dr = result['metrics']['dynamic_range_db']
        assert dr > 10.0, f"DR={dr:.1f} dB too low for tiled mosaic e2e"
