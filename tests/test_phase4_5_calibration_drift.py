"""Phase 4 & 5 tests: calibration wizard and drift monitoring with rollback."""

import pytest
from calibration.wizard import run_calibration
from drift.monitor import DriftMonitor
from sim.camera_sim import generate_synthetic_cap


def test_calibration_wizard():
    frame = generate_synthetic_cap("none")
    report = run_calibration(frame, s1_to_s2_cm=25.0, transit_times_s=[5.0, 5.0], s2_to_rejector_cm=8.0)
    assert report.belt_speed_cm_s == pytest.approx(5.0)
    assert report.rejector_delay_ms == pytest.approx(1560.0)
    assert report.lighting_ok is True


def test_drift_detection_approval_and_rollback():
    mon = DriftMonitor(
        baseline_mean=0.15,
        baseline_std=0.03,
        baseline_reject_rate=0.02,
        current_threshold=0.50,
        window_size=20,
    )
    for _ in range(20):
        mon.observe(0.35, False)

    status = mon.check_drift()
    assert status.drift_detected is True
    assert status.proposed_threshold is not None

    with pytest.raises(PermissionError):
        mon.apply_recalibration(status.proposed_threshold, operator_approved=False)

    applied = mon.apply_recalibration(status.proposed_threshold, operator_approved=True)
    assert applied == status.proposed_threshold
    assert mon.rollback() == 0.50
