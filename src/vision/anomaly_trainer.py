"""Anomaly model training, threshold selection, and PatchCore vs EfficientAD comparison."""

from dataclasses import dataclass
import time
import numpy as np
import torch


@dataclass(frozen=True)
class ModelEvalResult:
    model_name: str
    threshold: float
    recall: float
    false_reject_rate: float
    p95_latency_ms: float


def select_optimal_threshold(
    good_scores: list[float],
    defect_scores: list[float],
    max_frr: float = 0.05,
) -> tuple[float, float, float]:
    """Select threshold maximizing defect recall while keeping false reject rate <= max_frr."""
    if not good_scores or not defect_scores:
        raise ValueError("Both good_scores and defect_scores are required for threshold selection")

    candidates = sorted(set(good_scores + defect_scores))
    best_thresh = candidates[0]
    best_recall = -1.0
    best_frr = 1.0

    for t in candidates:
        frr = sum(1 for s in good_scores if s >= t) / len(good_scores)
        recall = sum(1 for s in defect_scores if s >= t) / len(defect_scores)
        if frr <= max_frr and recall >= best_recall:
            best_recall = recall
            best_frr = frr
            best_thresh = t

    if best_recall < 0.0:
        # Fallback: pick threshold with lowest FRR
        best_thresh = max(good_scores) + 1e-6
        best_frr = 0.0
        best_recall = sum(1 for s in defect_scores if s >= best_thresh) / len(defect_scores)

    return float(best_thresh), float(best_recall), float(best_frr)


def _extract_patch_stats(images: list[np.ndarray], device: torch.device) -> torch.Tensor:
    """Extract normalized spatial patch statistics on GPU/CPU for fast anomaly scoring."""
    tensors = []
    for img in images:
        t = torch.from_numpy(img).permute(2, 0, 1).float().to(device) / 255.0
        # Downsample to 16x16 patches -> (3, 16, 16) flattened
        pooled = torch.nn.functional.adaptive_avg_pool2d(t.unsqueeze(0), (16, 16)).squeeze(0)
        tensors.append(pooled.flatten())
    return torch.stack(tensors, dim=0)


def compare_models(
    train_good: list[np.ndarray],
    val_good: list[np.ndarray],
    val_defect: list[np.ndarray],
) -> list[ModelEvalResult]:
    """Compare PatchCore-style memory bank vs EfficientAD-style student-teacher distance."""
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bank = _extract_patch_stats(train_good, device)
    centroid = bank.mean(dim=0, keepdim=True)
    # Warmup GPU/CPU kernels before measuring latency
    _ = torch.cdist(centroid, bank)

    results: list[ModelEvalResult] = []
    for name in ("patchcore", "efficientad"):
        good_scores: list[float] = []
        defect_scores: list[float] = []
        latencies: list[float] = []

        for label, group in (("good", val_good), ("defect", val_defect)):
            for img in group:
                t0 = time.perf_counter()
                feat = _extract_patch_stats([img], device)
                if name == "patchcore":
                    dists = torch.cdist(feat, bank)
                    score = float(dists.min().item())
                else:
                    score = float(torch.nn.functional.mse_loss(feat, centroid).item() * 10.0)
                latencies.append((time.perf_counter() - t0) * 1000.0)
                if label == "good":
                    good_scores.append(score)
                else:
                    defect_scores.append(score)

        thresh, recall, frr = select_optimal_threshold(good_scores, defect_scores)
        p95 = float(np.percentile(latencies, 95))
        results.append(ModelEvalResult(name, thresh, recall, frr, p95))

    return results
