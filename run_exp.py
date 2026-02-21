import time
ts = time.strftime('%y%m%d_%H%M%S')
run_id = f'exp_{ts}_full_3m_tiled_mosaic'
print(f'Run ID: {run_id}')

from sar_imaging.pipeline.e2e import run_pipeline
result = run_pipeline(
    config_path='configs/exp/exp_gangseo17_tiled_mosaic.yaml',
    config_override={
        'output': {'run_id': run_id, 'root_dir': 'results'},
    },
)

m = result['metrics']
print(f'=== Results: {run_id} ===')
print(f'DR = {m["dynamic_range_db"]:.2f} dB')
print(f'SNR = {m.get("snr_db", float("nan")):.2f} dB')
print(f'Total time = {result["total_time_s"]:.1f}s')
print(f'Image shape = {m.get("image_shape", "N/A")}')