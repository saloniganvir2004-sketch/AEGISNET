"""Unit tests for Level 2B Predictive Fault Intelligence."""

from pathlib import Path

import numpy as np

from aegisnet.fault_detection import (
    FEATURE_NAMES,
    PredictiveFaultDetector,
    generate_telemetry_dataset,
)


def test_fault_detector_trains_evaluates_and_persists(tmp_path: Path) -> None:
    X, y_bin, y_labels = generate_telemetry_dataset(
        preset_name="mesh_core", n_normal=80, n_faulty=60, seed=42
    )
    assert X.shape == (140, len(FEATURE_NAMES))

    normal_idx = np.where(y_bin == 0)[0]
    fault_idx = np.where(y_bin == 1)[0]
    train_norm = X[normal_idx[:55]]
    train_all = np.concatenate([normal_idx[:55], fault_idx[:35]])
    test_all = np.concatenate([normal_idx[55:], fault_idx[35:]])

    detector = PredictiveFaultDetector(contamination=0.08, random_state=42)
    detector.fit_normal(train_norm)
    detector.fit_supervised(X[train_all], [y_labels[i] for i in train_all])

    report = detector.evaluate(X[test_all], y_bin[test_all], [y_labels[i] for i in test_all])
    assert 0.0 <= report.false_positive_rate <= 1.0
    assert 0.0 <= report.false_negative_rate <= 1.0
    assert report.recall >= 0.6
    assert report.tp + report.fp + report.tn + report.fn == len(test_all)
    assert report.multiclass_accuracy is not None

    model_file = tmp_path / "detector.joblib"
    detector.save(model_file)
    loaded = PredictiveFaultDetector.load(model_file)
    pred = loaded.predict_vector(X[test_all[-1]])
    assert pred.predicted_fault_type in {
        "normal",
        "congestion",
        "link_failure",
        "node_failure",
        "anomaly",
    }
