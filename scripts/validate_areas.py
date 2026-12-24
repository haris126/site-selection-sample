"""Validate the area table. Fails with a readable message instead of passing bad data on.

Run:  python scripts/validate_areas.py                  checks data/areas_clean.csv (incl. coordinates)
      python scripts/validate_areas.py --raw FILE       checks a raw table (missing values allowed)
Exit code 0 = valid, 1 = problems found (listed one per line).
"""
import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_COLUMNS = [
    "area_id", "area_name", "zone_type", "distance_to_centre_km", "area_km2", "population",
    "households", "income_band", "foot_traffic_proxy", "rent_per_sqm_eur",
    "competitor_branches", "demand_signal",
]
NUMERIC_COLUMNS_FOR_CLEANING = ["distance_to_centre_km", "area_km2", "population", "households", "income_band",
                               "foot_traffic_proxy", "rent_per_sqm_eur", "competitor_branches", "demand_signal"]
ZONES = {"city_centre", "inner_residential", "suburban", "outer_edge", "mixed_industrial"}

# Hard limits: values outside these cannot be real. column: (min, max, must_be_whole_number)
RANGES = {
    "distance_to_centre_km": (0, 30, False),
    "area_km2": (0.01, 100, False),
    "population": (1, 200_000, True),
    "households": (1, 100_000, True),
    "income_band": (1, 5, True),
    "foot_traffic_proxy": (0, 200_000, True),
    "rent_per_sqm_eur": (1, 500, False),
    "competitor_branches": (0, 50, True),
    "demand_signal": (0, 100, False),
}
MAX_DISTANCE_MISMATCH_KM = 1.0  # coordinates must agree with distance_to_centre_km


class ValidationError(Exception):
    """Raised with a readable, multi-line message listing every problem found."""


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def point_in_polygon(lon: float, lat: float, polygon) -> bool:
    """Ray casting. polygon is a list of [lon, lat] vertices."""
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def load_boundary(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValidationError(f"City boundary file not found: {path}. Run scripts/build_coordinates.py first.")


def _who(df: pd.DataFrame, idx) -> str:
    value = df.at[idx, "area_id"] if "area_id" in df.columns else None
    return f"area {value}" if pd.notna(value) else f"data row {list(df.index).index(idx) + 1} (no area_id)"


def _examples(df: pd.DataFrame, bad: pd.Series, col: str, limit: int = 5) -> str:
    parts = [f"{_who(df, i)}={df.at[i, col]}" for i in list(df.index[bad])[:limit]]
    more = bad.sum() - len(parts)
    return ", ".join(parts) + (f" and {more} more" if more > 0 else "")


def check_columns(df: pd.DataFrame) -> list:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        return [f"Missing required column(s): {', '.join(missing)}. Columns found: {', '.join(df.columns)}"]
    return []


def check_values(df: pd.DataFrame, complete: bool) -> list:
    """Ranges, allowed categories, duplicates. complete=True also rejects empty cells."""
    problems = []
    if complete:
        for col in REQUIRED_COLUMNS:
            empty = df[col].isna()
            if empty.any():
                problems.append(f"{col}: {empty.sum()} empty value(s) ({_examples(df, empty, col)})")

    bad_zone = df["zone_type"].notna() & ~df["zone_type"].isin(ZONES)
    if bad_zone.any():
        problems.append(f"zone_type: unknown value(s) ({_examples(df, bad_zone, 'zone_type')}). Allowed: {', '.join(sorted(ZONES))}")

    for col, (lo, hi, whole) in RANGES.items():
        values = pd.to_numeric(df[col], errors="coerce")
        text = df[col].notna() & values.isna()
        if text.any():
            problems.append(f"{col}: non-numeric value(s) ({_examples(df, text, col)})")
        out = values.notna() & ((values < lo) | (values > hi))
        if out.any():
            problems.append(f"{col}: {out.sum()} value(s) outside {lo} to {hi} ({_examples(df, out, col)})")
        if whole:
            frac = values.notna() & (values != values.round())
            if frac.any():
                problems.append(f"{col}: must be a whole number ({_examples(df, frac, col)})")

    pop = pd.to_numeric(df["population"], errors="coerce")
    hh = pd.to_numeric(df["households"], errors="coerce")
    too_many = pop.notna() & hh.notna() & (hh > pop)
    if too_many.any():
        problems.append(f"households exceed population in {too_many.sum()} area(s) ({_examples(df, too_many, 'households')})")

    dup_id = df["area_id"].notna() & df["area_id"].duplicated(keep=False)
    if dup_id.any():
        problems.append(f"area_id: duplicated id(s) with different values ({_examples(df, dup_id, 'area_id')})")
    names = df["area_name"].astype("string").str.strip().str.casefold()
    dup_name = names.notna() & names.duplicated(keep=False)
    if dup_name.any():
        problems.append(f"area_name: duplicated name(s) ({_examples(df, dup_name, 'area_name')})")
    return problems


def check_coordinates(df: pd.DataFrame, boundary: dict) -> list:
    if not {"latitude", "longitude"} <= set(df.columns):
        return ["Missing latitude/longitude columns: every area needs coordinates."]
    problems = []
    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")
    empty = lat.isna() | lon.isna()
    if empty.any():
        problems.append(f"coordinates: missing or non-numeric for {_examples(df, empty, 'area_id')}")
    bad_range = ~empty & ~(lat.between(-90, 90) & lon.between(-180, 180))
    if bad_range.any():
        problems.append(f"coordinates: latitude must be -90..90 and longitude -180..180 ({_examples(df, bad_range, 'area_id')})")

    centre = boundary["centre"]
    outside, far = pd.Series(False, index=df.index), pd.Series(False, index=df.index)
    for i in df.index[~empty & ~bad_range]:
        if not point_in_polygon(lon[i], lat[i], boundary["polygon"]):
            outside[i] = True
        gap = abs(haversine_km(centre["lat"], centre["lon"], lat[i], lon[i]) - float(df.at[i, "distance_to_centre_km"]))
        if gap > MAX_DISTANCE_MISMATCH_KM:
            far[i] = True
    if outside.any():
        problems.append(f"coordinates: outside the city boundary for {_examples(df, outside, 'area_id')}")
    if far.any():
        problems.append(f"coordinates: more than {MAX_DISTANCE_MISMATCH_KM} km away from where distance_to_centre_km says ({_examples(df, far, 'area_id')})")
    return problems


def validate(df: pd.DataFrame, complete: bool = True, boundary: dict = None) -> None:
    """Raise ValidationError listing every problem. boundary given => coordinates are checked too."""
    problems = check_columns(df)
    if not problems:  # later checks need the columns to exist
        problems = check_values(df, complete)
        if boundary is not None:
            problems += check_coordinates(df, boundary)
    if problems:
        raise ValidationError(f"Validation failed with {len(problems)} problem(s):\n" + "\n".join(f"  - {p}" for p in problems))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", nargs="?", default=str(ROOT / "data" / "areas_clean.csv"))
    parser.add_argument("--raw", action="store_true", help="raw table: allow empty cells, skip coordinates")
    parser.add_argument("--boundary", default=str(ROOT / "data" / "city_boundary.json"))
    args = parser.parse_args()
    try:
        df = pd.read_csv(args.path)
        validate(df, complete=not args.raw, boundary=None if args.raw else load_boundary(args.boundary))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.path}", file=sys.stderr)
        sys.exit(1)
    except ValidationError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        sys.exit(1)
    print(f"OK: {len(df)} rows passed all checks ({args.path})")


if __name__ == "__main__":
    main()
