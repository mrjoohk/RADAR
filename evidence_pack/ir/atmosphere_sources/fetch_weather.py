"""Hourly weather at 36N 127E from NASA POWER → irsim weather CSV (needs internet).

Usage: python fetch_weather.py [start end] > weather.csv        (UTC dates YYYYMMDD, default 20260604 20260614)

Source: NASA POWER hourly API v2 (MERRA-2 meteorology, CERES SYN1deg radiation), https://power.larc.nasa.gov
POWER hourly values are means over the hour that starts at the time stamp (checked: clear-sky irradiance
fits the solar elevation best with a +30 min shift), so each row is written at HH:30.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timedelta

URL = ("https://power.larc.nasa.gov/api/temporal/hourly/point?parameters=T2M,WS2M,ALLSKY_SFC_SW_DNI,"
       "ALLSKY_SFC_SW_DIFF,ALLSKY_SFC_LW_DWN,QV2M,PS,CLOUD_AMT&community=RE&longitude=127&latitude=36"
       "&start={}&end={}&format=JSON&time-standard=UTC")


def main():
    start, end = sys.argv[1:3] if len(sys.argv) > 2 else ("20260604", "20260614")
    doc = json.load(urllib.request.urlopen(URL.format(start, end), timeout=120))
    p = doc["properties"]["parameter"]
    out = ["time_utc,t_air_k,wind_mps,dni_wm2,dhi_wm2,dlw_wm2,q_gkg,p_kpa,cloud_pct"]
    for key in sorted(p["T2M"]):
        v = {k: p[k][key] for k in p}
        if any(x <= -990 for x in v.values()):
            raise SystemExit(f"missing value at {key}")
        t = datetime.strptime(key, "%Y%m%d%H") + timedelta(minutes=30)
        out.append(f"{t:%Y-%m-%dT%H:%M:%SZ},{v['T2M'] + 273.15:.2f},{v['WS2M']:.2f},{max(0.0, v['ALLSKY_SFC_SW_DNI']):.2f},"
                   f"{max(0.0, v['ALLSKY_SFC_SW_DIFF']):.2f},{v['ALLSKY_SFC_LW_DWN']:.2f},{v['QV2M']:.2f},{v['PS']:.2f},"
                   f"{v['CLOUD_AMT']:.1f}")
    sys.stdout.reconfigure(newline="\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
