"""Build the offline coordinate lookup and city boundary for the fictional city.

No real geocoder can find invented areas, so each area is placed at its
distance_to_centre_km from an arbitrary reference point, in a seeded random direction.
Run:  python scripts/build_coordinates.py
Writes data/area_coordinates.csv and data/city_boundary.json (same seed = same files).
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from validate_areas import haversine_km, point_in_polygon

ROOT = Path(__file__).resolve().parents[1]
SEED = 7
CENTRE = {"lat": 51.0000, "lon": 10.0000}  # arbitrary point; no real city is implied
MIN_GAP_KM = 0.3  # keep areas from landing on top of each other
EARTH_R = 6371.0088


def destination(lat, lon, bearing_deg, dist_km):
    """Point reached by travelling dist_km from (lat, lon) on a bearing (spherical earth)."""
    d, b = dist_km / EARTH_R, math.radians(bearing_deg)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(b))
    l2 = l1 + math.atan2(math.sin(b) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), math.degrees(l2)


def main() -> None:
    rng = np.random.default_rng(SEED)
    areas = pd.read_csv(ROOT / "data" / "areas.csv")

    # City boundary: an irregular 12-sided polygon, 14.5-17 km from the centre (all areas are <= 13.4 km out)
    polygon = []
    for k in range(12):
        lat, lon = destination(CENTRE["lat"], CENTRE["lon"], k * 30, rng.uniform(14.5, 17.0))
        polygon.append([round(lon, 5), round(lat, 5)])

    placed, rows = [], []
    for _, a in areas.iterrows():
        for _ in range(200):
            lat, lon = destination(CENTRE["lat"], CENTRE["lon"], rng.uniform(0, 360), a["distance_to_centre_km"])
            if all(haversine_km(lat, lon, p, q) >= MIN_GAP_KM for p, q in placed):
                break
        assert point_in_polygon(lon, lat, polygon), f"{a['area_id']} fell outside the boundary"
        placed.append((lat, lon))
        rows.append({"area_id": a["area_id"], "latitude": round(lat, 5), "longitude": round(lon, 5),
                     "source": "synthetic offline lookup"})

    pd.DataFrame(rows).to_csv(ROOT / "data" / "area_coordinates.csv", index=False)
    (ROOT / "data" / "city_boundary.json").write_text(
        json.dumps({"name": "Fictional city (synthetic)", "centre": CENTRE, "polygon": polygon}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(rows)} coordinates to data/area_coordinates.csv and the boundary to data/city_boundary.json")


if __name__ == "__main__":
    main()
