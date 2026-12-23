"""End-to-end Phase 6 demo script (simulator + pipeline + mock ESP32 + shift report)."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from config_loader import load_config
from dashboard.cli_dashboard import print_shift_report
from sim.camera_sim import SimulatedCamera
from sim.mock_esp32 import MockESP32
from storage import InspectionStorage
from vision.pipeline import InspectionPipeline


def main() -> None:
    cfg = load_config("config/default.yaml")
    cam = SimulatedCamera("synthetic")
    pipeline = InspectionPipeline(cfg)
    esp = MockESP32(belt_speed_cm_s=cfg["conveyor"]["belt_speed_cm_s"])
    storage = InspectionStorage(cfg["storage"]["db_path"], cfg["storage"]["save_dir"])

    t = 0.0
    for _ in range(16):
        esp.heartbeat(t)
        item_id = esp.trigger_s1(t)
        ok, frame = cam.read()
        res = pipeline.inspect(item_id, frame if ok else None)
        esp.set_verdict(item_id, res.verdict, res.reason)
        storage.record(
            res.item_id,
            res.verdict,
            res.reason,
            res.anomaly_score,
            res.borderline,
            res.latency_ms,
            frame=frame,
            save_image=(res.verdict == "REJECT" or res.borderline),
        )
        esp.heartbeat(t + 5.0)
        esp.trigger_s2(t + 5.0)
        esp.heartbeat(t + 6.7)
        esp.step(t + 6.7)
        t += 10.0

    print_shift_report(storage)
    cam.release()
    storage.close()


if __name__ == "__main__":
    main()
