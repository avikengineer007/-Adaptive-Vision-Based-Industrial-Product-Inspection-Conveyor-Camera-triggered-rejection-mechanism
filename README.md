# Adaptive Vision-Based Industrial Inspection Conveyor

Tabletop vision-guided inspection conveyor with fail-closed ESP32 real-time control, deterministic classical rules, CUDA-accelerated anomaly scoring, drift monitoring, and a Rich CLI dashboard.

## Quick Start
```bash
# Run all unit & HIL tests
pytest -v

# Run end-to-end simulator demo
python scripts/demo.py

# Capture good-only training samples
python scripts/capture_good_samples.py --count 20 --out data/train/good
```

## Architecture & Safety
- **Pipeline:** Sensor `S1` → Fixed-setting capture → Quality gate (blur/exposure/clipping) → ROI align → Deterministic rules → Anomaly score → Versioned serial `VERDICT` (CRC16) → ESP32 FIFO → `S2` re-sync → Rejector.
- **Fail-Closed:** Missing/late verdict, quality gate failure, camera fault, or serial timeout → `REJECT` or stop belt.
- **Watchdog & E-Stop:** ESP32 stops belt if host heartbeat > 500 ms; physical NC E-stop cuts actuator power in hardware.
- **No Auto-Updates:** Drift monitor proposes threshold updates; operator approval is required, with rollback support.

## Limitations
- `anomalib` and `pyserial` are optional dependencies; when not installed, the system uses the built-in PyTorch CUDA patch-distance/MSE scorer and in-memory/mock serial transport.
- Physical acceptance targets (≥95% recall, ≤5% FRR, ≥99/100 physical items) must be validated on your physical conveyor hardware and held-out bottle-cap set.
