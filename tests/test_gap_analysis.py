import hashlib
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import gap_analysis  # noqa: E402

CLEAN = ROOT / "data" / "areas_clean.csv"


def classified():
    return gap_analysis.classify(pd.read_csv(CLEAN))


def test_gap_rule_matches_definition():
    df = classified()
    gap = df[df["is_gap"]]
    assert (gap["demand_signal"] >= gap_analysis.HIGH_DEMAND).all()
    assert (gap["competitor_branches"] <= gap_analysis.MAX_BRANCHES_FOR_GAP).all()
    assert (df[df["category"] == gap_analysis.NO_BRANCH]["competitor_branches"] == 0).all()
    assert len(gap) == 9 and (df["category"] == gap_analysis.NO_BRANCH).sum() == 5


def test_top_table_is_short_sorted_and_only_gap_areas():
    table = gap_analysis.top_gap_table(classified())
    assert 1 <= len(table) <= gap_analysis.TOP_N
    assert list(table["rank"]) == list(range(1, len(table) + 1))
    assert table["gap_score"].is_monotonic_decreasing
    assert (table["demand_signal"] >= gap_analysis.HIGH_DEMAND).all()


def test_script_writes_charts_and_table_without_touching_input(tmp_path):
    before = hashlib.sha256(CLEAN.read_bytes()).hexdigest()
    result = subprocess.run([sys.executable, "scripts/gap_analysis.py", "--outdir", str(tmp_path)],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    for name in ["demand_map.png", "gap_view.png", "top_gap_areas.csv", "gap_report.md"]:
        assert (tmp_path / name).stat().st_size > 0
    assert hashlib.sha256(CLEAN.read_bytes()).hexdigest() == before


def test_script_refuses_an_untrusted_table(tmp_path):
    bad = pd.read_csv(CLEAN).drop(columns=["demand_signal"])
    bad_path = tmp_path / "bad.csv"
    bad.to_csv(bad_path, index=False)
    result = subprocess.run([sys.executable, "scripts/gap_analysis.py", "--input", str(bad_path), "--outdir", str(tmp_path / "out")],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode != 0
