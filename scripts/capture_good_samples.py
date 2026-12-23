"""CLI tool to capture good-only product samples for anomaly model training."""

import argparse
from pathlib import Path
import sys
import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sim.camera_sim import SimulatedCamera


def capture_samples(output_dir: Path, count: int, source: str = "synthetic") -> int:
    output_dir.mkdir(parents=True, exist_ok=True)
    cam = SimulatedCamera(source=source)
    saved = 0
    try:
        for i in range(count):
            ok, frame = cam.read()
            if not ok or frame is None:
                continue
            out_path = output_dir / f"good_{i:04d}.png"
            cv2.imwrite(str(out_path), frame)
            saved += 1
    finally:
        cam.release()
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description="Capture good-only training samples")
    parser.add_argument("--out", type=Path, default=Path("data/train/good"))
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--source", type=str, default="synthetic")
    args = parser.parse_args()
    n = capture_samples(args.out, args.count, args.source)
    print(f"Captured {n} samples to {args.out}")


if __name__ == "__main__":
    main()
