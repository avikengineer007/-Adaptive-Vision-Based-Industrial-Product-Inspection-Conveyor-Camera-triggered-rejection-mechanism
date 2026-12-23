"""Drift monitoring and operator-approved recalibration with rollback."""

from collections import deque
from dataclasses import dataclass
import statistics


@dataclass(frozen=True)
class DriftStatus:
    drift_detected: bool
    reason: str
    proposed_threshold: float | None


class DriftMonitor:
    def __init__(
        self,
        baseline_mean: float,
        baseline_std: float,
        baseline_reject_rate: float,
        current_threshold: float,
        window_size: int = 100,
        score_shift_sigma: float = 2.0,
        reject_rate_delta_max: float = 0.05,
    ) -> None:
        self.baseline_mean = baseline_mean
        self.baseline_std = max(1e-4, baseline_std)
        self.baseline_reject_rate = baseline_reject_rate
        self.current_threshold = current_threshold
        self._history: list[float] = [current_threshold]
        self.window_size = window_size
        self.score_shift_sigma = score_shift_sigma
        self.reject_rate_delta_max = reject_rate_delta_max
        self._scores: deque[float] = deque(maxlen=window_size)
        self._rejects: deque[int] = deque(maxlen=window_size)

    def observe(self, score: float, rejected: bool) -> None:
        self._scores.append(score)
        self._rejects.append(1 if rejected else 0)

    def check_drift(self) -> DriftStatus:
        """Detect distribution shift; proposes new threshold but NEVER applies it automatically."""
        if len(self._scores) < min(20, self.window_size):
            return DriftStatus(False, "INSUFFICIENT_DATA", None)

        mean_s = statistics.mean(self._scores)
        rej_rate = sum(self._rejects) / len(self._rejects)
        z = abs(mean_s - self.baseline_mean) / self.baseline_std

        if z > self.score_shift_sigma:
            proposed = mean_s + 2.0 * self.baseline_std
            return DriftStatus(True, f"SCORE_SHIFT_Z={z:.2f}", proposed)
        if abs(rej_rate - self.baseline_reject_rate) > self.reject_rate_delta_max:
            proposed = mean_s + 2.0 * self.baseline_std
            return DriftStatus(True, f"REJECT_RATE_DELTA={rej_rate:.3f}", proposed)
        return DriftStatus(False, "OK", None)

    def apply_recalibration(self, new_threshold: float, operator_approved: bool) -> float:
        """Apply new threshold only when operator_approved=True."""
        if not operator_approved:
            raise PermissionError("Recalibration requires explicit operator approval")
        self._history.append(new_threshold)
        self.current_threshold = new_threshold
        return self.current_threshold

    def rollback(self) -> float:
        """Revert to the previous threshold."""
        if len(self._history) > 1:
            self._history.pop()
            self.current_threshold = self._history[-1]
        return self.current_threshold
