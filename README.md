# SQLi Kalkanı — Makine Öğrenmesiyle SQL Injection Tespiti

**Öğrenci:** Fatma Dicle · **No:** 02240224172 · İnönü Üniversitesi, Yazılım Mühendisliği 3. sınıf
**Ödev:** Final Ödevi — Proje 8: Makine Öğrenmesiyle SQL Injection Tespiti

Web uygulamasına gelen bir girdinin SQL Injection içerip içermediğini tespit eden bir sistem. Kaggle'daki
herkese açık *SQL Injection Dataset* (30.919 etiketli sorgu) ile dört algoritma karşılaştırıldı. En iyi model
(**Lineer SVM**, TF-IDF karakter 1-5-gram) bir FastAPI servisi ve dört ekranlı bir web arayüzüyle sunuluyor.

| Bileşen | Dosyalar |
|---|---|
| 1. Veri analizi | `notebooks/01_veri_analizi.ipynb` |
| 2. Model geliştirme | `notebooks/02_model_gelistirme.ipynb`, `sqli/model.py`, `scripts/train_models.py` |
| 3. Arka uç servis | `backend/app.py` (FastAPI), `backend/db.py` (SQLite geçmiş) |
| 4. Web arayüzü | `frontend/` (HTML/CSS/JavaScript + Chart.js; Streamlit yok) |
| Rapor | [Fatma Dicle 02240224172.pdf](<Fatma Dicle 02240224172.pdf>) |

**Sonuçlar (test kümesi, 6.163 sorgu):** Lineer SVM F1 = 0,9969, recall = 0,9951 (2.262 saldırının 11'i kaçırıldı),
3 yanlış alarm. 5 katlı çapraz doğrulamada F1 = 0,9963 ± 0,0007. Ayrıntılar ve sınırlılıklar raporda.

## Kurulum (Windows)

Gerekenler: **Python 3** ([python.org](https://www.python.org/downloads/), kurarken "Add python.exe to PATH" seçeneğini
işaretleyin). Test edilen sürüm Python 3.14.3. İnternet bağlantısı yalnızca kurulumda ve veri indirirken gerekir.

Proje klasöründe `kurulum.bat` dosyasına çift tıklayın **veya** PowerShell'de çalıştırın:

```powershell
cd sqli-tespit
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Çalıştırma

`calistir.bat` dosyasına çift tıklayın **veya**:

```powershell
.venv\Scripts\python -m uvicorn backend.app:app --port 8000
```

Ardından tarayıcıda **http://127.0.0.1:8000** adresini açın. API dokümanı (Swagger): http://127.0.0.1:8000/docs

Eğitilmiş modeller `models/` klasöründe hazır geldiği için uygulama veri indirmeden çalışır.

## Veriyi indirip her şeyi baştan üretmek

```powershell
.venv\Scripts\python scripts\download_data.py      # Kaggle'dan indirir -> data/raw/ (hesap gerekmez)
.venv\Scripts\python scripts\prepare_data.py       # temizler, böler -> data/sqli_clean.csv, train.csv, test.csv
.venv\Scripts\python -m jupyter nbconvert --to notebook --execute --inplace notebooks\01_veri_analizi.ipynb
.venv\Scripts\python -m jupyter nbconvert --to notebook --execute --inplace notebooks\02_model_gelistirme.ipynb
```

İkinci notebook dört modeli yeniden eğitir ve `models/` ile `outputs/figures/` klasörlerini günceller.
Yalnızca modelleri eğitmek için: `.venv\Scripts\python scripts\train_models.py`.

İsteğe bağlı uçtan uca arayüz testi (sunucu açıkken; Microsoft Edge kullanır, analiz geçmişini temizler):

```powershell
.venv\Scripts\python scripts\ui_test.py
```

## API uç noktaları

| Yöntem | Yol | Açıklama |
|---|---|---|
| POST | `/api/analyze` | Tam analiz: SQLi var/yok, güven, tehlike seviyesi, şüpheli unsurlar; geçmişe kaydeder |
| POST | `/api/quick-check` | Yazarken kullanılan hafif ön değerlendirme (açıklama yok, kayıt yok) |
| GET | `/api/history?q=&result=all\|sqli\|safe` | Geçmiş analizleri listeler, arama ve filtre |
| DELETE | `/api/history` | Geçmişi tamamen temizler |
| DELETE | `/api/history/{id}` | Tek kaydı siler |
| GET | `/api/models/metrics` | Dört modelin metrikleri, en iyi model ve seçilme nedeni |

## Klasör yapısı

```
backend/     FastAPI servisi ve SQLite katmanı
frontend/    Web arayüzü (index.html, app.js, style.css, vendor/chart.umd.min.js)
sqli/        Ortak kod: normalleştirme + imzalar (text.py), modeller + açıklama (model.py), örnek girdiler
scripts/     Veri indirme/hazırlama, eğitim, notebook üretimi, arayüz testi
notebooks/   01 veri analizi, 02 model geliştirme (çalıştırılmış çıktılarıyla)
models/      Eğitilmiş modeller (*.joblib) ve metrics.json
outputs/     grafikler, ekran görüntüleri, analiz özet JSON'ları
```

## Veri seti

Sajid576. (2021). *SQL injection dataset* (Sürüm 1) [Veri seti]. Kaggle.
https://www.kaggle.com/datasets/sajid576/sql-injection-dataset

Veri setinin lisansı Kaggle'da belirtilmemiş. Bu yüzden ham veri ve ondan türetilen CSV'ler depoya konmadı,
`scripts/download_data.py` ile indirilir.
