"""Phase 1 tests: protocol, quality gate, ROI, rules, pipeline, and mock ESP32."""

import time
from config_loader import load_config
from control.protocol import MsgType, PROTOCOL_VERSION, SerialMessage
from sim.camera_sim import SimulatedCamera, generate_synthetic_cap
from sim.mock_esp32 import MockESP32
from storage import InspectionStorage
from vision.pipeline import InspectionPipeline


def test_serial_protocol_roundtrip_and_crc():
    msg = SerialMessage(
        version=PROTOCOL_VERSION,
        msg_type=MsgType.VERDICT,
        seq=42,
        item_id=7,
        payload={"verdict": "REJECT", "reason": "ANOMALY_HIGH"},
    )
    raw = msg.encode()
    decoded = SerialMessage.decode(raw)
    assert decoded == msg

    # Corrupt payload -> must raise ValueError
    corrupted = raw.replace(b"REJECT", b"PASS__")
    try:
        SerialMessage.decode(corrupted)
        assert False, "Expected checksum mismatch"
    except ValueError as e:
        assert "Checksum mismatch" in str(e)


def test_pipeline_synthetic_defects_and_fail_closed(tmp_path):
    cfg = load_config("config/default.yaml")
    pipeline = InspectionPipeline(cfg)
    storage = InspectionStorage(tmp_path / "test.db", tmp_path / "captures")

    good = generate_synthetic_cap("none")
    res_good = pipeline.inspect(1, good)
    assert res_good.verdict == "PASS"
    assert res_good.latency_ms < 200.0

    scratch = generate_synthetic_cap("scratch")
    res_scratch = pipeline.inspect(2, scratch)
    assert res_scratch.verdict == "REJECT"

    blur = generate_synthetic_cap("blur")
    res_blur = pipeline.inspect(3, blur)
    assert res_blur.verdict == "REJECT"
    assert res_blur.reason == "QG_BLUR_TOO_HIGH"

    none_res = pipeline.inspect(4, None)
    assert none_res.verdict == "REJECT"
    assert none_res.reason == "CAMERA_FAULT_NONE_FRAME"

    storage.record(
        res_scratch.item_id,
        res_scratch.verdict,
        res_scratch.reason,
        res_scratch.anomaly_score,
        res_scratch.borderline,
        res_scratch.latency_ms,
        frame=scratch,
        save_image=True,
    )
    rows = storage.fetch_recent(10)
    assert len(rows) == 1
    assert rows[0]["verdict"] == "REJECT"
    storage.close()


def test_mock_esp32_fifo_timing_and_safety():
    esp = MockESP32(belt_speed_cm_s=5.0, s1_to_s2_cm=25.0, s2_to_rejector_cm=8.0, heartbeat_timeout_ms=500.0)
    t0 = 100.0
    esp.heartbeat(t0)

    id1 = esp.trigger_s1(t0)
    id2 = esp.trigger_s1(t0 + 2.0)
    esp.set_verdict(id1, "REJECT", "SCRATCH")
    # Leave id2 PENDING to test fail-closed at S2

    # S2 arrival for id1 at t0 + 5.0s
    item1 = esp.trigger_s2(t0 + 5.0)
    assert item1 is not None and item1.item_id == id1
    # S2->rejector = 8cm / 5cm/s = 1.6s
    esp.heartbeat(t0 + 6.5)
    done = esp.step(t0 + 6.65)
    assert len(done) == 1
    assert done[0].item_id == id1 and done[0].rejected is True

    # S2 arrival for id2 (still PENDING -> must fail-closed to REJECT)
    esp.heartbeat(t0 + 7.0)
    item2 = esp.trigger_s2(t0 + 7.0)
    assert item2 is not None and item2.verdict == "REJECT"
    assert item2.reason == "LATE_OR_MISSING_VERDICT"

    # Watchdog timeout stops belt
    esp.step(t0 + 8.0)
    assert esp.belt_running is False
    assert esp.fault_reason == "HEARTBEAT_TIMEOUT"


def test_simulated_camera_synthetic_stream():
    cam = SimulatedCamera("synthetic")
    for _ in range(5):
        ok, frame = cam.read()
        assert ok and frame is not None
    cam.release()
