"""Demand map, gap view and top-gap table from the cleaned area table.

Run:  python scripts/gap_analysis.py
Reads  data/areas_clean.csv, data/city_boundary.json
Writes reports/demand_map.png, reports/gap_view.png, reports/top_gap_areas.csv, reports/gap_report.md

Definitions (change the constants below to use other cut-offs):
  high demand      demand_signal >= HIGH_DEMAND
  gap area         high demand AND at most MAX_BRANCHES_FOR_GAP competitor branches
  no-branch gap    gap area with 0 branches (no existing coverage at all)
  gap score        demand_signal / (competitor_branches + 1)   -> used only to rank gap areas
The table has no UrbanNest-owned branch column, so "coverage" here means branches already in the area.
"""
import argparse
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.patheffects as pe  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from validate_areas import ValidationError, load_boundary, validate  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HIGH_DEMAND = 60
MAX_BRANCHES_FOR_GAP = 1
TOP_N = 8

NO_BRANCH, ONE_BRANCH, OTHER = "High demand, no branch", "High demand, 1 branch", "Everything else"
COLOURS = {NO_BRANCH: "#c0392b", ONE_BRANCH: "#e67e22", OTHER: "#c9ced4"}


def classify(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    high = df["demand_signal"] >= HIGH_DEMAND
    df["category"] = OTHER
    df.loc[high & (df["competitor_branches"] == 0), "category"] = NO_BRANCH
    df.loc[high & (df["competitor_branches"] > 0) & (df["competitor_branches"] <= MAX_BRANCHES_FOR_GAP), "category"] = ONE_BRANCH
    df["is_gap"] = df["category"] != OTHER
    df["gap_score"] = (df["demand_signal"] / (df["competitor_branches"] + 1)).round(1)
    return df


def top_gap_table(df: pd.DataFrame, n: int = TOP_N) -> pd.DataFrame:
    gaps = df[df["is_gap"]].sort_values(["gap_score", "demand_signal"], ascending=False).head(n).reset_index(drop=True)
    gaps.insert(0, "rank", gaps.index + 1)
    return gaps[["rank", "area_id", "area_name", "zone_type", "demand_signal", "competitor_branches", "households", "gap_score"]]


def to_km(df: pd.DataFrame, lon0: float, lat0: float):
    x = (df["longitude"] - lon0) * 111.32 * math.cos(math.radians(lat0))
    y = (df["latitude"] - lat0) * 110.574
    return x, y


def base_map(ax, boundary):
    lon0, lat0 = boundary["centre"]["lon"], boundary["centre"]["lat"]
    poly = pd.DataFrame(boundary["polygon"], columns=["longitude", "latitude"])
    px, py = to_km(poly, lon0, lat0)
    ax.fill(list(px), list(py), facecolor="#f4f6f8", edgecolor="#9aa5b1", linewidth=1.2, zorder=0)
    ax.plot(0, 0, marker="+", color="#555", markersize=12, zorder=1)
    ax.set_aspect("equal")
    ax.axis("off")
    # 5 km scale bar
    x0, y0 = px.min() + 1, py.min() + 0.5
    ax.plot([x0, x0 + 5], [y0, y0], color="#333", linewidth=2.5)
    ax.text(x0 + 2.5, y0 + 0.4, "5 km", ha="center", fontsize=9, color="#333")
    ax.text(px.max() - 1, py.max() - 0.5, "N ↑", ha="right", fontsize=9, color="#333")
    return lon0, lat0


def label(ax, x, y, text, dx=0.35, dy=0.35, size=9, weight="bold"):
    ax.annotate(text, (x, y), xytext=(x + dx, y + dy), fontsize=size, fontweight=weight, color="#222", zorder=5,
                path_effects=[pe.withStroke(linewidth=3, foreground="white")])


def spread(values, min_gap):
    """Nudge sorted label heights apart so labels do not overlap (keeps order, top to bottom)."""
    order = sorted(range(len(values)), key=lambda i: -values[i])
    out = list(values)
    for a, b in zip(order, order[1:]):
        out[b] = min(out[b], out[a] - min_gap)
    return out


def demand_map(df, boundary, path):
    fig, ax = plt.subplots(figsize=(8, 7.2))
    lon0, lat0 = base_map(ax, boundary)
    x, y = to_km(df, lon0, lat0)
    sc = ax.scatter(x, y, c=df["demand_signal"], cmap="Blues", vmin=0, vmax=100, s=120,
                    edgecolor="#1f3b57", linewidth=0.6, zorder=3)
    for i in df.nlargest(5, "demand_signal").index:
        label(ax, x[i], y[i], df.at[i, "area_name"])
    cbar = fig.colorbar(sc, ax=ax, shrink=0.7, pad=0.02)
    cbar.set_label("Demand signal (0-100)")
    ax.set_title("Where demand is highest\nDarker = stronger demand. Top 5 labelled. Cross = city centre.", fontsize=12, loc="left")
    ax.text(0.0, -0.01, "Fictional city, synthetic data.", transform=ax.transAxes, fontsize=8, color="#666", va="top")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def gap_view(df, boundary, path):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6.6), gridspec_kw={"width_ratios": [1, 1.05]})

    # Left: demand vs competitor branches
    rng = np.random.default_rng(3)
    jitter = rng.uniform(-0.15, 0.15, len(df))
    ax1.add_patch(Rectangle((-0.6, HIGH_DEMAND), MAX_BRANCHES_FOR_GAP + 0.5 + 0.6, 100 - HIGH_DEMAND, color="#c0392b", alpha=0.08, zorder=0))
    ax1.axhline(HIGH_DEMAND, color="#888", linestyle="--", linewidth=1)
    ax1.axvline(MAX_BRANCHES_FOR_GAP + 0.5, color="#888", linestyle="--", linewidth=1)
    for cat in [OTHER, ONE_BRANCH, NO_BRANCH]:
        m = df["category"] == cat
        ax1.scatter(df.loc[m, "competitor_branches"] + jitter[m], df.loc[m, "demand_signal"], s=70 if cat == OTHER else 110,
                    color=COLOURS[cat], edgecolor="#333", linewidth=0.5, label=f"{cat} ({m.sum()})", zorder=3)
    ax1.text(-0.55, 97, "GAP ZONE", color="#c0392b", fontsize=11, fontweight="bold", va="top")
    for branches in range(0, MAX_BRANCHES_FOR_GAP + 1):
        idx = list(df.index[df["is_gap"] & (df["competitor_branches"] == branches)])
        ys = spread([df.at[i, "demand_signal"] for i in idx], 3.6)
        for i, y_text in zip(idx, ys):
            ax1.annotate(df.at[i, "area_name"], (branches + jitter[i], df.at[i, "demand_signal"]),
                         xytext=(branches + 0.3, y_text), textcoords="data", fontsize=8.5, va="center",
                         arrowprops=dict(arrowstyle="-", color="#999", linewidth=0.6),
                         path_effects=[pe.withStroke(linewidth=3, foreground="white")], zorder=6)
    ax1.set_xlim(-0.6, 5.5)
    ax1.set_ylim(0, 100)
    ax1.set_xticks(range(0, 6))
    ax1.set_xlabel("Competitor branches already in the area")
    ax1.set_ylabel("Demand signal (0-100)")
    ax1.set_title(f"Demand vs existing branches\nGap zone: demand >= {HIGH_DEMAND} and at most {MAX_BRANCHES_FOR_GAP} branch", fontsize=12, loc="left")
    ax1.legend(loc="lower right", fontsize=9, frameon=True)
    for side in ("top", "right"):
        ax1.spines[side].set_visible(False)

    # Right: the same areas on the map
    lon0, lat0 = base_map(ax2, boundary)
    x, y = to_km(df, lon0, lat0)
    for cat in [OTHER, ONE_BRANCH, NO_BRANCH]:
        m = df["category"] == cat
        ax2.scatter(x[m], y[m], s=90 if cat == OTHER else 190, color=COLOURS[cat], edgecolor="#333", linewidth=0.6, zorder=3)
    for i in df.index[df["is_gap"]]:
        label(ax2, x[i], y[i], df.at[i, "area_name"], size=8.5, weight="bold" if df.at[i, "category"] == NO_BRANCH else "normal")
    ax2.set_title("Where the gaps are\nRed = no branch at all. Orange = one branch. Grey = not a gap.", fontsize=12, loc="left")
    fig.text(0.01, 0.005, "Branches = branches already present in the cleaned table (no UrbanNest-owned branch column). Fictional city, synthetic data.", fontsize=8, color="#666")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def markdown_table(t: pd.DataFrame) -> str:
    head = "| Rank | Area | Zone | Demand | Competitor branches | Households | Gap score |\n|---:|---|---|---:|---:|---:|---:|\n"
    rows = "".join(f"| {r.rank} | {r.area_name} ({r.area_id}) | {r.zone_type.replace('_', ' ')} | {r.demand_signal:.1f} | "
                   f"{r.competitor_branches} | {r.households:,} | {r.gap_score:.1f} |\n" for r in t.itertuples())
    return head + rows


def write_report(df, table, path):
    n_high, n_gap = int((df["demand_signal"] >= HIGH_DEMAND).sum()), int(df["is_gap"].sum())
    n_none = int((df["category"] == NO_BRANCH).sum())
    path.write_text(f"""# Demand and gap report

Source: `data/areas_clean.csv` ({len(df)} areas, fictional city, synthetic data).

![Demand map](demand_map.png)

![Gap view](gap_view.png)

## Top gap areas
{n_high} of {len(df)} areas have high demand (demand signal of {HIGH_DEMAND} or more). **{n_gap}** of them have at most {MAX_BRANCHES_FOR_GAP} competitor branch, and **{n_none}** have no branch at all.

{markdown_table(table)}
## How to read it
- **Demand:** the demand signal from the data (0-100, higher = stronger demand).
- **Gap area:** demand of {HIGH_DEMAND} or more and at most {MAX_BRANCHES_FOR_GAP} competitor branch in the area.
- **Gap score:** demand divided by (competitor branches + 1), so an area with no branch keeps its full demand and an area with one branch counts half. It is only used to order the table.
- **Coverage caveat:** the data has no column for UrbanNest's own branches, so "coverage" means branches already in the area. If UrbanNest's own branches are added as a column, the same rules can use it.
- **Size matters:** the table shows households so a high-demand area with few households is not mistaken for a large opportunity.
- **Cut-offs are judgement calls** (`HIGH_DEMAND`, `MAX_BRANCHES_FOR_GAP` in `scripts/gap_analysis.py`). Rent and competition are not part of this view; see `docs/decision_log.md` for the full site score.
""", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", default=str(ROOT / "data" / "areas_clean.csv"))
    parser.add_argument("--boundary", default=str(ROOT / "data" / "city_boundary.json"))
    parser.add_argument("--outdir", default=str(ROOT / "reports"))
    args = parser.parse_args()

    try:
        boundary = load_boundary(args.boundary)
        df = pd.read_csv(args.input)
        validate(df, complete=True, boundary=boundary)  # refuse to chart a table that is not trusted
    except (ValidationError, FileNotFoundError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        sys.exit(1)
    df = classify(df)
    table = top_gap_table(df)

    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    demand_map(df, boundary, out / "demand_map.png")
    gap_view(df, boundary, out / "gap_view.png")
    table.to_csv(out / "top_gap_areas.csv", index=False)
    write_report(df, table, out / "gap_report.md")
    print(f"Wrote 2 charts, top_gap_areas.csv and gap_report.md to {out}")
    print(markdown_table(table))


if __name__ == "__main__":
    main()
