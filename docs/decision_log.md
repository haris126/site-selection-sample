# Decision log: site attractiveness score

**Decision:** rank areas with a weighted sum of six normalised factors, scaled to 0-100.
**Status:** accepted for the sample project. Weights are expert judgement on synthetic data, not estimates from real branch performance.
**Code:** `scripts/score_sites.py` (the `FACTORS` table is the single source of truth for the weights).

## Formula

```
score = 100 × ( 0.30 × demand
              + 0.20 × foot_traffic
              + 0.15 × households
              + 0.10 × income
              + 0.15 × (1 - rent)          # cheaper is better
              + 0.10 × (1 - competition) ) # fewer competitors is better
```
Each factor is first scaled to 0-1 so that 1 is always best (details below). Weights sum to 1.

## Factors, weights and reasons

| Factor | Column | Weight | Why |
|---|---|---|---|
| Demand | `demand_signal` | 0.30 | The most direct evidence that customers want the service, so it gets the largest weight. |
| Foot traffic | `foot_traffic_proxy` | 0.20 | Walk-in trade matters for a customer-facing branch, but it is only a proxy for people who actually buy. |
| Households | `households` | 0.15 | Size of the local customer base. Households are used rather than population because most purchase decisions are made per household. |
| Income band | `income_band` | 0.10 | Spending power. Lowest of the "opportunity" factors because it is a coarse 5-level band and already feeds into demand. |
| Rent | `rent_per_sqm_eur` | 0.15 | The biggest controllable running cost. Inverted. |
| Competition | `competitor_branches` | 0.10 | Existing branches split the same customers. Inverted. Lower than rent because competitors also signal a proven market. |

## The trade-off

Opportunity factors (demand, foot traffic, households, income) carry **75%** of the weight and cost/risk factors (rent, competition) carry **25%**.

- **Why not more weight on cost?** Cost-heavy scoring rewards areas that are cheap because nobody goes there. In this data the city-centre areas have by far the highest foot traffic but also the highest average rent (EUR 45.4 per sqm, against 32.4 in the next most expensive zone) and the most competitors (4.0 per area on average, against 2.5), so they average only 43.0 points; cheap, low-traffic industrial areas are not rescued because their demand is also low.
- **Why not more weight on opportunity?** Demand-heavy scoring pushes towards the busiest, most expensive and most contested areas, where margins are thinnest.
- **A linear sum is compensatory.** A very strong factor can offset a weak one. The top-ranked area (A44 Harbourford, outer edge, 69.3 points) has the maximum demand and households, low competition and moderate rent, but very low foot traffic (1,950 pedestrians per day). That is fine for a destination or drive-to format and wrong for a walk-in format. If the format depends on walk-ins, raise the foot traffic weight or add a minimum foot traffic cut-off before ranking.

## Normalisation

- Continuous factors (demand, foot traffic, households, rent, competitors): clip to the 5th-95th percentile, then min-max scale to 0-1. Clipping stops one extreme area (a city-centre street with 22,950 pedestrians a day against a median of 2,725) from squashing everyone else towards zero.
- Income band: `(band - 1) / 4`, because the bands are already ordered 1-5.
- Rent and competitors are inverted (`1 - x`).
- Trade-off: min-max keeps the size of the gaps between areas, but the scores are relative to this city's 50 areas. Percentile ranks would be more robust but would treat a tiny and a huge difference as the same step.

## Known weaknesses

- **Overlapping factors.** `demand_signal` is partly built from households, income and foot traffic (correlation with households 0.69, income band 0.37), so those are partly counted twice. Rent and foot traffic move together (0.76), which means they partly cancel out.
- **Weights are not validated.** There is no real outcome data (sales, branch performance) to fit them to.
- **Sensitivity check** (run by `score_sites.py`): share of the base top 10 that stays in the top 10 under other weightings: equal weights 9/10, demand-heavy (demand 0.50) 9/10, cost-and-risk-heavy (rent 0.30, competition 0.20) 8/10, no outlier clipping 10/10. The shortlist is fairly stable; the exact order is not.

## Revisit when
Real branch performance data is available (fit or test the weights against it), or the branch format changes (walk-in vs destination).
