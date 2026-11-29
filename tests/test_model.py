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
    features = test.drop(columns=["no_show", "split"]).to_numpy()
    measured = float(np.mean(model.predict(features) == test["no_show"].to_numpy()))
    assert len(test) == 1000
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
    assert b"93.5" in home.data
    reports = client.get("/reports")
    assert reports.status_code == 200
    assert b"[12, 19, 11, 15, 23, 8, 4]" not in reports.data
