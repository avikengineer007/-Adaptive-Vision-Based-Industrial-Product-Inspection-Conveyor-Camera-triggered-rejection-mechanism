"""ROI extraction and alignment for overhead product inspection."""

from dataclasses import dataclass
import cv2
import numpy as np


@dataclass(frozen=True)
class ROIResult:
    found: bool
    roi: np.ndarray | None
    bbox: tuple[int, int, int, int]
    area: float
    circularity: float


def extract_and_align_roi(
    frame: np.ndarray,
    target_size: tuple[int, int] = (256, 256),
    min_area: float = 1500.0,
    max_area: float = 80000.0,
) -> ROIResult:
    """Find the primary product contour, crop with padding, and resize to target_size."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    valid = [c for c in contours if min_area <= cv2.contourArea(c) <= max_area]
    if not valid:
        return ROIResult(False, None, (0, 0, 0, 0), 0.0, 0.0)

    c = max(valid, key=cv2.contourArea)
    area = float(cv2.contourArea(c))
    perim = float(cv2.arcLength(c, True))
    circularity = (4.0 * np.pi * area / (perim * perim)) if perim > 0 else 0.0

    x, y, w, h = cv2.boundingRect(c)
    pad = max(8, int(0.1 * max(w, h)))
    x0 = max(0, x - pad)
    y0 = max(0, y - pad)
    x1 = min(frame.shape[1], x + w + pad)
    y1 = min(frame.shape[0], y + h + pad)

    crop = frame[y0:y1, x0:x1]
    resized = cv2.resize(crop, target_size, interpolation=cv2.INTER_AREA)
    return ROIResult(True, resized, (x, y, w, h), area, circularity)
