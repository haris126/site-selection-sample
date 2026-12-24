"""Score each area for site attractiveness (0-100) with a transparent weighted sum.

Run:  python scripts/score_sites.py     -> data/area_scores.csv (+ top 10 and a sensitivity check)
Formula and reasons for the weights: docs/decision_log.md
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

# factor: (column, direction, weight). direction +1 = higher is better, -1 = lower is better.
FACTORS = {
    "demand":      ("demand_signal",       +1, 0.30),
    "foot_traffic": ("foot_traffic_proxy", +1, 0.20),
    "households":  ("households",          +1, 0.15),
    "income":      ("income_band",         +1, 0.10),
    "rent":        ("rent_per_sqm_eur",    -1, 0.15),
    "competition": ("competitor_branches", -1, 0.10),
}
WEIGHTS = {name: w for name, (_, _, w) in FACTORS.items()}
CLIP_PCT = (5, 95)  # winsorise continuous factors before min-max scaling

# Alternative weightings used only for the sensitivity check
SCENARIOS = {
    "equal weights":         {k: 1 / 6 for k in WEIGHTS},
    "demand-heavy":          {"demand": 0.50, "foot_traffic": 0.10, "households": 0.10, "income": 0.10, "rent": 0.10, "competition": 0.10},
    "cost-and-risk-heavy":   {"demand": 0.20, "foot_traffic": 0.10, "households": 0.10, "income": 0.10, "rent": 0.30, "competition": 0.20},
}


def normalise(series: pd.Series, direction: int, clip: bool = True) -> pd.Series:
    """Scale to 0-1 where 1 is always 'best' for the business."""
    if series.name == "income_band":
        scaled = (series - 1) / 4  # bands are already ordinal 1-5
    else:
        x = series.astype(float)
        if clip:
            lo, hi = np.percentile(x, CLIP_PCT)
            x = x.clip(lo, hi)
        scaled = (x - x.min()) / (x.max() - x.min())
    return scaled if direction > 0 else 1 - scaled


def score(df: pd.DataFrame, weights: dict = WEIGHTS, clip: bool = True) -> pd.DataFrame:
    assert abs(sum(weights.values()) - 1) < 1e-9, "weights must sum to 1"
    out = df[["area_id", "area_name", "zone_type"]].copy()
    total = 0
    for name, (col, direction, _) in FACTORS.items():
        out[f"{name}_norm"] = normalise(df[col], direction, clip).round(3)
        total = total + weights[name] * normalise(df[col], direction, clip)
    out["score"] = (100 * total).round(1)
    out["rank"] = out["score"].rank(ascending=False, method="min").astype(int)
    return out.sort_values("rank").reset_index(drop=True)


def top_ids(df: pd.DataFrame, n: int = 10, **kw) -> set:
    return set(score(df, **kw).head(n)["area_id"])


def main() -> None:
    df = pd.read_csv(ROOT / "data" / "areas.csv")
    scored = score(df)
    scored.to_csv(ROOT / "data" / "area_scores.csv", index=False)
    print(f"Wrote {len(scored)} scored areas to data/area_scores.csv\n")
    print("Top 10:")
    print(scored.head(10)[["rank", "area_id", "area_name", "zone_type", "score"]].to_string(index=False))

    base = top_ids(df)
    print("\nSensitivity: how many of the base top 10 stay in the top 10")
    for name, w in SCENARIOS.items():
        print(f"  {name:22s} {len(base & top_ids(df, weights=w))}/10")
    print(f"  {'no outlier clipping':22s} {len(base & top_ids(df, clip=False))}/10")


if __name__ == "__main__":
    main()
