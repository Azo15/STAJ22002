# Sentetik no-show demo modeli — v3

Bu model gerçek hasta verisiyle eğitilmedi. Gerçek hasta olasılığı veya klinik doğrulama iddiası yoktur.

## Tekrarlanabilir veri ve eğitim

Kod: `app/modules/no_show/training.py`, `generate_dataset()` ve `train_synthetic_model()`.
Seed 42; toplam 60.000 kayıt: 36.000 eğitim, 12.000 olasılık kalibrasyonu, 12.000 bağımsız test.
`synthetic_dataset.csv` içinde 9 özellik, `no_show` etiketi ve ayrık `split` alanı bulunur.

Yaş beta dağılımı ve uç yaş örnekleri; bekleme üstel dağılım ve 0–365 gün kuyruğu;
önceki gelmeme negatif binom dağılımı ve 0–20 tam aralık örneklerinden üretilir.
Hipertansiyon/diyabet olasılıkları simülasyonda yaşla ilişkilidir. Bunlar ölçülmüş hastane dağılımları değildir.

Etiket olasılığı sigmoid(-2.55 + 0.31*geçmiş + 0.65*log(1+bekleme/14)
-0.50*SMS +0.25*(15<=yaş<=35) + Normal(0,0.55)) varsayımıyla üretilir.
Her kayıt Bernoulli örneklemesiyle gelir/gelmez etiketi alır. Etikette eşik kuralı kullanılmaz.
Sağlık durumlarına, engelliliğe ve sosyal yardıma doğrudan keyfî risk cezası verilmez.
Dolayısıyla her kutucuğun her vakada sonucu değiştirmesi beklenmez.

Literatür yalnızca değişken seçiminde yönlendiricidir:
https://doi.org/10.1016/j.healthpol.2018.02.002
Bekleme ve geçmiş devamsızlık sık incelenen etkenlerdir. Yukarıdaki katsayılar bu çalışmadan
alınmamıştır; simülasyon varsayımıdır. Gerçeğe benzer veri üretmek doğrulanmış gerçek veri üretmek değildir.

LightGBM'de geçmiş ve bekleme için artan, SMS için azalan monotonluk varsayımı kullanılır.
Bu bir tasarım varsayımıdır; SMS'in nedensel etkisini kanıtlamaz.
Olasılıklar yalnızca ayrı sentetik kalibrasyon bölümünde sigmoid yöntemiyle kalibre edilir.
Test bölümü eğitim/kalibrasyona katılmaz. Gerçek dünyada kalibrasyon bilinmiyor.

## Ölçümler

Test doğruluğu: %84.19; çoğunluk sınıfı tabanı: %79.42.
ROC-AUC yaklaşık 0.760; recall yaklaşık %32.35.
Brier yaklaşık 0.1246; sabit olasılık tabanı yaklaşık 0.1635 (küçük daha iyi).
Tüm metrikler, kalibrasyon dilimleri, girdi aralıkları ve model SHA-256 özeti `evaluation.json` içindedir.
Accuracy tek başına yeterli değildir. Bunlar sentetik test ölçümleridir, gerçek hasta başarısı değildir.

## Kullanılan dosyalar

- `lightgbm_model.pkl`: uygulamanın yüklediği güncel v3 model.
- `synthetic_dataset.csv`: güncel modelin 60.000 satırlık eğitim/kalibrasyon/test verisi.
- `evaluation.json`: bu modelin özeti, metrikleri ve doğrulama hash'i.
- `README.md`: veri üretimi ve model açıklamaları.

Eski model/veri kopyaları temizlendi; gerekirse Git geçmişinden alınabilir.
Veritabanındaki eski tahminler tekrar hesaplanmaz;
önceki sürüm sonuçlarıyla güncel sonuçlar farklı olabilir. Yeni model için yeniden tahmin oluşturun.
Canlı operasyon önerileri harici LLM'den gelir; API başarısızsa kural tabanlı yedek kullanılır.
LLM LightGBM skorunu değiştirmez. Statik demo dışa aktarımı yalnızca kural tabanlı önerileri kullanır.
