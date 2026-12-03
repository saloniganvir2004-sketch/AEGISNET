"""Predictive Fault Intelligence using Isolation Forest and optional supervised classifier."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
from pydantic import BaseModel, Field
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from aegisnet.core.logging import get_logger
from aegisnet.fault_detection.features import FEATURE_NAMES, extract_features
from aegisnet.monitoring.health import NetworkHealthSnapshot

logger = get_logger("fault_detection.detector")


class AnomalyPrediction(BaseModel):
    """Single telemetry evaluation outcome."""

    is_anomaly: bool
    anomaly_score: float
    predicted_fault_type: str
    confidence: float
    features: dict[str, float] = Field(default_factory=dict)


class DetectionEvaluationReport(BaseModel):
    """Honest binary & multiclass classification evaluation metrics."""

    accuracy: float
    precision: float
    recall: float
    f1_score: float
    roc_auc: float | None = None
    false_positive_rate: float
    false_negative_rate: float
    tp: int
    fp: int
    tn: int
    fn: int
    support_normal: int
    support_anomaly: int
    multiclass_accuracy: float | None = None


class PredictiveFaultDetector:
    """Combines unsupervised Isolation Forest anomaly detection with optional supervised fault typing."""

    def __init__(self, contamination: float = 0.08, random_state: int = 42) -> None:
        self.contamination = contamination
        self.random_state = random_state
        self.unsupervised_pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "iso_forest",
                    IsolationForest(
                        n_estimators=150,
                        contamination=contamination,
                        random_state=random_state,
                    ),
                ),
            ]
        )
        self.supervised_pipeline: Pipeline | None = None
        self.is_fitted: bool = False

    def fit_normal(self, X_normal: np.ndarray) -> PredictiveFaultDetector:
        """Train the Isolation Forest exclusively on normal-operation telemetry."""
        if X_normal.ndim != 2 or X_normal.shape[0] < 10:
            raise ValueError("Expected at least 10 normal samples of shape (N, F).")
        self.unsupervised_pipeline.fit(X_normal)
        self.is_fitted = True
        logger.info(
            "Fitted IsolationForest on normal telemetry",
            extra={"context": {"samples": int(X_normal.shape[0])}},
        )
        return self

    def fit_supervised(self, X: np.ndarray, y_labels: list[str]) -> PredictiveFaultDetector:
        """Optionally fit a supervised classifier when labeled fault episodes exist."""
        if len(set(y_labels)) < 2:
            raise ValueError("Supervised training requires at least 2 distinct class labels.")
        clf = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "rf",
                    RandomForestClassifier(
                        n_estimators=120,
                        random_state=self.random_state,
                        class_weight="balanced",
                    ),
                ),
            ]
        )
        clf.fit(X, y_labels)
        self.supervised_pipeline = clf
        logger.info(
            "Fitted supervised fault classifier",
            extra={"context": {"samples": int(X.shape[0]), "classes": len(set(y_labels))}},
        )
        return self

    def predict_vector(self, x: np.ndarray) -> AnomalyPrediction:
        """Score a single 1D feature vector."""
        if not self.is_fitted:
            raise RuntimeError("PredictiveFaultDetector must be fitted before prediction.")
        vec = x.reshape(1, -1)
        raw_pred = int(self.unsupervised_pipeline.predict(vec)[0])  # 1 = normal, -1 = anomaly
        # Higher decision_function => more normal; invert so higher => more anomalous
        normality_score = float(self.unsupervised_pipeline.decision_function(vec)[0])
        anomaly_score = round(-normality_score, 5)
        is_anomaly = raw_pred == -1

        predicted_type = "anomaly" if is_anomaly else "normal"
        confidence = min(1.0, max(0.5, 0.5 + abs(normality_score)))

        if self.supervised_pipeline is not None:
            probs = self.supervised_pipeline.predict_proba(vec)[0]
            classes = list(self.supervised_pipeline.classes_)
            best_idx = int(np.argmax(probs))
            sup_label = str(classes[best_idx])
            sup_conf = float(probs[best_idx])
            if sup_label != "normal" and sup_conf >= 0.5:
                is_anomaly = True
                predicted_type = sup_label
                confidence = round(sup_conf, 4)
            elif not is_anomaly:
                predicted_type = sup_label
                confidence = round(sup_conf, 4)

        feat_dict = {
            name: round(float(val), 4) for name, val in zip(FEATURE_NAMES, x, strict=False)
        }
        return AnomalyPrediction(
            is_anomaly=is_anomaly,
            anomaly_score=anomaly_score,
            predicted_fault_type=predicted_type,
            confidence=round(float(confidence), 4),
            features=feat_dict,
        )

    def detect_snapshot(
        self,
        snapshot: NetworkHealthSnapshot,
        previous: NetworkHealthSnapshot | None = None,
    ) -> AnomalyPrediction:
        """Extract features from a NetworkHealthSnapshot and run anomaly prediction."""
        x = extract_features(snapshot, previous)
        return self.predict_vector(x)

    def evaluate(
        self,
        X_test: np.ndarray,
        y_binary_test: np.ndarray,
        y_labels_test: list[str] | None = None,
    ) -> DetectionEvaluationReport:
        """Evaluate detector performance with full confusion matrix and FPR/FNR reporting."""
        if not self.is_fitted:
            raise RuntimeError("PredictiveFaultDetector must be fitted before evaluation.")

        preds_raw = self.unsupervised_pipeline.predict(X_test)
        y_pred_binary = np.where(preds_raw == -1, 1, 0)
        scores = -self.unsupervised_pipeline.decision_function(X_test)

        cm = confusion_matrix(y_binary_test, y_pred_binary, labels=[0, 1])
        tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
        fpr = round(fp / (fp + tn), 4) if (fp + tn) > 0 else 0.0
        fnr = round(fn / (fn + tp), 4) if (fn + tp) > 0 else 0.0

        roc: float | None = None
        if len(np.unique(y_binary_test)) == 2:
            roc = round(float(roc_auc_score(y_binary_test, scores)), 4)

        multiclass_acc: float | None = None
        if self.supervised_pipeline is not None and y_labels_test is not None:
            sup_preds = self.supervised_pipeline.predict(X_test)
            multiclass_acc = round(float(accuracy_score(y_labels_test, sup_preds)), 4)

        return DetectionEvaluationReport(
            accuracy=round(float(accuracy_score(y_binary_test, y_pred_binary)), 4),
            precision=round(
                float(precision_score(y_binary_test, y_pred_binary, zero_division=0)), 4
            ),
            recall=round(float(recall_score(y_binary_test, y_pred_binary, zero_division=0)), 4),
            f1_score=round(float(f1_score(y_binary_test, y_pred_binary, zero_division=0)), 4),
            roc_auc=roc,
            false_positive_rate=fpr,
            false_negative_rate=fnr,
            tp=tp,
            fp=fp,
            tn=tn,
            fn=fn,
            support_normal=int(np.sum(y_binary_test == 0)),
            support_anomaly=int(np.sum(y_binary_test == 1)),
            multiclass_accuracy=multiclass_acc,
        )

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "contamination": self.contamination,
            "random_state": self.random_state,
            "unsupervised_pipeline": self.unsupervised_pipeline,
            "supervised_pipeline": self.supervised_pipeline,
            "is_fitted": self.is_fitted,
        }
        joblib.dump(payload, path)
        return path

    @classmethod
    def load(cls, path: Path) -> PredictiveFaultDetector:
        payload = joblib.load(path)
        detector = cls(
            contamination=payload["contamination"],
            random_state=payload["random_state"],
        )
        detector.unsupervised_pipeline = payload["unsupervised_pipeline"]
        detector.supervised_pipeline = payload["supervised_pipeline"]
        detector.is_fitted = payload["is_fitted"]
        return detector
