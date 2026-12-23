"""End-to-end inspection pipeline with per-stage latency tracking."""

from dataclasses import dataclass
import time
from typing import Callable
import numpy as np

from vision.quality_gate import check_quality
from vision.roi_align import extract_and_align_roi
from vision.rules import check_rules


@dataclass(frozen=True)
class InspectionResult:
    item_id: int
    verdict: str  # PASS | REJECT
    reason: str
    anomaly_score: float
    borderline: bool
    latency_ms: float
    stage_latencies_ms: dict[str, float]


def default_mock_anomaly_scorer(roi: np.ndarray) -> float:
    """Lightweight deterministic fallback scorer based on high-frequency edge energy."""
    import cv2

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 80, 180)
    # Normal bottle cap has clean circular rim; scratches/cracks add interior edges
    h, w = edges.shape
    interior = edges[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4]
    density = float(interior.mean()) / 255.0
    return min(1.0, density * 30.0)


class InspectionPipeline:
    def __init__(self, cfg: dict, scorer: Callable[[np.ndarray], float] | None = None) -> None:
        self.cfg = cfg
        self.scorer = scorer or default_mock_anomaly_scorer

    def inspect(self, item_id: int, frame: np.ndarray | None) -> InspectionResult:
        t0 = time.perf_counter()
        stages: dict[str, float] = {}

        if frame is None:
            return InspectionResult(item_id, "REJECT", "CAMERA_FAULT_NONE_FRAME", 1.0, False, 0.0, stages)

        # 1. Quality Gate
        tq = time.perf_counter()
        qg_cfg = self.cfg["quality_gate"]
        q = check_quality(
            frame,
            min_laplacian_var=qg_cfg["min_laplacian_var"],
            min_brightness=qg_cfg["min_mean_brightness"],
            max_brightness=qg_cfg["max_mean_brightness"],
            min_border_margin_px=qg_cfg["min_border_margin_px"],
        )
        stages["quality_gate"] = (time.perf_counter() - tq) * 1000.0
        if not q.passed:
            total = (time.perf_counter() - t0) * 1000.0
            return InspectionResult(item_id, "REJECT", f"QG_{q.reason}", 1.0, False, total, stages)

        # 2. ROI & Alignment
        tr = time.perf_counter()
        roi_cfg = self.cfg["roi"]
        roi_res = extract_and_align_roi(
            frame,
            target_size=tuple(roi_cfg["target_size"]),
            min_area=roi_cfg["min_contour_area"],
            max_area=roi_cfg["max_contour_area"],
        )
        stages["roi_align"] = (time.perf_counter() - tr) * 1000.0
        if not roi_res.found or roi_res.roi is None:
            total = (time.perf_counter() - t0) * 1000.0
            return InspectionResult(item_id, "REJECT", "PRODUCT_NOT_FOUND", 1.0, False, total, stages)

        # 3. Deterministic Rules
        tru = time.perf_counter()
        r_cfg = self.cfg["rules"]
        if r_cfg["enabled"]:
            rule_res = check_rules(
                roi_res.roi,
                roi_res.bbox,
                roi_res.circularity,
                min_diameter_px=r_cfg["min_diameter_px"],
                max_diameter_px=r_cfg["max_diameter_px"],
                min_circularity=r_cfg["min_circularity"],
                hue_range=tuple(r_cfg["expected_hsv_hue_range"]),
                min_saturation=r_cfg["min_saturation"],
            )
            stages["rules"] = (time.perf_counter() - tru) * 1000.0
            if not rule_res.passed:
                total = (time.perf_counter() - t0) * 1000.0
                return InspectionResult(item_id, "REJECT", f"RULE_{rule_res.reason}", 1.0, False, total, stages)

        # 4. Anomaly Scoring
        ta = time.perf_counter()
        score = float(self.scorer(roi_res.roi))
        stages["anomaly"] = (time.perf_counter() - ta) * 1000.0

        anom_cfg = self.cfg["anomaly"]
        thresh = float(anom_cfg["threshold"])
        margin = float(anom_cfg["borderline_margin"])
        borderline = abs(score - thresh) <= margin
        verdict = "REJECT" if score >= thresh else "PASS"
        reason = "ANOMALY_HIGH" if verdict == "REJECT" else "OK"

        total = (time.perf_counter() - t0) * 1000.0
        return InspectionResult(item_id, verdict, reason, score, borderline, total, stages)
