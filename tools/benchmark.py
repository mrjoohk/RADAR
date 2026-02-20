"""Benchmark harness for SAR pipeline.

Implements the M0-a benchmark protocol from project_next_ver2.md.
Supports micro, E2E, and large-scale benchmark configurations.

Usage:
    python -m tools.benchmark
    python -m tools.benchmark --config configs/bench/bench_micro.yaml
    python -m tools.benchmark --all
"""
import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sar_imaging.pipeline.e2e import run_pipeline
from sar_imaging.cuda.gpu_backend import is_gpu_available

# Standard benchmark configs
BENCH_CONFIGS = {
    'micro': 'configs/bench/bench_micro.yaml',
    'e2e': 'configs/bench/bench_e2e.yaml',
}


def get_hw_info() -> dict:
    """Collect hardware/software environment info."""
    info = {
        'numpy_version': np.__version__,
        'python_version': sys.version.split()[0],
        'gpu_available': is_gpu_available(),
    }
    if is_gpu_available():
        try:
            import cupy as cp
            info['cupy_version'] = cp.__version__
            props = cp.cuda.runtime.getDeviceProperties(0)
            name = props['name']
            if isinstance(name, bytes):
                name = name.decode()
            info['gpu_name'] = name
            info['gpu_vram_gb'] = round(props['totalGlobalMem'] / 1e9, 1)
            info['cuda_version'] = '.'.join(
                str(x) for x in cp.cuda.runtime.runtimeGetVersion())
        except Exception:
            pass
    return info


def get_gpu_peak_vram_mb() -> float:
    """Get peak GPU memory usage in MB."""
    if not is_gpu_available():
        return 0.0
    try:
        import cupy as cp
        pool = cp.get_default_memory_pool()
        return pool.total_bytes() / 1e6
    except Exception:
        return 0.0


def run_benchmark(config_path: str,
                  n_warmup: int = 1,
                  n_repeat: int = 5,
                  label: str = '') -> dict:
    """Run benchmark with warmup and repeated measurements.

    Args:
        config_path: Path to benchmark config YAML.
        n_warmup: Number of warmup runs (results discarded).
        n_repeat: Number of measured runs.
        label: Label for this benchmark.

    Returns:
        Report dict with per-stage statistics.
    """
    if not os.path.exists(config_path):
        print(f"Config not found: {config_path}")
        return {}

    print(f"\n{'='*60}")
    print(f"Benchmark: {label or config_path}")
    print(f"  Warmup: {n_warmup}, Repeat: {n_repeat}")
    print(f"{'='*60}")

    times = []

    for i in range(n_warmup + n_repeat):
        run_type = "warmup" if i < n_warmup else f"run {i - n_warmup + 1}/{n_repeat}"
        print(f"  [{run_type}] ", end='', flush=True)

        # Use unique run_id to avoid file conflicts
        override = {
            'output': {'run_id': f'_bench_tmp_{i}'},
            'visual': {'enable': False},
            'logging': {'level': 'WARNING'},
        }

        t0 = time.time()
        result = run_pipeline(config_path=config_path, config_override=override)
        t_total = time.time() - t0

        print(f"total={t_total:.3f}s "
              f"(scene={result.get('scene_time_s', 0):.3f}, "
              f"raw={result.get('raw_time_s', 0):.3f}, "
              f"bp={result.get('bp_time_s', 0):.3f})")

        if i >= n_warmup:
            times.append({
                'total': t_total,
                'scene': result.get('scene_time_s', 0),
                'raw': result.get('raw_time_s', 0),
                'bp': result.get('bp_time_s', 0),
            })

    # Compute statistics
    report = {'label': label, 'config': config_path, 'n_repeat': n_repeat}
    for stage in ['total', 'scene', 'raw', 'bp']:
        values = [t[stage] for t in times]
        report[stage] = {
            'median': float(np.median(values)),
            'p5': float(np.percentile(values, 5)),
            'p95': float(np.percentile(values, 95)),
            'max': float(np.max(values)),
            'values': values,
        }

    # Stability check
    median = report['total']['median']
    max_dev = max(abs(v - median) / median for v in report['total']['values']) \
        if median > 0 else 0
    report['stability_pct'] = float(max_dev * 100)

    print(f"\n  Results:")
    for stage in ['total', 'scene', 'raw', 'bp']:
        s = report[stage]
        print(f"    {stage:>6s}: median={s['median']:.4f}s  "
              f"p5={s['p5']:.4f}s  p95={s['p95']:.4f}s")
    print(f"  Stability: max deviation = {report['stability_pct']:.1f}%")

    return report


def run_all_benchmarks(n_warmup: int = 1, n_repeat: int = 5) -> dict:
    """Run all standard benchmarks."""
    hw_info = get_hw_info()
    print("Hardware/Software Environment:")
    for k, v in hw_info.items():
        print(f"  {k}: {v}")

    all_reports = {'hw_info': hw_info, 'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S')}

    for label, config_path in BENCH_CONFIGS.items():
        if os.path.exists(config_path):
            report = run_benchmark(config_path, n_warmup, n_repeat, label=label)
            all_reports[label] = report
        else:
            print(f"\nSkipping {label}: config not found at {config_path}")

    # Save results
    os.makedirs('docs/benchmarks', exist_ok=True)
    timestamp = time.strftime('%Y%m%d_%H%M%S')
    out_path = f'docs/benchmarks/bench_{timestamp}.json'
    with open(out_path, 'w') as f:
        json.dump(all_reports, f, indent=2, default=str)
    print(f"\nResults saved to: {out_path}")

    return all_reports


def main():
    parser = argparse.ArgumentParser(description='SAR Pipeline Benchmark')
    parser.add_argument('--config', type=str, default=None,
                        help='Path to specific benchmark config')
    parser.add_argument('--all', action='store_true',
                        help='Run all standard benchmarks')
    parser.add_argument('--warmup', type=int, default=1,
                        help='Number of warmup runs (default: 1)')
    parser.add_argument('--repeat', type=int, default=5,
                        help='Number of measured runs (default: 5)')
    args = parser.parse_args()

    if args.all or args.config is None:
        run_all_benchmarks(args.warmup, args.repeat)
    else:
        hw_info = get_hw_info()
        print("Hardware/Software Environment:")
        for k, v in hw_info.items():
            print(f"  {k}: {v}")
        report = run_benchmark(args.config, args.warmup, args.repeat)

        os.makedirs('docs/benchmarks', exist_ok=True)
        timestamp = time.strftime('%Y%m%d_%H%M%S')
        out_path = f'docs/benchmarks/bench_{timestamp}.json'
        with open(out_path, 'w') as f:
            json.dump({'hw_info': hw_info, 'report': report}, f, indent=2, default=str)
        print(f"\nResults saved to: {out_path}")


if __name__ == '__main__':
    main()
