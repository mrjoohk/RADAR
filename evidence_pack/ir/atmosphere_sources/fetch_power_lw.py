"""Hourly all-sky and clear-sky long-wave (and short-wave) at 36N 127E from NASA POWER → CSV (needs internet).

Usage: python fetch_power_lw.py [start end] > power_lw.csv     (UTC dates YYYYMMDD, default 20260604 20260614)

Source: NASA POWER hourly API v2 (CERES SYN1deg radiation), https://power.larc.nasa.gov. ALLSKY_SFC_LW_DWN is
the column irsim's weather CSV takes as dlw_wm2 (fetch_weather.py); CLRSKY_SFC_LW_DWN is the same product's
clear-sky value. Rows at HH:30 as in fetch_weather.py (POWER values are means over the hour from the stamp).
"""
from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timedelta

URL = ("https://power.larc.nasa.gov/api/temporal/hourly/point?parameters=ALLSKY_SFC_LW_DWN,CLRSKY_SFC_LW_DWN,"
       "ALLSKY_SFC_SW_DWN,CLRSKY_SFC_SW_DWN&community=RE&longitude=127&latitude=36"
       "&start={}&end={}&format=JSON&time-standard=UTC")
COLS = (("ALLSKY_SFC_LW_DWN", "allsky_lw_wm2"), ("CLRSKY_SFC_LW_DWN", "clrsky_lw_wm2"),
        ("ALLSKY_SFC_SW_DWN", "allsky_sw_wm2"), ("CLRSKY_SFC_SW_DWN", "clrsky_sw_wm2"))


def main():
    start, end = sys.argv[1:3] if len(sys.argv) > 2 else ("20260604", "20260614")
    p = json.load(urllib.request.urlopen(URL.format(start, end), timeout=120))["properties"]["parameter"]
    out = ["time_utc," + ",".join(c for _, c in COLS)]
    for key in sorted(p["ALLSKY_SFC_LW_DWN"]):
        v = [p[k][key] for k, _ in COLS]
        if any(x <= -990 for x in v):
            raise SystemExit(f"missing value at {key}")
        t = datetime.strptime(key, "%Y%m%d%H") + timedelta(minutes=30)
        out.append(f"{t:%Y-%m-%dT%H:%M:%SZ}," + ",".join(f"{max(0.0, x):.2f}" for x in v))
    sys.stdout.reconfigure(newline="\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
