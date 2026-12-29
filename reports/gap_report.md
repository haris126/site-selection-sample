# Demand and gap report

Source: `data/areas_clean.csv` (50 areas, fictional city, synthetic data).

![Demand map](demand_map.png)

![Gap view](gap_view.png)

## Top gap areas
17 of 50 areas have high demand (demand signal of 60 or more). **9** of them have at most 1 competitor branch, and **5** have no branch at all.

| Rank | Area | Zone | Demand | Competitor branches | Households | Gap score |
|---:|---|---|---:|---:|---:|---:|
| 1 | Coppercross (A32) | suburban | 69.3 | 0 | 3,461 | 69.3 |
| 2 | Ashbank (A08) | inner residential | 66.5 | 0 | 6,701 | 66.5 |
| 3 | Willowgreen (A10) | inner residential | 62.4 | 0 | 5,272 | 62.4 |
| 4 | Copperwood (A38) | suburban | 60.9 | 0 | 3,770 | 60.9 |
| 5 | Willowcross (A47) | outer edge | 60.5 | 0 | 4,817 | 60.5 |
| 6 | Harbourford (A44) | outer edge | 90.6 | 1 | 7,690 | 45.3 |
| 7 | Greywood (A15) | inner residential | 90.5 | 1 | 6,573 | 45.2 |
| 8 | Millwood (A09) | inner residential | 75.2 | 1 | 7,810 | 37.6 |

## How to read it
- **Demand:** the demand signal from the data (0-100, higher = stronger demand).
- **Gap area:** demand of 60 or more and at most 1 competitor branch in the area.
- **Gap score:** demand divided by (competitor branches + 1), so an area with no branch keeps its full demand and an area with one branch counts half. It is only used to order the table.
- **Coverage caveat:** the data has no column for UrbanNest's own branches, so "coverage" means branches already in the area. If UrbanNest's own branches are added as a column, the same rules can use it.
- **Size matters:** the table shows households so a high-demand area with few households is not mistaken for a large opportunity.
- **Cut-offs are judgement calls** (`HIGH_DEMAND`, `MAX_BRANCHES_FOR_GAP` in `scripts/gap_analysis.py`). Rent and competition are not part of this view; see `docs/decision_log.md` for the full site score.
