import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_areas  # noqa: E402
import score_sites  # noqa: E402


def test_same_seed_same_data():
    pd.testing.assert_frame_equal(generate_areas.generate(42), generate_areas.generate(42))


def test_different_seed_different_data():
    assert not generate_areas.generate(1).equals(generate_areas.generate(2))


def test_shape_and_ranges():
    df = generate_areas.generate()
    assert 40 <= len(df) <= 60
    assert df.isna().sum().sum() == 0
    assert df["area_id"].is_unique and df["area_name"].is_unique
    assert df["income_band"].between(1, 5).all()
    assert (df["households"] < df["population"]).all()
    assert (df["rent_per_sqm_eur"] > 0).all()
    assert df["demand_signal"].between(0, 100).all()
    assert (df["competitor_branches"] >= 0).all()


def test_scores_use_weights_that_sum_to_one():
    assert abs(sum(score_sites.WEIGHTS.values()) - 1) < 1e-9
    scored = score_sites.score(generate_areas.generate())
    assert scored["score"].between(0, 100).all()
    assert scored["rank"].min() == 1
    assert len(scored) == len(generate_areas.generate())
