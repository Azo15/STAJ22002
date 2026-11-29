# Model ve veri kaynağı

Mevcut model sentetik demo verisinden yeniden eğitilmiştir. Gerçek hasta verisi kullanılmamıştır.

- `synthetic_dataset.csv`: 5000 kayıt, 9 girdi, `no_show` etiketi ve `split` (train/test).
- Eğitim: 4000 kayıt. Test: 1000 kayıt. Seed: 42, stratified %80/%20 ayrım.
- `evaluation.json`: accuracy, precision, recall, F1, confusion matrix ve model SHA-256 özeti.
- `archive/original_lightgbm_model.pkl`: değiştirilmeden önceki model; eğitim kaynağı doğrulanamadı.

Veri üretimi ve eğitim: `app/modules/no_show/model_utils.py` içindeki `_build_fallback_model()`.
Etiketler bekleme süresi, SMS, sosyal yardım, önceki gelmeme ve yaş kurallarına rastgele gürültü eklenerek oluşturulur. Bu nedenle test başarısı gerçek hastalara genellenemez. Testte çoğunluk sınıfı 894/1000 olduğundan yalnızca accuracy yeterli değildir; diğer metrikler değerlendirme dosyasındadır.

Doğruluk uygulama yeniden başlatılınca dosyadan okunur, model özeti eşleşmezse gösterilmez.
Eski veritabanı tahminleri önceki modele ait olabilir; yeniden hesaplanmadı.
Öneriler LLM çıktısı değildir; risk ve form alanlarına bağlı backend kurallarıdır.
