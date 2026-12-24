"""Turn the raw area table into a trusted analysis table.

Run:  python scripts/clean_areas.py
Reads  data/areas.csv (never modified), data/area_coordinates.csv, data/city_boundary.json
Writes data/areas_clean.csv and data/cleaning_log.csv
Stops with 'ERROR: ...' (exit code 1) if the data cannot be trusted. Rules: README.md
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from validate_areas import (NUMERIC_COLUMNS_FOR_CLEANING, REQUIRED_COLUMNS, ValidationError,
                            check_columns, load_boundary, validate)

ROOT = Path(__file__).resolve().parents[1]
MAX_DROP_SHARE = 0.10  # stop if more than 10% of rows would be dropped

# Missing in these -> the row cannot be used, so it is dropped (and logged)
DROP_IF_MISSING = ["area_id", "area_name", "zone_type", "distance_to_centre_km", "area_km2", "population", "households"]
# Missing in these -> filled with the median of the same zone_type (overall median if the zone has none)
FILL_IF_MISSING = ["income_band", "foot_traffic_proxy", "rent_per_sqm_eur", "competitor_branches", "demand_signal"]
WHOLE_NUMBER = {"income_band", "foot_traffic_proxy", "competitor_branches", "population", "households"}


def normalise_text(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ["area_id", "area_name", "zone_type"]:
        s = df[col].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
        s = s.mask(s == "")  # blank -> missing
        if col == "area_id":
            s = s.str.upper()
        if col == "zone_type":
            s = s.str.lower()
        df[col] = s
    return df


def coerce_numbers(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    problems = []
    for col in NUMERIC_COLUMNS_FOR_CLEANING:
        numeric = pd.to_numeric(df[col], errors="coerce")
        bad = df[col].notna() & numeric.isna()
        for i in df.index[bad]:
            problems.append(f"{col}: '{df.at[i, col]}' is not a number (area {df.at[i, 'area_id']})")
        df[col] = numeric
    if problems:
        raise ValidationError(f"Validation failed with {len(problems)} problem(s):\n" + "\n".join(f"  - {p}" for p in problems[:20]))
    return df


def clean(raw: pd.DataFrame, coords: pd.DataFrame, boundary: dict):
    """Return (clean_table, log_rows). Raises ValidationError if the data cannot be trusted."""
    problems = check_columns(raw)
    if problems:
        raise ValidationError(f"Validation failed with {len(problems)} problem(s):\n  - " + problems[0])
    n_raw, log = len(raw), []

    df = coerce_numbers(normalise_text(raw[REQUIRED_COLUMNS]))

    # Rule: exact duplicate rows -> keep the first
    dup = df.duplicated(keep="first")
    for i in df.index[dup]:
        log.append({"rule": "exact duplicate row dropped", "area_id": df.at[i, "area_id"], "detail": "identical to an earlier row"})
    df = df[~dup]

    validate(df, complete=False)  # impossible values / conflicting duplicates stop the run here

    # Rule: rows missing an identifier or a core size field are dropped
    missing_core = df[DROP_IF_MISSING].isna()
    drop = missing_core.any(axis=1)
    for i in df.index[drop]:
        cols = ", ".join(missing_core.columns[missing_core.loc[i]])
        log.append({"rule": "row dropped: missing core field", "area_id": df.at[i, "area_id"], "detail": f"empty: {cols}"})
    if drop.sum() / n_raw > MAX_DROP_SHARE:
        raise ValidationError(f"Validation failed with 1 problem(s):\n  - {drop.sum()} of {n_raw} rows have a missing core field "
                              f"({drop.sum() / n_raw:.0%}, limit {MAX_DROP_SHARE:.0%}). Fix the source data instead of dropping this much.")
    df = df[~drop].copy()

    # Rule: other missing numbers -> median of the same zone, flagged in imputed_fields
    imputed = {i: [] for i in df.index}
    for col in FILL_IF_MISSING:
        mask = df[col].isna()
        if not mask.any():
            continue
        fill = df.groupby("zone_type")[col].transform("median").fillna(df[col].median())
        if fill[mask].isna().any():
            raise ValidationError(f"Validation failed with 1 problem(s):\n  - {col} is empty for every area, so it cannot be filled.")
        fill = fill.round(0) if col in WHOLE_NUMBER else fill.round(1)
        for i in df.index[mask]:
            imputed[i].append(col)
            log.append({"rule": "missing value filled with zone median", "area_id": df.at[i, "area_id"], "detail": f"{col} = {fill[i]}"})
        df.loc[mask, col] = fill[mask]
    df["imputed_fields"] = [";".join(imputed[i]) for i in df.index]

    validate(df, complete=True)
    for col in WHOLE_NUMBER:
        df[col] = df[col].astype(int)

    # Coordinates: every area must have one, inside the boundary
    df = df.reset_index(drop=True).merge(coords[["area_id", "latitude", "longitude"]], on="area_id", how="left")
    validate(df, complete=True, boundary=boundary)
    return df, log


def main() -> None:
    d = ROOT / "data"
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", default=str(d / "areas.csv"))
    parser.add_argument("--coords", default=str(d / "area_coordinates.csv"))
    parser.add_argument("--boundary", default=str(d / "city_boundary.json"))
    parser.add_argument("--output", default=str(d / "areas_clean.csv"))
    parser.add_argument("--log", default=str(d / "cleaning_log.csv"))
    args = parser.parse_args()

    try:
        if Path(args.output).resolve() == Path(args.input).resolve():
            raise ValidationError("The output file must be different from the raw input file; the raw file is never overwritten.")
        raw = pd.read_csv(args.input)
        coords = pd.read_csv(args.coords)
        cleaned, log = clean(raw, coords, load_boundary(args.boundary))
    except FileNotFoundError as err:
        print(f"ERROR: file not found: {err.filename}", file=sys.stderr)
        sys.exit(1)
    except ValidationError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        sys.exit(1)

    cleaned.to_csv(args.output, index=False)
    pd.DataFrame(log, columns=["rule", "area_id", "detail"]).to_csv(args.log, index=False)
    print(f"Read {len(raw)} raw rows -> wrote {len(cleaned)} clean rows to {args.output}")
    print(f"Cleaning actions logged: {len(log)} (see {args.log})")


if __name__ == "__main__":
    main()
