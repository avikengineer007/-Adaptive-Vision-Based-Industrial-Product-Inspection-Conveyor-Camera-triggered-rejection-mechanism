"""Calibration wizard for camera, lighting, belt speed, and rejector offset."""

from dataclasses import dataclass
import numpy as np
from vision.quality_gate import check_quality


@dataclass(frozen=True)
class CalibrationReport:
    belt_speed_cm_s: float
    rejector_delay_ms: float
    mean_brightness: float
    laplacian_var: float
    lighting_ok: bool


def calibrate_belt_speed(s1_to_s2_cm: float, dt_seconds: list[float]) -> float:
    """Compute average belt speed in cm/s from measured S1->S2 transit times."""
    valid = [dt for dt in dt_seconds if dt > 0]
    if not valid:
        raise ValueError("At least one positive transit time is required")
    avg_dt = sum(valid) / len(valid)
    return float(s1_to_s2_cm / avg_dt)


def run_calibration(
    sample_frame: np.ndarray,
    s1_to_s2_cm: float,
    transit_times_s: list[float],
    s2_to_rejector_cm: float,
    rejector_lead_ms: float = 40.0,
) -> CalibrationReport:
    speed = calibrate_belt_speed(s1_to_s2_cm, transit_times_s)
    delay_ms = max(0.0, (s2_to_rejector_cm / speed) * 1000.0 - rejector_lead_ms)
    qg = check_quality(sample_frame, min_laplacian_var=10.0)
    return CalibrationReport(
        belt_speed_cm_s=speed,
        rejector_delay_ms=delay_ms,
        mean_brightness=qg.mean_brightness,
        laplacian_var=qg.laplacian_var,
        lighting_ok=qg.passed,
    )
