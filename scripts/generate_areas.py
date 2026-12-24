"""Generate a synthetic area table for one fictional mid-sized city.

Everything here is invented: no real people, places or agency data.
Run:  python scripts/generate_areas.py            -> data/areas.csv
Same SEED always gives the same file.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_AREAS = 50

# zone: (how many areas, distance km, area km2, people per km2, household size)
ZONES = {
    "city_centre":       (3,  (0.0, 1.5),  (0.5, 1.2),  (4000, 7000), (1.7, 2.1)),
    "inner_residential": (14, (1.5, 4.0),  (1.0, 3.0),  (3500, 7000), (2.0, 2.4)),
    "suburban":          (20, (4.0, 8.0),  (2.0, 7.0),  (1500, 3500), (2.4, 2.9)),
    "outer_edge":        (9,  (8.0, 14.0), (6.0, 25.0), (300, 1000),  (2.5, 3.0)),
    "mixed_industrial":  (4,  (3.0, 10.0), (2.0, 8.0),  (200, 1000),  (2.0, 2.5)),
}
# zone: (typical log household income, typical daily pedestrians)
ZONE_PROFILE = {
    "city_centre":       (10.85, (14000, 26000)),
    "inner_residential": (10.80, (3000, 9000)),
    "suburban":          (10.85, (1200, 4500)),
    "outer_edge":        (10.65, (400, 2000)),
    "mixed_industrial":  (10.40, (300, 1500)),
}
INCOME_EDGES = [25_000, 40_000, 60_000, 85_000]  # EUR/year -> bands 1..5

PREFIXES = ["Alder", "Birch", "Cedar", "Dunmore", "Elm", "Fairview", "Grey", "Harbour",
            "Ivy", "Juniper", "Kings", "Linden", "Mill", "North", "Oak", "Priory", "Quarry",
            "Ravens", "Stone", "Thorn", "Upper", "Vale", "Willow", "Yew", "Ash", "Bridge",
            "Copper", "Dale", "East", "Fern"]
SUFFIXES = ["field", "gate", "hill", "park", "side", "ford", "wood", "cross", "green", "bank"]


def zscore(x):
    return (x - x.mean()) / x.std()


def generate(seed: int = SEED, n_areas: int = N_AREAS) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    # --- zone, distance, size, population, households ---------------------------------
    zones = [z for z, cfg in ZONES.items() for _ in range(cfg[0])]
    assert len(zones) == n_areas, "ZONES counts must add up to N_AREAS"
    rows = []
    for zone in zones:
        _, dist, km2, dens, hh = ZONES[zone]
        area_km2 = rng.uniform(*km2)
        population = int(round(area_km2 * rng.uniform(*dens), -1))
        households = int(round(population / rng.uniform(*hh)))
        rows.append(
            {
                "zone_type": zone,
                "distance_to_centre_km": round(rng.uniform(*dist), 1),
                "area_km2": round(area_km2, 2),
                "population": population,
                "households": households,
            }
        )
    df = pd.DataFrame(rows)

    # --- income band (1 lowest .. 5 highest) -------------------------------------------
    log_income = np.array([ZONE_PROFILE[z][0] for z in df["zone_type"]]) + rng.normal(0, 0.40, n_areas)
    df["income_band"] = np.digitize(np.exp(log_income), INCOME_EDGES) + 1

    # --- foot traffic proxy (pedestrians per day) --------------------------------------
    lo = np.array([ZONE_PROFILE[z][1][0] for z in df["zone_type"]])
    hi = np.array([ZONE_PROFILE[z][1][1] for z in df["zone_type"]])
    traffic = rng.uniform(lo, hi) * rng.lognormal(0, 0.15, n_areas)
    df["foot_traffic_proxy"] = (np.round(traffic / 50) * 50).astype(int)

    # --- commercial rent per sqm per month (EUR) ---------------------------------------
    rent = (9 + 7.5 * np.log1p(traffic / 400)) * (0.85 + 0.1 * df["income_band"]) * rng.lognormal(0, 0.12, n_areas)
    df["rent_per_sqm_eur"] = np.round(np.clip(rent, 12, 90), 1)

    # --- competitor branches in the area (count) ---------------------------------------
    lam = 0.2 + 1.6 * np.log1p(traffic / 1000) * (0.6 + 0.12 * df["income_band"])
    df["competitor_branches"] = np.clip(rng.poisson(lam), 0, 9)

    # --- demand signal (0-100 index) ---------------------------------------------------
    latent = (
        0.45 * zscore(np.log(df["households"]))
        + 0.30 * zscore(df["income_band"].astype(float))
        + 0.15 * zscore(np.log(traffic))
        + rng.normal(0, 0.60, n_areas)  # unobserved local factors
    )
    df["demand_signal"] = np.round(100 / (1 + np.exp(-1.2 * latent)), 1)

    # --- identifiers -------------------------------------------------------------------
    combos = [p + s for p in PREFIXES for s in SUFFIXES]
    names = rng.choice(combos, size=n_areas, replace=False)
    df.insert(0, "area_name", names)
    df = df.sort_values(["distance_to_centre_km"]).reset_index(drop=True)
    df.insert(0, "area_id", [f"A{i:02d}" for i in range(1, n_areas + 1)])
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    out = Path(args.output) if args.output else Path(__file__).resolve().parents[1] / "data" / "areas.csv"
    df = generate(args.seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(f"Wrote {len(df)} areas to {out} (seed={args.seed})")


if __name__ == "__main__":
    main()
