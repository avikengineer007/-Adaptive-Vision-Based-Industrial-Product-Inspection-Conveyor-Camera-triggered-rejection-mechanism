"""Mock ESP32 real-time controller for Phase 1 simulation."""

from collections import deque
from dataclasses import dataclass, field
import time


@dataclass
class SimItem:
    item_id: int
    t_s1: float
    verdict: str = "PENDING"  # PENDING | PASS | REJECT
    t_s2: float | None = None
    rejected: bool = False
    reason: str = ""


class MockESP32:
    """Simulates ESP32 FIFO item tracking, S1/S2 sensors, watchdog, and rejector."""

    def __init__(
        self,
        belt_speed_cm_s: float = 5.0,
        s1_to_s2_cm: float = 25.0,
        s2_to_rejector_cm: float = 8.0,
        heartbeat_timeout_ms: float = 500.0,
    ) -> None:
        self.belt_speed_cm_s = belt_speed_cm_s
        self.s1_to_s2_cm = s1_to_s2_cm
        self.s2_to_rejector_cm = s2_to_rejector_cm
        self.heartbeat_timeout_s = heartbeat_timeout_ms / 1000.0

        self.belt_running = True
        self.estop_active = False
        self.fault_reason: str | None = None
        self.last_heartbeat = time.monotonic()

        self._next_id = 1
        self.fifo: deque[SimItem] = deque()
        self.s1_count = 0
        self.s2_count = 0
        self.completed: list[SimItem] = []

    def heartbeat(self, now: float | None = None) -> None:
        self.last_heartbeat = now if now is not None else time.monotonic()

    def trigger_s1(self, now: float | None = None) -> int:
        """Simulate item crossing S1 break-beam sensor."""
        if not self.belt_running or self.estop_active:
            raise RuntimeError("Cannot trigger S1 while belt is stopped")
        t = now if now is not None else time.monotonic()
        item_id = self._next_id
        self._next_id += 1
        self.s1_count += 1
        self.fifo.append(SimItem(item_id=item_id, t_s1=t))
        return item_id

    def set_verdict(self, item_id: int, verdict: str, reason: str = "") -> bool:
        """Assign host verdict to an item in the FIFO."""
        for item in self.fifo:
            if item.item_id == item_id:
                item.verdict = verdict
                item.reason = reason
                return True
        return False

    def trigger_s2(self, now: float | None = None) -> SimItem | None:
        """Simulate item crossing S2 sensor before the rejector."""
        t = now if now is not None else time.monotonic()
        self.s2_count += 1
        if not self.fifo:
            # Item count mismatch: S2 saw an item not tracked from S1
            self.belt_running = False
            self.fault_reason = "ITEM_COUNT_MISMATCH_S2_EXTRA"
            return None
        item = self.fifo[0]
        item.t_s2 = t
        # Fail-closed: if verdict is still PENDING at S2, force REJECT
        if item.verdict == "PENDING":
            item.verdict = "REJECT"
            item.reason = "LATE_OR_MISSING_VERDICT"
        return item

    def step(self, now: float | None = None) -> list[SimItem]:
        """Advance simulation: check watchdog and fire rejector for due items."""
        t = now if now is not None else time.monotonic()
        if self.estop_active:
            self.belt_running = False
            return []
        if (t - self.last_heartbeat) > self.heartbeat_timeout_s:
            self.belt_running = False
            self.fault_reason = "HEARTBEAT_TIMEOUT"
            return []

        processed: list[SimItem] = []
        s2_to_rej_s = self.s2_to_rejector_cm / self.belt_speed_cm_s
        while self.fifo and self.fifo[0].t_s2 is not None:
            item = self.fifo[0]
            if (t - item.t_s2) >= s2_to_rej_s:
                self.fifo.popleft()
                item.rejected = item.verdict == "REJECT"
                self.completed.append(item)
                processed.append(item)
            else:
                break
        return processed

    def press_estop(self) -> None:
        self.estop_active = True
        self.belt_running = False
        self.fault_reason = "ESTOP_PRESSED"
