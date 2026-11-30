import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.modules.no_show import model_utils as m


def test_saved_evaluation_matches_model_and_test_partition():
    model = m.load_model()
    folder = Path(m.MODEL_PATH).parent
    metadata = json.loads((folder / "evaluation.json").read_text(encoding="utf-8"))
    assert metadata["model_sha256"] == hashlib.sha256(Path(m.MODEL_PATH).read_bytes()).hexdigest()
    data = pd.read_csv(folder / "synthetic_dataset.csv")
    test = data[data["split"] == "test"]
    from app.modules.no_show.training import FEATURES
    features = test[FEATURES]
    measured = float(np.mean(model.predict(features) == test["no_show"].to_numpy()))
    assert len(test) == metadata["test_rows"]
    assert measured == metadata["accuracy"] == m.get_model_accuracy()


def test_recommendation_uses_patient_inputs():
    low = m.build_recommendation({"sms_received": 1}, 20)
    followup = m.build_recommendation({"sms_received": 0, "days_waiting": 40, "previous_noshow": 2}, 80)
    assert "SMS" not in low
    assert "SMS" in followup and "30" in followup and "gelmeme" in followup


def test_dashboard_and_reports_render(client):
    client.post("/login", data={"username": "admin", "password": "123"})
    home = client.get("/")
    assert home.status_code == 200
    assert str(round(m.get_model_accuracy() * 100, 1)).encode() in home.data
    reports = client.get("/reports")
    assert reports.status_code == 200
    assert b"[12, 19, 11, 15, 23, 8, 4]" not in reports.data


def test_synthetic_probability_model_is_not_near_certain():
    prediction = m.predict_no_show({"age": 42, "sms_received": 0, "days_waiting": 45, "previous_noshow": 2})
    assert 0.05 < prediction["probability"] < 0.95
    metadata = json.loads((Path(m.MODEL_PATH).parent / "evaluation.json").read_text(encoding="utf-8"))
    assert metadata["label_generation"] == "synthetic_logistic_bernoulli_v3"
    assert metadata["brier_score"] < metadata["constant_baseline_brier"]


def test_history_and_waiting_sensitivity_within_supported_range():
    base = {"age": 45, "days_waiting": 6, "sms_received": 0}
    history = [m.predict_no_show(dict(base, previous_noshow=n))["probability"] for n in [0, 2, 4, 9, 10, 20]]
    assert history == sorted(history)
    assert history[4] > history[2] + .1
    short = m.predict_no_show(dict(base, previous_noshow=2))["probability"]
    long = m.predict_no_show(dict(base, days_waiting=180, previous_noshow=2))["probability"]
    sms = m.predict_no_show(dict(base, sms_received=1, previous_noshow=2))["probability"]
    assert long >= short >= sms


def test_dataset_has_calibration_and_full_history_coverage():
    data = pd.read_csv(Path(m.MODEL_PATH).parent / "synthetic_dataset.csv")
    assert set(data["split"]) == {"train", "calibration", "test"}
    assert data["previous_noshow"].max() == 20
    assert (data["previous_noshow"] >= 9).sum() > 1000
    assert data["days_waiting"].max() == 365
