"""Deterministic classical vision rules (dimensions, circularity, colour)."""

from dataclasses import dataclass
import cv2
import numpy as np


@dataclass(frozen=True)
class RuleResult:
    passed: bool
    reason: str
    mean_hue: float
    mean_sat: float


def check_rules(
    roi: np.ndarray,
    bbox: tuple[int, int, int, int],
    circularity: float,
    min_diameter_px: int = 60,
    max_diameter_px: int = 220,
    min_circularity: float = 0.70,
    hue_range: tuple[int, int] = (0, 180),
    min_saturation: int = 15,
) -> RuleResult:
    """Run deterministic geometric and colour checks."""
    _, _, w, h = bbox
    diam = max(w, h)
    if diam < min_diameter_px or diam > max_diameter_px:
        return RuleResult(False, "DIMENSION_OUT_OF_RANGE", 0.0, 0.0)
    if circularity < min_circularity:
        return RuleResult(False, "SHAPE_DEFECT", 0.0, 0.0)

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    # Sample center region to avoid background
    ch, cw = hsv.shape[:2]
    center = hsv[ch // 4 : 3 * ch // 4, cw // 4 : 3 * cw // 4]
    mean_h = float(center[:, :, 0].mean())
    mean_s = float(center[:, :, 1].mean())

    if mean_s < min_saturation:
        return RuleResult(False, "COLOUR_DESATURATED", mean_h, mean_s)
    lo, hi = hue_range
    if not (lo <= mean_h <= hi):
        return RuleResult(False, "COLOUR_MISMATCH", mean_h, mean_s)

    return RuleResult(True, "OK", mean_h, mean_s)
