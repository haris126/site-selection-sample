# Site selection sample data

A small, fully synthetic dataset for one **fictional mid-sized city** (50 areas, about 487,000 people), plus a transparent score for how attractive each area is for a new customer-facing branch. No real people, places or agency data are used.

## What's inside
```
data/
  areas.csv          raw generated area table (50 rows, never modified by the pipeline)
  areas_clean.csv    cleaned, validated table with latitude and longitude
  cleaning_log.csv   one row per change the cleaning step made
  area_coordinates.csv, city_boundary.json   offline coordinate lookup and city boundary
  area_scores.csv    generated scores and ranks
scripts/
  generate_areas.py    regenerates areas.csv from a fixed seed
  build_coordinates.py builds the offline coordinate lookup and city boundary
  validate_areas.py    validation checks; also runs on its own and exits with a clear error
  clean_areas.py       raw table -> trusted analysis table
  score_sites.py       scores each area and prints a sensitivity check
docs/
  data_dictionary.md every column: unit and how it was generated
  decision_log.md    scoring formula, weights, reasons and the trade-off
tests/
  test_generation.py determinism, ranges and weight checks
  test_cleaning.py   damaged inputs: loud failures, cleaning rules, raw file unchanged
```

`areas.csv` columns: area, zone type, distance to centre, size, population, households, income band, rent per sqm, foot traffic proxy, competitor branches, demand signal. See `docs/data_dictionary.md` for units and how each was generated.

## Run it
    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt

    python scripts/generate_areas.py     # writes data/areas.csv   (seed 42)
    python scripts/score_sites.py        # writes data/area_scores.csv, prints top 10
    python scripts/build_coordinates.py  # writes data/area_coordinates.csv and data/city_boundary.json
    python scripts/clean_areas.py        # writes data/areas_clean.csv and data/cleaning_log.csv
    python scripts/validate_areas.py     # re-checks the clean table; prints OK or a readable error
    python -m pytest                     # 20 tests

### Reproducibility
The seed is the `SEED = 42` constant in `scripts/generate_areas.py` (override with `--seed N`; `--output path` changes the file location). Running the script twice gives byte-identical files. The committed files were generated with numpy 2.5.4 and pandas 3.0.6; a very different numpy version can change random streams slightly.

## The score in one paragraph
Six factors are scaled to 0-1 and combined: demand 30%, foot traffic 20%, households 15%, income band 10%, rent 15% (cheaper is better), competitor branches 10% (fewer is better). The result is multiplied by 100. Opportunity factors carry 75% of the weight and cost/risk factors 25%. The reasons, the trade-off and the known weaknesses are in `docs/decision_log.md`.

## Limits
The weights are judgement calls and have not been tested against real branch results. The data is synthetic, so rankings say nothing about any real city.

## Cleaning and validation
`scripts/clean_areas.py` reads the raw `data/areas.csv`, applies the rules below and writes `data/areas_clean.csv` plus `data/cleaning_log.csv`. The raw file is only read, never changed, and the script refuses to write to it. If anything cannot be trusted, the run stops with a message starting `ERROR:` that lists every problem and the areas affected, and exits with code 1 without writing the clean file.

### Rules
| Situation | What happens |
|---|---|
| A required column is missing | **Stop**, naming the missing column(s) |
| Text in a numeric column (for example `about 30`) | **Stop** |
| Empty cell, `NA`, `N/A` or `null` | Treated as missing (next two rows) |
| Missing `area_id`, `area_name`, `zone_type`, `distance_to_centre_km`, `area_km2`, `population` or `households` | Row **dropped** and logged. **Stop** if more than 10% of rows would be dropped |
| Missing `income_band`, `foot_traffic_proxy`, `rent_per_sqm_eur`, `competitor_branches` or `demand_signal` | **Filled** with the median of the same `zone_type` (overall median if the zone has none); counts and bands are rounded to whole numbers. The filled column names are listed in `imputed_fields` and in the log |
| Exact duplicate row | First copy **kept**, the rest dropped and logged |
| Same `area_id` twice with different values | **Stop** |
| Same `area_name` twice (ignoring case and extra spaces) | **Stop** |
| Value outside the hard limits below, or `households` greater than `population` | **Stop**, naming the area and value |
| `zone_type` not one of the five known zones | **Stop** |
| An area has no coordinates, coordinates outside the city boundary, or coordinates more than 1 km from where `distance_to_centre_km` says | **Stop** |

Out-of-range values are never "fixed" silently, because a wrong number that looks plausible is worse than a failed run.

Hard limits (values outside these cannot be real): `distance_to_centre_km` 0-30, `area_km2` 0.01-100, `population` 1-200,000, `households` 1-100,000, `income_band` 1-5 (whole), `foot_traffic_proxy` 0-200,000 (whole), `rent_per_sqm_eur` 1-500, `competitor_branches` 0-50 (whole), `demand_signal` 0-100.

### Coordinates
No real geocoder can find invented areas, so `scripts/build_coordinates.py` builds an offline lookup (`data/area_coordinates.csv`): each area is placed at its `distance_to_centre_km` from an arbitrary reference point (51.0, 10.0; no real city is implied) in a seeded random direction (`SEED = 7`), at least 300 m from any other area. The city boundary (`data/city_boundary.json`) is a 12-sided polygon 14.5-17 km from the centre. Coordinates are synthetic.

### Re-run
    python scripts/build_coordinates.py     # only needed if areas.csv changed
    python scripts/clean_areas.py
    python scripts/validate_areas.py
    python -m pytest
On the generated data the cleaning log is empty, because the raw table has no defects; `tests/test_cleaning.py` proves each rule by damaging a copy of the data.
