"""
app/modules/no_show/model_utils.py

LightGBM modelini yükler ve randevu kaçırma tahminleri üretir.

Eğer eğitilmiş model dosyası bulunamazsa, sistemi çalışır halde tutmak için
gerçekçi özelliklerle eğitilmiş bir yedek model otomatik olarak oluşturulur
ve kaydedilir. Üretim ortamında bu yedek model gerçek model dosyasıyla
değiştirilmelidir.
"""

import os
import pickle
import logging
import json
import hashlib
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Model dosyasının yolu
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
MODEL_PATH = os.path.join(BASE_DIR, "models", "lightgbm_model.pkl")

# Global model referansı (tek seferinde yüklenir)
_model = None

# Modelin ölçülmüş doğruluk oranı (0-1). Sadece gerçekten hesaplandığında
# doldurulur — dashboard'da rastgele/sabit bir "AI doğruluğu" sayısı
# göstermemek için None başlatılır.
_model_accuracy = None


def get_model_accuracy():
    """Modelin held-out test seti üzerindeki ölçülmüş doğruluğunu döndürür.

    Ölçüm, yalnızca evaluation.json içindeki model SHA-256 özeti mevcut
    dosyayla eşleşirse yüklenir. Sonuç sentetik demo test setine aittir.
    """
    global _model_accuracy
    if _model_accuracy is None:
        try:
            metadata = json.loads(_read_evaluation_metadata())
            with open(MODEL_PATH, "rb") as model_file:
                digest = hashlib.sha256(model_file.read()).hexdigest()
            if metadata["model_sha256"] == digest:
                _model_accuracy = metadata["accuracy"]
        except (OSError, ValueError, KeyError):
            pass
    return _model_accuracy


def _read_evaluation_metadata():
    with open(os.path.join(os.path.dirname(MODEL_PATH), "evaluation.json"), encoding="utf-8") as f:
        return f.read()


def _build_fallback_model():
    """Create a documented synthetic demo with separate calibration/test data."""
    global _model_accuracy
    try:
        from .training import train_synthetic_model
        model, metadata = train_synthetic_model(MODEL_PATH)
        _model_accuracy = metadata["accuracy"]
        return model
    except Exception:
        logger.exception("Sentetik model eğitilemedi.")
        return None


def load_model():
    """
    LightGBM modelini yükler. Model zaten yüklüyse önbellekten döner.
    """
    global _model
    if _model is not None:
        return _model

    if os.path.exists(MODEL_PATH):
        try:
            with open(MODEL_PATH, "rb") as f:
                _model = pickle.load(f)
            logger.info(f"Model başarıyla yüklendi: {MODEL_PATH}")
        except Exception as e:
            logger.error(f"Model yüklenemedi: {e}")
            _model = _build_fallback_model()
    else:
        _model = _build_fallback_model()

    return _model


def prepare_features(form_data: dict) -> np.ndarray:
    """
    Form verilerini modelin beklediği numpy dizisine dönüştürür.

    Beklenen form alanları:
        age            : int — Hasta yaşı
        scholarship    : 0/1 — Burs/sosyal yardım alıyor mu?
        hipertension   : 0/1 — Hipertansiyon var mı?
        diabetes       : 0/1 — Diyabet var mı?
        alcoholism     : 0/1 — Alkol bağımlılığı var mı?
        handcap        : 0/1 — Engel durumu
        sms_received   : 0/1 — SMS bildirimi gönderildi mi?
        days_waiting   : int — Randevu bekleme süresi (gün)
        previous_noshow: int — Daha önce kaç kez gelmedi?
    """
    features = [
        float(form_data.get("age", 30)),
        float(form_data.get("scholarship", 0)),
        float(form_data.get("hipertension", 0)),
        float(form_data.get("diabetes", 0)),
        float(form_data.get("alcoholism", 0)),
        float(form_data.get("handcap", 0)),
        float(form_data.get("sms_received", 0)),
        float(form_data.get("days_waiting", 0)),
        float(form_data.get("previous_noshow", 0)),
    ]
    from .training import FEATURES
    return pd.DataFrame([features], columns=FEATURES)


def build_recommendation(form_data, risk_score):
    """Model metni değil; risk ve girilen bilgilere bağlı operasyon kuralları."""
    actions = []
    if risk_score <= 30:
        actions.append("Standart randevu takibi önerilir.")
    else:
        actions.append("Personelin randevu teyidi için hastayla iletişime geçmesi önerilir.")
    if float(form_data.get("sms_received", 0)) == 0:
        actions.append("SMS hatırlatması gönderilmemiş; personel tarafından gönderilmesi değerlendirilebilir.")
    if float(form_data.get("days_waiting", 0)) > 30:
        actions.append("Bekleme süresi 30 günü aşıyor; randevu tarihi yeniden teyit edilebilir.")
    if float(form_data.get("previous_noshow", 0)) > 0:
        actions.append("Önceki gelmeme kaydı nedeniyle katılım engelleri sorulabilir.")
    return " ".join(actions)


def predict_no_show(form_data: dict) -> dict:
    """
    Randevu kaçırma tahminini döndürür.

    Returns:
        dict: {
            "prediction": int (0 veya 1),
            "probability": float (0.0 - 1.0),
            "risk_score": float (0 - 100),
            "risk_level": str ("Düşük" / "Orta" / "Yüksek"),
            "risk_color": str ("success" / "warning" / "danger"),
        }
    """
    model = load_model()
    if model is None:
        return {
            "prediction": 0,
            "probability": 0.0,
            "risk_score": 0.0,
            "risk_level": "Bilinmiyor",
            "risk_color": "secondary",
            "error": "Model yüklenemedi.",
        }

    X = prepare_features(form_data)

    prediction = int(model.predict(X)[0])
    probability = float(model.predict_proba(X)[0][1])
    risk_score = round(probability * 100, 1)

    # Risk seviyesi ve renk sınıflandırması
    if risk_score <= 30:
        risk_level = "Düşük Risk"
        risk_color = "success"
    elif risk_score <= 70:
        risk_level = "Orta Risk"
        risk_color = "warning"
    else:
        risk_level = "Yüksek Risk"
        risk_color = "danger"

    return {
        "prediction": prediction,
        "probability": probability,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "risk_color": risk_color,
        "recommendation": build_recommendation(form_data, risk_score),
        "recommendation_source": "Kural tabanlı: risk, SMS, bekleme süresi ve geçmiş kayıtlar",

    }
