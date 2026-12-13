"""Model performance, output drift, calibration, and silent failure monitoring."""

from backend.engines.monitoring.calibration import evaluate_calibration
from backend.engines.monitoring.comparator import compare_performance
from backend.engines.monitoring.confidence import (
    ConfidenceExtractionResult,
    compute_predicted_class_confidence,
    encode_binary_labels,
)
from backend.engines.monitoring.monitor import ModelMonitor, detect_monitoring_capabilities
from backend.engines.monitoring.performance import (
    compute_binary_log_loss,
    compute_brier_score,
    evaluate_performance,
)
from backend.engines.monitoring.prediction_drift import evaluate_model_output_drift
from backend.engines.monitoring.silent_failures import detect_silent_failures

__all__ = [
    "ConfidenceExtractionResult",
    "ModelMonitor",
    "compare_performance",
    "compute_binary_log_loss",
    "compute_brier_score",
    "compute_predicted_class_confidence",
    "detect_monitoring_capabilities",
    "detect_silent_failures",
    "encode_binary_labels",
    "evaluate_calibration",
    "evaluate_model_output_drift",
    "evaluate_performance",
]
