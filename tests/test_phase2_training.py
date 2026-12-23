"""Phase 2 tests: sample capture, threshold selection, and model comparison."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from capture_good_samples import capture_samples
from sim.camera_sim import generate_synthetic_cap
from vision.anomaly_trainer import compare_models, select_optimal_threshold


def test_capture_good_samples(tmp_path):
    n = capture_samples(tmp_path / "good", count=5, source="synthetic")
    assert n == 5
    assert len(list((tmp_path / "good").glob("*.png"))) == 5


def test_threshold_selection_and_model_comparison():
    t, rec, frr = select_optimal_threshold([0.1, 0.15, 0.2], [0.6, 0.8, 0.9], max_frr=0.05)
    assert rec == 1.0
    assert frr <= 0.05
    assert 0.2 < t <= 0.6

    train_good = [generate_synthetic_cap("none") for _ in range(6)]
    val_good = [generate_synthetic_cap("none") for _ in range(4)]
    val_defect = [
        generate_synthetic_cap("scratch"),
        generate_synthetic_cap("crack"),
        generate_synthetic_cap("colour"),
    ]
    results = compare_models(train_good, val_good, val_defect)
    assert len(results) == 2
    for r in results:
        assert r.recall >= 0.95
        assert r.false_reject_rate <= 0.05
        assert r.p95_latency_ms < 200.0
