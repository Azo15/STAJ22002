"""Reproducible synthetic simulation; coefficients are assumptions, not clinical estimates."""
import hashlib
import json
import pickle
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
                             confusion_matrix, brier_score_loss, log_loss,
                             roc_auc_score, average_precision_score)
from sklearn.model_selection import train_test_split

FEATURES = ["age", "scholarship", "hipertension", "diabetes", "alcoholism",
            "handcap", "sms_received", "days_waiting", "previous_noshow"]
VERSION = "synthetic_logistic_bernoulli_v3"


def generate_dataset(n_samples=60000, seed=42):
    rng = np.random.default_rng(seed)
    # Short waits and zero history are common; include explicit long-tail coverage.
    age = np.clip(np.rint(rng.beta(1.6, 2.2, n_samples) * 100), 0, 100)
    tail = rng.random(n_samples) < 0.05
    age[tail] = rng.integers(0, 121, tail.sum())
    waiting = np.clip(np.rint(rng.exponential(18, n_samples)), 0, 365)
    tail = rng.random(n_samples) < 0.15
    waiting[tail] = rng.integers(0, 366, tail.sum())
    history = np.minimum(rng.negative_binomial(1, .60, n_samples), 20)
    tail = rng.random(n_samples) < 0.12
    history[tail] = rng.integers(0, 21, tail.sum())
    scholarship = rng.binomial(1, .12, n_samples)
    hypertension = rng.binomial(1, 1 / (1 + np.exp(-(-4 + .055 * age))))
    diabetes = rng.binomial(1, 1 / (1 + np.exp(-(-4.5 + .045 * age))))
    alcohol = rng.binomial(1, np.where(age >= 18, .035, .001))
    disability = rng.binomial(1, .025, n_samples)
    sms = rng.binomial(1, .65, n_samples)
    # Illustrative assumptions: continuous history and lead-time effects.
    # Medical conditions/disability carry NO arbitrary direct risk penalty.
    logits = (-2.55 + .31 * history + .65 * np.log1p(waiting / 14)
              - .50 * sms + .25 * ((age >= 15) & (age <= 35)))
    # Unobserved access/scheduling variation creates irreducible uncertainty.
    logits += rng.normal(0, .55, n_samples)
    probability = 1 / (1 + np.exp(-logits))
    frame = pd.DataFrame(np.column_stack([age, scholarship, hypertension, diabetes,
        alcohol, disability, sms, waiting, history]), columns=FEATURES).astype(int)
    frame["no_show"] = rng.binomial(1, probability)
    return frame


def train_synthetic_model(model_path):
    path = Path(model_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = generate_dataset()
    train_idx, remainder = train_test_split(frame.index, test_size=.4,
        random_state=42, stratify=frame.no_show)
    calibration_idx, test_idx = train_test_split(remainder, test_size=.5,
        random_state=43, stratify=frame.loc[remainder, "no_show"])
    base = lgb.LGBMClassifier(n_estimators=250, learning_rate=.04, max_depth=4,
        num_leaves=15, min_child_samples=150, reg_lambda=10, n_jobs=2,
        monotone_constraints=[0, 0, 0, 0, 0, 0, -1, 1, 1],
        random_state=42, verbose=-1)
    base.fit(frame.loc[train_idx, FEATURES], frame.loc[train_idx, "no_show"])
    # Calibration uses its own partition; test outcomes are never used for fitting.
    try:
        from sklearn.frozen import FrozenEstimator
        model = CalibratedClassifierCV(FrozenEstimator(base), method="sigmoid")
    except ImportError:  # Compatibility with scikit-learn 1.4/1.5.
        model = CalibratedClassifierCV(base, method="sigmoid", cv="prefit")
    model.fit(frame.loc[calibration_idx, FEATURES], frame.loc[calibration_idx, "no_show"])
    X_test = frame.loc[test_idx, FEATURES]
    y_test = frame.loc[test_idx, "no_show"]
    probability = model.predict_proba(X_test)[:, 1]
    predicted = model.predict(X_test)
    baseline = float(frame.loc[train_idx, "no_show"].mean())
    positive_rate = float(y_test.mean())
    reliability = []
    for lower in np.arange(0, 1, .1):
        selected = (probability >= lower) & (probability < lower + .1)
        if selected.any():
            reliability.append({"lower": round(float(lower), 1), "count": int(selected.sum()),
                "mean_prediction": float(probability[selected].mean()),
                "observed_rate": float(y_test.to_numpy()[selected].mean())})
    metadata = {
        "source": "synthetic_demo", "label_generation": VERSION, "seed": 42,
        "rows": len(frame), "train_rows": len(train_idx),
        "calibration_rows": len(calibration_idx), "test_rows": len(test_idx),
        "accuracy": float(accuracy_score(y_test, predicted)),
        "precision": float(precision_score(y_test, predicted, zero_division=0)),
        "recall": float(recall_score(y_test, predicted, zero_division=0)),
        "f1": float(f1_score(y_test, predicted, zero_division=0)),
        "confusion_matrix": confusion_matrix(y_test, predicted).tolist(),
        "roc_auc": float(roc_auc_score(y_test, probability)),
        "average_precision": float(average_precision_score(y_test, probability)),
        "test_positive_rate": positive_rate,
        "majority_baseline_accuracy": max(positive_rate, 1 - positive_rate),
        "brier_score": float(brier_score_loss(y_test, probability)),
        "constant_baseline_brier": float(brier_score_loss(y_test, np.full(len(y_test), baseline))),
        "log_loss": float(log_loss(y_test, probability)),
        "calibration": "sigmoid on separate synthetic calibration partition",
        "reliability_bins": reliability,
        "feature_ranges": {name: [int(frame[name].min()), int(frame[name].max())] for name in FEATURES},
        "assumptions": "Hypothetical distributions and coefficients, not fitted to real patient data. Health conditions and disability have no direct risk penalty. History and waiting are monotone increasing; SMS is decreasing by design, not a causal finding.",
        "reference": "https://doi.org/10.1016/j.healthpol.2018.02.002",
        "note": "Synthetic simulation only; not validated on real patients.",
    }
    frame["split"] = "train"
    frame.loc[calibration_idx, "split"] = "calibration"
    frame.loc[test_idx, "split"] = "test"
    frame.to_csv(path.parent / "synthetic_dataset.csv", index=False)
    with path.open("wb") as handle:
        pickle.dump(model, handle)
    metadata["model_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (path.parent / "evaluation.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    return model, metadata
