"""Camera simulator supporting image folders, video files, and synthetic bottle caps."""

from pathlib import Path
import cv2
import numpy as np


def generate_synthetic_cap(
    defect: str = "none",
    width: int = 640,
    height: int = 480,
    offset_xy: tuple[int, int] = (0, 0),
    brightness_delta: int = 0,
) -> np.ndarray:
    """Generate a synthetic overhead bottle cap image for simulation and testing."""
    img = np.full((height, width, 3), 45, dtype=np.int16)
    cx = width // 2 + offset_xy[0]
    cy = height // 2 + offset_xy[1]
    radius = 85

    # Base blue bottle cap
    color = (180, 90, 30) if defect != "colour" else (40, 180, 210)
    cv2.circle(img, (cx, cy), radius, color, -1)
    cv2.circle(img, (cx, cy), radius - 12, (color[0] + 15, color[1] + 15, color[2] + 15), 2)

    if defect == "scratch":
        cv2.line(img, (cx - 40, cy - 20), (cx + 45, cy + 25), (235, 235, 235), 3)
    elif defect == "crack":
        pts = np.array([[cx - 10, cy - 70], [cx + 5, cy - 20], [cx - 15, cy + 30], [cx + 10, cy + 75]])
        cv2.polylines(img, [pts], False, (15, 15, 15), 4)
    elif defect == "missing":
        # Missing cap: empty belt
        img = np.full((height, width, 3), 45, dtype=np.int16)

    if brightness_delta != 0:
        img = img + brightness_delta
    img = np.clip(img, 0, 255).astype(np.uint8)

    if defect == "blur":
        img = cv2.GaussianBlur(img, (31, 31), 12)
    return img


class SimulatedCamera:
    """Drop-in camera source reading from a folder, video file, or synthetic stream."""

    def __init__(self, source: str = "synthetic", width: int = 640, height: int = 480) -> None:
        self.source = source
        self.width = width
        self.height = height
        self._frames: list[Path] = []
        self._idx = 0
        self._cap: cv2.VideoCapture | None = None
        self._synthetic_cycle = ["none", "none", "scratch", "none", "crack", "colour", "none", "blur"]

        if source != "synthetic":
            p = Path(source)
            if p.is_dir():
                exts = {".png", ".jpg", ".jpeg", ".bmp"}
                self._frames = sorted([f for f in p.iterdir() if f.suffix.lower() in exts])
                if not self._frames:
                    raise FileNotFoundError(f"No images found in folder: {p}")
            elif p.is_file():
                self._cap = cv2.VideoCapture(str(p))
                if not self._cap.isOpened():
                    raise RuntimeError(f"Failed to open video file: {p}")
            else:
                raise FileNotFoundError(f"Camera source not found: {source}")

    def read(self) -> tuple[bool, np.ndarray | None]:
        """Read the next frame."""
        if self._frames:
            path = self._frames[self._idx % len(self._frames)]
            self._idx += 1
            frame = cv2.imread(str(path))
            return (frame is not None), frame
        if self._cap is not None:
            ok, frame = self._cap.read()
            if not ok:
                self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self._cap.read()
            return ok, frame
        defect = self._synthetic_cycle[self._idx % len(self._synthetic_cycle)]
        self._idx += 1
        return True, generate_synthetic_cap(defect=defect, width=self.width, height=self.height)

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
