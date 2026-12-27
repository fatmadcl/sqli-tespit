"""notebooks/02_model_gelistirme.ipynb dosyasını üretir."""
from pathlib import Path
import nbformat as nbf

ROOT = Path(__file__).resolve().parent.parent
nb = nbf.v4.new_notebook(); C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# 2. Model Geliştirme ve Karşılaştırma

**Girdi:** `scripts/prepare_data.py` ile üretilen `data/train.csv` (%80) ve `data/test.csv` (%20). Bölme stratified, `random_state=42`.

**Özellik çıkarımı:** `normalize()` (küçük harf, boşluk sadeleştirme, noktalama çevresindeki boşlukları silme) → TF-IDF **karakter 1-5-gram** (`min_df=2`, `sublinear_tf`).
Karakter n-gram seçilmesinin nedeni şu: SQLi'yi ayıran sinyaller çoğunlukla kelime değil sembol dizileri (`'--`, `' or`, `1=1`, `0x`). Ayrıca karakter n-gramlar yazım ve büyük/küçük harf oyunlarına karşı daha dayanıklı.

**Algoritmalar:** Lojistik Regresyon, Lineer SVM (sigmoid kalibrasyonlu), Multinomial Naive Bayes, Random Forest.""")

code("""import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, seaborn as sns
%matplotlib inline
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import joblib
from sklearn.metrics import roc_curve, precision_recall_curve, confusion_matrix
from sqli.model import build_models, evaluate, ngram_weights, MODEL_NAMES, _lower
from sqli.text import normalize
from sqli.examples import EXAMPLES
import train_models
FIG = ROOT / "outputs" / "figures"; FIG.mkdir(parents=True, exist_ok=True)
sns.set_theme(style="whitegrid")
train = pd.read_csv(ROOT/"data"/"train.csv"); test = pd.read_csv(ROOT/"data"/"test.csv")
print("eğitim:", train.shape, train.Label.value_counts().to_dict(), "| test:", test.shape, test.Label.value_counts().to_dict())""")

md("## 2.1 Eğitim: 5 katlı çapraz doğrulama + test değerlendirmesi\n`scripts/train_models.py` içindeki `run()` çağrılır. Bu fonksiyon dört modeli eğitir, `models/` klasörüne kaydeder ve `models/metrics.json` dosyasını yazar.")
code("""M = train_models.run()
R = M["models"]""")

md("## 2.2 Karşılaştırma tablosu")
code("""rows = []
for k, r in R.items():
    t = r["test"]
    rows.append({"Model": r["name"], "CV F1 (ort±std)": f"{r['cv']['f1']['mean']:.4f} ± {r['cv']['f1']['std']:.4f}",
                 "Accuracy": t["accuracy"], "Precision": t["precision"], "Recall": t["recall"], "F1": t["f1"],
                 "ROC-AUC": t["roc_auc"], "PR-AUC": t["pr_auc"], "FP": t["fp"], "FN": t["fn"],
                 "Eğitim (s)": r["fit_seconds"], "Gecikme (ms/sorgu)": r["latency_ms"], "Boyut (MB)": r["model_mb"]})
tbl = pd.DataFrame(rows).set_index("Model")
display(tbl.style.format(precision=4).format({"Eğitim (s)": "{:.1f}", "Gecikme (ms/sorgu)": "{:.2f}", "Boyut (MB)": "{:.1f}"}))
print("En iyi model:", M["best_model"]); print(M["best_reason"])""")

md("## 2.3 Grafikler")
code("""keys = list(R); names = [R[k]["name"] for k in keys]
mets = ["precision", "recall", "f1", "pr_auc"]
fig, ax = plt.subplots(figsize=(10, 4))
w = 0.2; x = np.arange(len(keys))
for i, m in enumerate(mets):
    b = ax.bar(x + (i-1.5)*w, [R[k]["test"][m] for k in keys], w, label=m.upper().replace("_","-"))
ax.set_xticks(x, names); ax.set_ylim(0.85, 1.005); ax.set_ylabel("Skor (test)"); ax.legend(ncol=4, loc="lower right")
ax.set_title("Test kümesi metrikleri (y ekseni 0,85'ten başlar)")
fig.tight_layout(); fig.savefig(FIG/"model_metrikler.png", dpi=150); plt.show()

fig, ax = plt.subplots(figsize=(7, 3.6))
cvm = [R[k]["cv"]["f1"]["mean"] for k in keys]; cvs = [R[k]["cv"]["f1"]["std"] for k in keys]
ax.errorbar(names, cvm, yerr=cvs, fmt="o", capsize=6, color="#264653")
for i, (m, s) in enumerate(zip(cvm, cvs)): ax.annotate(f"{m:.4f}", (i, m), textcoords="offset points", xytext=(10, -3))
ax.set_ylabel("F1 (5 kat ortalama ± std)"); ax.set_title("Çapraz doğrulama F1")
fig.tight_layout(); fig.savefig(FIG/"model_cv_f1.png", dpi=150); plt.show()""")
code("""models = {k: joblib.load(ROOT/"models"/f"{k}.joblib") for k in keys}
X, y = test["Query"].tolist(), test["Label"].to_numpy()
probas = {k: m.predict_proba(X)[:, 1] for k, m in models.items()}
fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
for k, p in probas.items():
    fpr, tpr, _ = roc_curve(y, p); axes[0].plot(fpr, tpr, label=f"{R[k]['name']} (AUC={R[k]['test']['roc_auc']:.4f})")
    pr, rc, _ = precision_recall_curve(y, p); axes[1].plot(rc, pr, label=f"{R[k]['name']} (AP={R[k]['test']['pr_auc']:.4f})")
axes[0].set_xscale("log"); axes[0].set_xlabel("Yanlış pozitif oranı (log)"); axes[0].set_ylabel("Doğru pozitif oranı"); axes[0].set_title("ROC")
axes[1].set_xlabel("Recall"); axes[1].set_ylabel("Precision"); axes[1].set_ylim(0.8, 1.01); axes[1].set_title("Precision-Recall")
for a in axes: a.legend(fontsize=8, loc="lower right")
fig.tight_layout(); fig.savefig(FIG/"model_roc_pr.png", dpi=150); plt.show()

fig, axes = plt.subplots(1, 4, figsize=(14, 3.3))
for a, k in zip(axes, keys):
    cm = confusion_matrix(y, (probas[k] >= .5).astype(int))
    sns.heatmap(cm, annot=True, fmt="d", cbar=False, cmap="Blues", ax=a, xticklabels=["Normal","SQLi"], yticklabels=["Normal","SQLi"])
    a.set_title(R[k]["name"], fontsize=10); a.set_xlabel("Tahmin"); a.set_ylabel("Gerçek")
fig.tight_layout(); fig.savefig(FIG/"model_karisiklik.png", dpi=150); plt.show()

fig, ax = plt.subplots(figsize=(7, 3.4))
lat = [R[k]["latency_ms"] for k in keys]; b = ax.barh(names, lat, color="#e9c46a"); ax.bar_label(b, fmt="%.2f ms", padding=3)
ax.set_xlabel("Tek sorgu tahmin süresi (ms)"); ax.set_title("Gecikme"); ax.set_xlim(0, max(lat)*1.25)
fig.tight_layout(); fig.savefig(FIG/"model_gecikme.png", dpi=150); plt.show()""")

md("## 2.4 Neden Naive Bayes geride kaldı?")
code("""nbp = probas["nb"]; fp_idx = np.where((nbp >= .5) & (y == 0))[0]
print(f"NB yanlış alarm: {len(fp_idx)}. Yanlış alarm verilen normal sorguların uzunluk medyanı: "
      f"{test.iloc[fp_idx]['Query'].str.len().median():.0f}, tüm normal sorgularda: {test[test.Label==0]['Query'].str.len().median():.0f}")
has_sql = test.iloc[fp_idx]["Query"].str.contains(r"\\b(?:select|insert|update|delete)\\b", case=False).mean()
print(f"Yanlış alarmların %{has_sql*100:.1f}'i SQL deyimi içeren (sentetik) normal sorgular")
display(test.iloc[fp_idx].sample(8, random_state=1)[["Query"]])""")

md("""**Yorum:** Hipotezimiz ilk bakışta "NB sentetik SQL sorgularını saldırı sanıyor" idi; ölçüm bunu **doğrulamadı**. Yanlış alarmların neredeyse tamamı `1120`, `09301966f` gibi **kısa sayısal/alfanümerik** girdiler. NB özellikleri birbirinden bağımsız varsayar ve her n-gramın kanıtını ayrı ayrı toplar. Rakam n-gramları SQLi payload'larında (`1=1`, `0x…`, `5000000`) çok sık geçtiği için, birkaç karakterlik bir sayı dizisi NB'yi saldırı yönüne itiyor. Diskriminatif modeller (LR, SVM) ise ağırlıkları birlikte öğrendiği için bu etkiyi dengeleyebiliyor.""")
md("## 2.5 En iyi modelin hataları")
code("""best = M["best_model"]; bp = probas[best]
err = test.assign(p=bp)[((bp >= .5).astype(int) != y)]
print(f"{R[best]['name']}: {len(err)} hata")
pd.set_option("display.max_colwidth", 120); display(err[["Query", "Label", "p"]].sort_values("Label"))""")

md("""**Yorum:** Hataların çoğu modelden çok **veri etiketlerinden** kaynaklanıyor. `c`, `n`, `@`, `insert`, `desc`, `.s` gibi tek başına zararsız girdiler veri setinde SQLi olarak etiketlenmiş; bunları "kaçırmak" aslında doğru davranış. "Normal" etiketli `... Name = "" or "" = "" ...` sorgusu ise klasik bir totoloji saldırısı ve model onu (p≈0,998) doğru biçimde saldırı olarak işaretliyor. Yani test metrikleri modelin gerçek başarısını bir miktar **olduğundan düşük** gösteriyor olabilir; etiket gürültüsü raporda sınırlılık olarak ele alınır.""")
md("## 2.6 Model neyi öğrendi? (en etkili n-gramlar)")
code("""wts = ngram_weights(models[M["explainer_model"]])
ws = pd.Series(wts).sort_values()
top = pd.concat([ws.head(15), ws.tail(15)])
fig, ax = plt.subplots(figsize=(8, 7))
ax.barh([repr(i) for i in top.index], top.values, color=["#2a9d8f" if v < 0 else "#e63946" for v in top.values])
ax.set_title(f"{R[M['explainer_model']]['name']}: en güçlü 15 normal / 15 SQLi n-gramı"); ax.set_xlabel("Ağırlık (+ → SQLi)")
fig.tight_layout(); fig.savefig(FIG/"model_ngram_agirlik.png", dpi=150); plt.show()""")

md("""## 2.7 Ablasyon: normalleştirme gerçekten gerekli mi?
Veri analizinde ham sorgulardaki boşluk düzeninin tek başına %81,6 doğruluk verdiği görülmüştü. Bu deneyde en iyi modelle aynı algoritma **normalleştirme olmadan** (yalnızca küçük harf) eğitilir. İki test kümesinde değerlendirilir:
(a) orijinal biçimli test kümesi, (b) aynı sorguların boşlukları sadeleştirilmiş, gerçek kullanıcı girdisine benzeyen hali.""")
code("""import re
def reformat(q):  # büyük/küçük harfi korur, yalnızca boşluk biçimini gerçekçi hale getirir
    q = re.sub(r"\\s+", " ", str(q)).strip(); return re.sub(r"\\s*([(),=;<>+*|])\\s*", r"\\1", q)
test_ref = test.assign(Query=test["Query"].map(reformat))
raw = build_models()[best]; raw.set_params(tfidf__preprocessor=_lower); raw.fit(train["Query"].tolist(), train["Label"])
abl = []
for nm, mdl in [("Normalleştirme YOK", raw), ("Normalleştirme VAR", models[best])]:
    for tn, td in [("(a) orijinal test", test), ("(b) biçimi sadeleştirilmiş test", test_ref)]:
        e = evaluate(mdl, td["Query"].tolist(), td["Label"].to_numpy())
        abl.append({"Model": nm, "Test": tn, "F1": e["f1"], "Precision": e["precision"], "Recall": e["recall"], "FP": e["fp"], "FN": e["fn"]})
abl = pd.DataFrame(abl); display(abl.style.format(precision=4))
fig, ax = plt.subplots(figsize=(7, 3.5))
sns.barplot(data=abl, x="Test", y="F1", hue="Model", palette=["#f4a261", "#264653"], ax=ax)
for c in ax.containers: ax.bar_label(c, fmt="%.3f")
ax.set_ylim(0, 1.1); ax.set_xlabel(""); ax.set_title("Ablasyon: normalleştirmenin etkisi")
fig.tight_layout(); fig.savefig(FIG/"model_ablasyon.png", dpi=150); plt.show()""")

md("""**Yorum:** Normalleştirme olmayan model orijinal test kümesinde aynı başarıyı gösteriyor, çünkü test kümesi de aynı biçimsel izi taşıyor. Boşluklar gerçekçi hale getirildiğinde ise kaçırılan saldırı sayısı yaklaşık 4 katına çıkıyor. Normalleştirilmiş model iki durumda da aynı sonucu veriyor. Bu, veri analizinde fark edilen kısayolun gerçek olduğunu ve normalleştirmenin modeli bu kısayola karşı koruduğunu gösteriyor.""")
md("""## 2.8 Gerçeklik testi: veri seti dışı örnekler
Aşağıdaki 24 sorgu veri setinden alınmadı, **geliştirme sırasında yapay zekâ asistanıyla hazırlandı** (`sqli/examples.py`). Amaç, modelin eğitim verisine benzemeyen gerçekçi girdilerde nasıl davrandığını görmek. Örnek sayısı az olduğu için sonuç bir başarı ölçümü değil, nitel bir gözlemdir.""")
code("""ex = pd.DataFrame(EXAMPLES, columns=["Query", "Label"])
for k in keys: ex[R[k]["name"]] = models[k].predict_proba(ex["Query"].tolist())[:, 1].round(3)
display(ex)
ood = {R[k]["name"]: float(((ex[R[k]["name"]] >= .5).astype(int) == ex["Label"]).mean()) for k in keys}
print("Doğru sınıflandırma oranı:", {k: f"{v*100:.0f}%" for k, v in ood.items()})""")

md("""### Veri yanlılığı: `users` kelimesi
Arayüz testinde masum `SELECT name FROM users WHERE id = 5` sorgusunun saldırı olarak işaretlendiği görüldü. Aşağıda aynı sorgunun varyasyonları ve kelimenin eğitim verisindeki dağılımı ölçülüyor.""")
code("""probe = ["SELECT name FROM users WHERE id = 5", "SELECT name FROM customers WHERE id = 5",
         "SELECT name FROM users", "SELECT name FROM users WHERE age = 30", "SELECT * FROM users WHERE id = 5"]
pb = pd.DataFrame({"Sorgu": probe, "Lineer SVM p(SQLi)": models[best].predict_proba(probe)[:, 1].round(3)})
display(pb)
users_dist = train[train["norm"].str.contains(r"\\busers\\b")]["Label"].value_counts().to_dict()
print("Eğitim kümesinde 'users' kelimesi geçen örnekler (etiket: sayı):", users_dist)""")
md("""**Yorum:** Eğitim verisinde `users` kelimesi neredeyse yalnızca saldırı örneklerinde geçiyor. Bu yüzden model tablo adını saldırı işareti olarak öğrenmiş. Aynı sorgu `customers` tablosuyla yazılınca olasılık çok düşüyor. Bu bir **sahte korelasyon (spurious correlation)** örneği: Model test kümesinde çok başarılı görünse de, verideki yanlılık gerçek kullanımda yanlış alarma yol açabilir. Modeli bu örneklere göre ayarlamak test verisine göre ayar yapmak olacağı için yapılmadı. Çözüm daha çeşitli bir normal sorgu kümesiyle yeniden eğitmektir (bkz. rapor, Gelecek çalışmalar).""")
code("""extra = {"ablation": abl.to_dict(orient="records"),
         "ood_examples": ex.to_dict(orient="records"), "ood_accuracy": ood,
         "nb_fp": int(len(fp_idx)), "users_probe": pb.to_dict(orient="records"), "users_train_dist": {str(k): int(v) for k, v in users_dist.items()}, "best_errors": err[["Query","Label","p"]].to_dict(orient="records")}
(ROOT/"outputs"/"model_extra.json").write_text(json.dumps(extra, ensure_ascii=False, indent=2, default=float), encoding="utf-8")
print("outputs/model_extra.json kaydedildi")""")
md("""**Yorum:** Lineer SVM ve Lojistik Regresyon 24 örneğin 22'sini doğru sınıflandırdı. Lineer SVM'in hataları `1 or 2 tickets` ("or" + rakam kalıbı totolojiye benziyor) ve meşru bir `UPDATE ... SET stock = stock - 1` sorgusu (eşittir/eksi işaretleri). Lineer SVM `1; DROP TABLE users` saldırısını da sınırda (p≈0,58) yakaladı. Veri setinde yığılmış sorgu örneği neredeyse hiç yok; arka uçtaki kural tabanlı imzalar bu tür durumlarda tehlike seviyesini yükselterek modeli tamamlıyor. Random Forest ve NB, veri seti dışı örneklerde daha kararsız kaldı.""")
md("""## 2.9 Sonuç
* **Seçilen model: Lineer SVM** (TF-IDF karakter 1-5-gram, sigmoid kalibrasyon). Çapraz doğrulamada en yüksek ortalama F1'e sahip. RF ile farkı bir standart sapmanın altında, ama SVM yaklaşık 6 kat daha hızlı ve doğrusal olduğu için hangi karakter dizilerinin şüpheli sayıldığını açıklayabiliyor (arayüzdeki vurgulama). Veri seti dışı örneklerde de daha tutarlı.
* **Metrik seçimi:** SQLi tespitinde kaçırılan saldırı (FN) yanlış alarmdan (FP) daha pahalıdır; bu yüzden recall ve F1 öncelikli. Sınıflar dengesiz olduğu için PR-AUC, ROC-AUC'dan daha bilgilendirici.
* **Sınırlılıklar:** Etiket gürültüsü, sentetik normal sorgular ve araçla üretilmiş saldırılar nedeniyle test başarısı (~%99,7 F1) gerçek trafiğe aynen taşınmaz; veri seti dışı küçük testte doğruluk %92.""")

nb["cells"] = C
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, ROOT/"notebooks"/"02_model_gelistirme.ipynb"); print("yazıldı")
