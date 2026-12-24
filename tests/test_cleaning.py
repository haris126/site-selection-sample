import hashlib
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import clean_areas  # noqa: E402
import validate_areas  # noqa: E402

RAW = ROOT / "data" / "areas.csv"
COORDS = ROOT / "data" / "area_coordinates.csv"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_cli(tmp_path, raw_df=None, coords_df=None):
    """Run scripts/clean_areas.py on (possibly damaged) copies of the inputs."""
    raw_path, coords_path = tmp_path / "raw.csv", tmp_path / "coords.csv"
    (raw_df if raw_df is not None else pd.read_csv(RAW)).to_csv(raw_path, index=False)
    (coords_df if coords_df is not None else pd.read_csv(COORDS)).to_csv(coords_path, index=False)
    out = tmp_path / "clean.csv"
    result = subprocess.run(
        [sys.executable, "scripts/clean_areas.py", "--input", str(raw_path), "--coords", str(coords_path),
         "--output", str(out), "--log", str(tmp_path / "log.csv")],
        cwd=ROOT, capture_output=True, text=True,
    )
    return result, out


def run_clean(raw_df):
    boundary = validate_areas.load_boundary(ROOT / "data" / "city_boundary.json")
    return clean_areas.clean(raw_df, pd.read_csv(COORDS), boundary)


# ---- the happy path ---------------------------------------------------------------------
def test_clean_run_succeeds_and_raw_file_is_unchanged(tmp_path):
    before = sha(RAW)
    result = subprocess.run([sys.executable, "scripts/clean_areas.py", "--output", str(tmp_path / "c.csv"),
                             "--log", str(tmp_path / "l.csv")], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    cleaned = pd.read_csv(tmp_path / "c.csv")
    assert len(cleaned) == 50 and {"latitude", "longitude"} <= set(cleaned.columns)
    assert sha(RAW) == before


def test_output_must_differ_from_raw_input():
    result = subprocess.run([sys.executable, "scripts/clean_areas.py", "--output", str(RAW)],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 1 and "never overwritten" in result.stderr


def test_committed_clean_table_passes_validation_script():
    result = subprocess.run([sys.executable, "scripts/validate_areas.py"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout.startswith("OK")


# ---- loud failures ----------------------------------------------------------------------
def test_missing_required_column_stops(tmp_path):
    result, out = run_cli(tmp_path, pd.read_csv(RAW).drop(columns=["rent_per_sqm_eur"]))
    assert result.returncode == 1
    assert "Missing required column" in result.stderr and "rent_per_sqm_eur" in result.stderr
    assert not out.exists()


def test_out_of_range_values_stop_and_name_the_area(tmp_path):
    raw = pd.read_csv(RAW)
    raw.loc[2, "demand_signal"] = 140
    raw.loc[3, "income_band"] = 9
    result, out = run_cli(tmp_path, raw)
    assert result.returncode == 1 and not out.exists()
    assert "demand_signal" in result.stderr and "A03=140" in result.stderr
    assert "income_band" in result.stderr and "A04=9" in result.stderr


def test_households_above_population_stops(tmp_path):
    raw = pd.read_csv(RAW)
    raw.loc[0, "households"] = raw.loc[0, "population"] + 10
    result, _ = run_cli(tmp_path, raw)
    assert result.returncode == 1 and "households exceed population" in result.stderr


def test_duplicate_area_name_stops(tmp_path):
    raw = pd.read_csv(RAW)
    raw.loc[1, "area_name"] = "  " + raw.loc[0, "area_name"].upper()  # same name, different case/spaces
    result, _ = run_cli(tmp_path, raw)
    assert result.returncode == 1 and "area_name: duplicated name" in result.stderr


def test_conflicting_duplicate_id_stops(tmp_path):
    raw = pd.read_csv(RAW)
    clash = raw.iloc[[0]].copy()
    clash["population"] = clash["population"] + 100
    result, _ = run_cli(tmp_path, pd.concat([raw, clash], ignore_index=True))
    assert result.returncode == 1 and "area_id: duplicated id" in result.stderr


def test_text_in_numeric_column_stops(tmp_path):
    raw = pd.read_csv(RAW)
    raw["rent_per_sqm_eur"] = raw["rent_per_sqm_eur"].astype(object)
    raw.loc[4, "rent_per_sqm_eur"] = "about 30"
    result, _ = run_cli(tmp_path, raw)
    assert result.returncode == 1 and "'about 30' is not a number" in result.stderr


def test_coordinates_outside_boundary_stop(tmp_path):
    coords = pd.read_csv(COORDS)
    coords.loc[0, ["latitude", "longitude"]] = [52.5, 12.0]  # far outside the city
    result, _ = run_cli(tmp_path, coords_df=coords)
    assert result.returncode == 1 and "outside the city boundary" in result.stderr


def test_area_without_coordinates_stops(tmp_path):
    result, _ = run_cli(tmp_path, coords_df=pd.read_csv(COORDS).iloc[1:])
    assert result.returncode == 1 and "coordinates: missing" in result.stderr


# ---- cleaning rules ---------------------------------------------------------------------
def test_exact_duplicate_row_is_dropped_and_logged():
    raw = pd.read_csv(RAW)
    cleaned, log = run_clean(pd.concat([raw, raw.iloc[[7]]], ignore_index=True))
    assert len(cleaned) == 50
    assert any(r["rule"] == "exact duplicate row dropped" and r["area_id"] == "A08" for r in log)


def test_missing_rent_is_filled_with_zone_median_and_flagged():
    raw = pd.read_csv(RAW)
    zone = raw.loc[10, "zone_type"]
    expected = round(raw[(raw["zone_type"] == zone) & (raw.index != 10)]["rent_per_sqm_eur"].median(), 1)
    raw.loc[10, "rent_per_sqm_eur"] = None
    cleaned, log = run_clean(raw)
    row = cleaned[cleaned["area_id"] == raw.loc[10, "area_id"]].iloc[0]
    assert row["rent_per_sqm_eur"] == expected and row["imputed_fields"] == "rent_per_sqm_eur"
    assert cleaned["imputed_fields"].fillna("").ne("").sum() == 1 and len(log) == 1


def test_row_with_missing_population_is_dropped_and_logged():
    raw = pd.read_csv(RAW)
    raw.loc[5, "population"] = None
    cleaned, log = run_clean(raw)
    assert len(cleaned) == 49 and "A06" not in set(cleaned["area_id"])
    assert log[0]["rule"] == "row dropped: missing core field"


def test_dropping_too_many_rows_stops(tmp_path):
    raw = pd.read_csv(RAW)
    raw.loc[:9, "population"] = None  # 20% of rows
    result, _ = run_cli(tmp_path, raw)
    assert result.returncode == 1 and "have a missing core field" in result.stderr


def test_every_clean_area_is_inside_the_boundary():
    boundary = validate_areas.load_boundary(ROOT / "data" / "city_boundary.json")
    cleaned = pd.read_csv(ROOT / "data" / "areas_clean.csv")
    assert len(cleaned) == 50
    assert all(validate_areas.point_in_polygon(r.longitude, r.latitude, boundary["polygon"]) for r in cleaned.itertuples())
