"""UF-10-10 evaluate_products — integrity check, measurements, predictions and metrics.json.

Uses only product files and metadata.json; no import of irsim chain modules. Tolerances follow
rd/ir/assumptions_and_constraints.md Accuracy (A16 proposals).
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable

import numpy as np

from radarsim.products.metadata import sha256_file

from ..constants import C_LIGHT, H_PLANCK, K_BOLTZMANN, T_SUN_K
from ..errors import EvaluationError
from .metrics import brightness_reference, measure_edge_mtf, measure_netd, mtf_reference, planck_band_reference
from .references import measure_point_centroids
from .solar_reference import evaluate_solar

TOLERANCES = {"brightness_k": 0.01, "netd_rel": 0.05, "mtf_abs": 0.02, "geometry_px": 0.1, "solar_deg": 0.02}
REQUEST_KEYS = ("brightness", "geometry", "netd", "mtf_edge", "solar")


# ------------------------------------------------------------------ bundle access
class Bundle:
    """Read-only view of an irsim product directory with sha256 verification."""

    def __init__(self, path: str | Path, metric: str) -> None:
        self.dir = Path(path)
        try:
            self.meta = json.loads((self.dir / "metadata.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise EvaluationError(metric, "product_integrity", f"{self.dir}: metadata.json unreadable ({exc})") from exc
        self.metric = metric
        self.entries = {a["name"]: a for a in self.meta["arrays"]}

    def verify(self) -> None:
        h5 = None
        for name, a in self.entries.items():
            path = self.dir / a["file"]
            if not path.is_file():
                raise EvaluationError(self.metric, "product_integrity", f"missing {path.name}")
            if "dataset" in a:
                import h5py
                if h5 is None:
                    h5 = h5py.File(path, "r")
                got = hashlib.sha256(np.ascontiguousarray(h5[a["dataset"]][()]).tobytes()).hexdigest()
            else:
                got = sha256_file(path)
            if got != a["sha256"]:
                raise EvaluationError(self.metric, "product_integrity", f"sha256 mismatch for {name}")
        if h5 is not None:
            h5.close()

    def array(self, name: str) -> np.ndarray:
        a = self.entries.get(name)
        if a is None:
            raise EvaluationError(self.metric, "product_integrity", f"array {name!r} not in the bundle")
        if "dataset" in a:
            import h5py
            with h5py.File(self.dir / a["file"], "r") as f:
                return f[a["dataset"]][()]
        return np.load(self.dir / a["file"])


# ------------------------------------------------------------------ independent response model
def _table_fn(tab) -> Callable[[float], float]:
    lam, val = np.asarray(tab["lambda_m"]), np.asarray(tab["value"])
    return lambda x: float(np.interp(x, lam, val))


def detector_response(sensor: dict) -> Callable[[float], float]:
    """R(λ)·D(λ) from metadata: relative response × (η·λ/(hc) for photon, α for bolometer)."""
    resp = sensor.get("spectral_response")
    if resp is not None:
        peak = max(resp["value"])
        r_fn = (lambda f: (lambda x: f(x) / peak))(_table_fn(resp))
    else:
        r_fn = lambda x: 1.0  # noqa: E731
    det = sensor["detector_response"]
    d_fn = _table_fn(det["table"]) if det.get("table") is not None else (lambda x, v=det["scalar"]: v)
    if sensor["kind"] == "photon":
        return lambda x: r_fn(x) * d_fn(x) * x / (H_PLANCK * C_LIGHT)
    return lambda x: r_fn(x) * d_fn(x)


def signal_to_band_radiance(signal: np.ndarray, meta: dict) -> np.ndarray:
    """signal_ideal → detector-weighted band radiance at the aperture (τ_o, F/#, FF, pitch, t_int)."""
    s = meta["sensor"]
    g = math.pi * s["tau"] / (1.0 + 4.0 * s["f_number"] ** 2)
    area = s["fill_factor"] * s["pitch_m"] ** 2
    sig = np.asarray(signal, dtype=np.float64)
    if s["kind"] == "photon":
        irr = sig / (area * s["t_int_s"])
    else:
        ref = s["bolometer_ref"]
        p = (sig - 2.0 ** (s["adc_bits"] - 1)) / ref["r_dn_per_w"] + ref["p_ref_w"]
        irr = p / area
    return irr / g


def _roi_ok(roi, shape) -> str | None:
    r0, r1, c0, c1 = roi
    if not (0 <= r0 < r1 <= shape[0] and 0 <= c0 < c1 <= shape[1]):
        return f"ROI {tuple(roi)} outside the image {tuple(shape)}"
    return None


# ------------------------------------------------------------------ items
def _brightness(req: dict) -> dict:
    b = Bundle(req["bundle"], "brightness")
    b.verify()
    sig = b.array("signal_ideal")[req.get("frame", 0)]
    why = _roi_ok(req["roi"], sig.shape)
    if why:
        return {"skipped": why}
    r0, r1, c0, c1 = req["roi"]
    s = b.meta["sensor"]
    if s.get("optics_emission") and s["tau"] < 1.0:
        return {"skipped": "optics emission on: aperture radiance not separable from signal_ideal"}
    if s.get("cos4"):
        return {"skipped": "cos4 on: off-axis falloff not removed"}
    lb = signal_to_band_radiance(sig[r0:r1, c0:c1], b.meta)
    resp = detector_response(s)
    lo, hi = s["lambda_min_m"], s["lambda_max_m"]
    t_lo = brightness_reference(lo, hi, resp, float(lb.min()))
    t_hi = brightness_reference(lo, hi, resp, float(lb.max()))
    t_mean = brightness_reference(lo, hi, resp, float(lb.mean()))
    exp = float(req["expected_k"])
    worst = max(abs(t_lo - exp), abs(t_hi - exp))
    return {"predicted": exp, "measured": t_mean, "measured_min": t_lo, "measured_max": t_hi,
            "tolerance": TOLERANCES["brightness_k"], "pass": worst <= TOLERANCES["brightness_k"]}


def _geometry(req: dict) -> dict:
    b = Bundle(req["bundle"], "geometry")
    b.verify()
    k = req.get("frame", 0)
    img = b.array(req.get("array", "signal_ideal"))[k].astype(np.float64)
    res = measure_point_centroids(img, req["points_enu"], b.meta["frames"][k], b.meta["projection"],
                                  req.get("roi_half_px", 5), req.get("background"))
    if res["max_err_px"] is None:
        return {"skipped": "no measurable point", "points_skipped": res["skipped"]}
    return {"predicted": 0.0, "measured": res["max_err_px"], "per_point_px": res["err_px"],
            "points_skipped": res["skipped"], "tolerance": TOLERANCES["geometry_px"],
            "pass": res["max_err_px"] <= TOLERANCES["geometry_px"]}


def _netd(req: dict) -> dict:
    hot, cold = Bundle(req["hot"], "netd"), Bundle(req["cold"], "netd")
    hot.verify()
    cold.verify()
    s = cold.meta["sensor"]
    dh, dc = hot.array("dn"), cold.array("dn")
    why = _roi_ok(req["roi"], dc.shape[1:])
    if why:
        return {"skipped": why}
    dt = float(req.get("delta_t_k", 1.0))
    excl = (cold.array("dead") > 0) | (cold.array("saturated").any(axis=0) > 0) | (hot.array("saturated").any(axis=0) > 0)
    if s["kind"] == "photon":
        q = s["well_e"] / (2 ** s["adc_bits"] - 1)
        r0, r1, c0, c1 = req["roi"]
        ih, ic = hot.array("signal_ideal")[0][r0:r1, c0:c1], cold.array("signal_ideal")[0][r0:r1, c0:c1]
        n_sig, dndt = float(ic.mean()), float((ih - ic).mean()) / dt
        pred = math.sqrt(n_sig + s["dark_current_eps"] * s["t_int_s"] + s["read_noise_e"] ** 2 + q * q / 12) / dndt
        to_sig = lambda d: d * q  # noqa: E731
    else:
        pred = s["netd_k"]
        to_sig = lambda d: d  # noqa: E731
    r = measure_netd(dh, dc, req["roi"], dt, to_sig, pred, exclude=excl)
    if "skipped" in r:
        return r
    return {"predicted": pred, "measured": r["netd_k"], "rel_err": r["rel_err"], "tolerance": TOLERANCES["netd_rel"],
            "n_pixels": r["n_pixels"], "pass": abs(r["rel_err"]) <= TOLERANCES["netd_rel"]}


def _planck_vec(lam: np.ndarray, t: float) -> np.ndarray:
    x = H_PLANCK * C_LIGHT / (lam * K_BOLTZMANN * t)
    return np.where(x > 700, 0.0, 2 * H_PLANCK * C_LIGHT ** 2 / lam ** 5 / np.expm1(np.minimum(x, 700)))


def _mtf_edge(req: dict) -> dict:
    b = Bundle(req["bundle"], "mtf_edge")
    b.verify()
    img = b.array(req.get("array", "signal_ideal"))[req.get("frame", 0)].astype(np.float64)
    why = _roi_ok(req["roi"], img.shape)
    if why:
        return {"skipped": why}
    r0, r1, c0, c1 = req["roi"]
    res = measure_edge_mtf(img[r0:r1, c0:c1], req.get("angle_hint_deg", 5.0))
    if "skipped" in res:
        return res
    s = b.meta["sensor"]
    lam = np.linspace(s["lambda_min_m"], s["lambda_max_m"], s["n_lambda"])
    resp = detector_response(s)
    t_w = T_SUN_K if s["band"] == "SW" else s["weight_t_ref_k"]
    weight = _planck_vec(lam, t_w) * np.array([resp(x) for x in lam])
    params = {k: s["mtf"][k] for k in ("f_number", "focal_m", "aberration_sigma_m", "jitter_rad", "pitch_m",
                                       "fill_factor")}
    ref = mtf_reference({**params, "lam_m": lam, "weight": weight}, res["nu"], math.radians(res["angle_deg"]))
    k = res["nu"] <= 0.5
    dev = float(np.max(np.abs(res["mtf"][k] - ref[k])))
    return {"nu_cyc_per_px": res["nu"], "measured": res["mtf"], "predicted": ref, "max_abs_dev": dev,
            "tolerance": TOLERANCES["mtf_abs"], "pass": dev <= TOLERANCES["mtf_abs"]}


def _solar(req: dict) -> dict:
    res = evaluate_solar(req["sun_fn"], **{k: v for k, v in req.items() if k in ("cases", "solstices")})
    judged = [r for r in res if r["pass"] is not None]
    return {"cases": res, "tolerance": TOLERANCES["solar_deg"], "pass": all(r["pass"] for r in judged)}


_ITEMS = {"brightness": _brightness, "geometry": _geometry, "netd": _netd, "mtf_edge": _mtf_edge, "solar": _solar}


def _jsonable(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, np.ndarray):
        return _jsonable(o.tolist())
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return f if math.isfinite(f) else None
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def evaluate_products(request: dict, out_path: str | Path) -> dict:
    """Measure, predict and judge the requested items, then write metrics.json (UF-10-10)."""
    unknown = [k for k in request if k not in REQUEST_KEYS]
    if unknown:
        raise EvaluationError(unknown[0], "bad_request", f"unknown request key {unknown[0]!r}")
    metrics = {name: _ITEMS[name](req) for name, req in request.items()}
    judged = [m["pass"] for m in metrics.values() if "pass" in m]
    doc = {"items": metrics, "tolerances": TOLERANCES, "all_pass": all(judged) if judged else None}
    out = Path(out_path)
    out.write_text(json.dumps(_jsonable(doc), indent=1), encoding="utf-8")
    return doc
