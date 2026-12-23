"""Phase 3 HIL tests: 100 consecutive items, serial fault, S2 mismatch, E-stop."""

from config_loader import load_config
from control.protocol import MsgType, PROTOCOL_VERSION, SerialMessage
from control.serial_link import SerialLink
from sim.camera_sim import generate_synthetic_cap
from sim.mock_esp32 import MockESP32
from vision.pipeline import InspectionPipeline


class InMemoryTransport:
    def __init__(self, fail_writes: bool = False) -> None:
        self.fail_writes = fail_writes
        self.sent: list[bytes] = []

    def write(self, data: bytes) -> int:
        if self.fail_writes:
            raise OSError("Serial port disconnected")
        self.sent.append(data)
        return len(data)

    def readline(self) -> bytes:
        if not self.sent:
            return b""
        last = SerialMessage.decode(self.sent[-1])
        ack = SerialMessage(PROTOCOL_VERSION, MsgType.ACK, last.seq, last.item_id, {})
        return ack.encode()

    def close(self) -> None:
        pass


def test_100_consecutive_items_hil():
    cfg = load_config("config/default.yaml")
    pipeline = InspectionPipeline(cfg)
    esp = MockESP32(belt_speed_cm_s=5.0, s1_to_s2_cm=25.0, s2_to_rejector_cm=8.0, heartbeat_timeout_ms=5000.0)
    link = SerialLink(InMemoryTransport())

    t = 0.0
    correct = 0
    for i in range(100):
        is_defect = (i % 4 == 1)
        frame = generate_synthetic_cap("scratch" if is_defect else "none")
        esp.heartbeat(t)
        item_id = esp.trigger_s1(t)
        res = pipeline.inspect(item_id, frame)
        assert link.send_verdict(item_id, res.verdict, res.reason)
        esp.set_verdict(item_id, res.verdict, res.reason)

        # Advance to S2 and rejector
        esp.heartbeat(t + 5.0)
        esp.trigger_s2(t + 5.0)
        esp.heartbeat(t + 6.7)
        done = esp.step(t + 6.7)
        assert len(done) == 1
        if done[0].rejected == is_defect:
            correct += 1
        t += 10.0

    assert correct >= 99


def test_fault_cases_safe_behavior():
    # 1. Unplugged serial -> send_verdict returns False (fail-closed)
    link = SerialLink(InMemoryTransport(fail_writes=True), max_retries=1)
    assert link.send_verdict(1, "PASS", "OK") is False

    # 2. S2 count mismatch -> belt stops
    esp = MockESP32()
    assert esp.trigger_s2(1.0) is None
    assert esp.belt_running is False
    assert esp.fault_reason == "ITEM_COUNT_MISMATCH_S2_EXTRA"

    # 3. E-Stop -> belt stops immediately
    esp2 = MockESP32()
    esp2.press_estop()
    assert esp2.belt_running is False
    assert esp2.fault_reason == "ESTOP_PRESSED"
