"""Image quality gate: blur, exposure, and full-in-frame checks."""

from dataclasses import dataclass
import cv2
import numpy as np


@dataclass(frozen=True)
class QualityResult:
    passed: bool
    reason: str
    laplacian_var: float
    mean_brightness: float


def check_quality(
    frame: np.ndarray,
    min_laplacian_var: float = 80.0,
    min_brightness: float = 40.0,
    max_brightness: float = 220.0,
    min_border_margin_px: int = 10,
) -> QualityResult:
    """Validate frame sharpness, exposure, and that foreground is not clipped at edges."""
    if frame is None or frame.size == 0:
        return QualityResult(False, "EMPTY_FRAME", 0.0, 0.0)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_b = float(gray.mean())

    if lap_var < min_laplacian_var:
        return QualityResult(False, "BLUR_TOO_HIGH", lap_var, mean_b)
    if mean_b < min_brightness:
        return QualityResult(False, "UNDEREXPOSED", lap_var, mean_b)
    if mean_b > max_brightness:
        return QualityResult(False, "OVEREXPOSED", lap_var, mean_b)

    # Check if product touches image border (clipped)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    m = min_border_margin_px
    if m > 0:
        border_hits = (
            np.any(thresh[:m, :] > 0)
            and np.any(thresh[-m:, :] > 0)
            and np.any(thresh[:, :m] > 0)
            and np.any(thresh[:, -m:] > 0)
        )
        # Only fail if foreground is actually touching edges (not uniform background)
        if border_hits and thresh.mean() < 240:
            return QualityResult(False, "PRODUCT_CLIPPED", lap_var, mean_b)

    return QualityResult(True, "OK", lap_var, mean_b)
