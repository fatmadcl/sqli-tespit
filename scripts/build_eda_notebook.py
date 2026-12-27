"""notebooks/01_veri_analizi.ipynb dosyasını üretir (çalıştırma ayrı adımdır)."""
from pathlib import Path
import nbformat as nbf

ROOT = Path(__file__).resolve().parent.parent
nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# 1. Veri Analizi — SQL Injection Veri Seti

**Veri seti:** Kaggle *SQL Injection Dataset* (Sajid576, 2021; sürüm 1, lisans: belirtilmemiş), `Modified_SQL_Dataset.csv`, sütunlar: `Query` (metin) ve `Label` (1 = SQLi, 0 = normal).

Bu notebook veri **modele verilmeden önce** incelenir: sınıf dağılımı, uzunluklar, sık kalıplar, dengesizlik ve veride şüpheli görünen noktalar. Grafikler `outputs/figures/` klasörüne de kaydedilir.""")

code("""import sys, json, re, collections, warnings
warnings.filterwarnings("ignore", message="This pattern is interpreted as a regular expression")
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
%matplotlib inline

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))
from sqli.text import normalize, match_signatures, SIGNATURES

FIG = ROOT / "outputs" / "figures"; FIG.mkdir(parents=True, exist_ok=True)
sns.set_theme(style="whitegrid")
COLORS = {"Normal (0)": "#2a9d8f", "SQLi (1)": "#e63946"}
STATS = {}
df = pd.read_csv(ROOT / "data" / "raw" / "Modified_SQL_Dataset.csv")
df["Sınıf"] = df["Label"].map({0: "Normal (0)", 1: "SQLi (1)"})
print(df.shape); df.head()""")

md("## 1.1 Genel yapı ve eksik değerler")
code("""print(df.dtypes, "\\n")
print("Eksik değer:\\n", df.isna().sum())
STATS["satir"] = len(df); STATS["eksik_query"] = int(df["Query"].isna().sum())""")

md("## 1.2 Sınıf dağılımı ve dengesizlik")
code("""vc = df["Sınıf"].value_counts()
oran = vc["Normal (0)"] / vc["SQLi (1)"]
print(vc.to_string()); print(f"Normal/SQLi oranı: {oran:.2f}  |  SQLi payı: %{100*vc['SQLi (1)']/vc.sum():.1f}")
STATS["sinif"] = {k: int(v) for k, v in vc.items()}; STATS["dengesizlik_orani"] = round(float(oran), 3)
fig, ax = plt.subplots(figsize=(5.5, 3.6))
bars = ax.bar(vc.index, vc.values, color=[COLORS[i] for i in vc.index])
ax.bar_label(bars, labels=[f"{v:,}\\n(%{100*v/vc.sum():.1f})" for v in vc.values], padding=2)
ax.set_ylabel("Örnek sayısı"); ax.set_title("Sınıf dağılımı"); ax.set_ylim(0, vc.max()*1.2)
fig.tight_layout(); fig.savefig(FIG/"eda_sinif_dagilimi.png", dpi=150); plt.show()""")
md("""**Yorum:** Veri orta düzeyde dengesiz. 19.537 normal ve 11.382 SQLi örneği var. Normal sorgular yaklaşık 1,72 kat fazla. Ağır bir dengesizlik olmadığı için örnek üretme (oversampling) gerekmiyor. Ancak başarı yalnızca doğrulukla (accuracy) ölçülmemeli. Model geliştirmede **precision, recall, F1 ve PR-AUC** raporlanacak, bölme stratified yapılacak ve sınıf ağırlıkları denenecek.""")

md("## 1.3 Örnek uzunlukları")
code("""df["uzunluk"] = df["Query"].astype(str).str.len()
df["token"] = df["Query"].astype(str).str.split().str.len()
desc = df.groupby("Sınıf")[["uzunluk", "token"]].describe(percentiles=[.25,.5,.75,.99]).T
display(desc.round(1))
STATS["uzunluk"] = {s: {"ortalama": round(float(g.mean()),1), "medyan": float(g.median()), "maks": int(g.max())}
                     for s, g in df.groupby("Sınıf")["uzunluk"]}
fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
for s, g in df.groupby("Sınıf"):
    axes[0].hist(np.log10(g["uzunluk"]), bins=60, alpha=.6, label=s, color=COLORS[s])
axes[0].set_xlabel("log10(karakter uzunluğu)"); axes[0].set_ylabel("Örnek"); axes[0].legend(); axes[0].set_title("Uzunluk dağılımı (log ölçek)")
sns.boxplot(data=df, x="Sınıf", y="uzunluk", hue="Sınıf", palette=COLORS, ax=axes[1], showfliers=False, legend=False)
axes[1].set_title("Uzunluk kutu grafiği (aykırılar gizli)"); axes[1].set_ylabel("Karakter")
fig.tight_layout(); fig.savefig(FIG/"eda_uzunluk.png", dpi=150); plt.show()""")
code("""print("En uzun 5 sorgu:")
for _, r in df.nlargest(5, "uzunluk").iterrows():
    print(f"[{r['Label']}] {r['uzunluk']} karakter: {str(r['Query'])[:140]}...")
print("\\nEn kısa sorgular (uzunluk <= 3):")
kisa = df[df["uzunluk"] <= 3]
print(kisa["Sınıf"].value_counts().to_string()); print(kisa.sample(min(10, len(kisa)), random_state=0)[["Query","Label"]].to_string())""")

md("## 1.4 Sık tekrarlayan kalıplar")
code("""TOK = re.compile(r"[a-z_]+|\\d+|--|/\\*|\\*/|[^\\sa-z_\\d]")
def tokens(q): return TOK.findall(str(q).lower())
top = {}
for s, g in df.groupby("Sınıf"):
    c = collections.Counter(t for q in g["Query"] for t in set(tokens(q)))
    top[s] = pd.Series(c).div(len(g)).sort_values(ascending=False).head(20)
fig, axes = plt.subplots(1, 2, figsize=(11, 5))
for ax, (s, ser) in zip(axes, top.items()):
    ax.barh(ser.index[::-1], ser.values[::-1]*100, color=COLORS[s]); ax.set_title(f"{s}: en sık 20 token")
    ax.set_xlabel("Token geçen sorgu oranı (%)")
fig.tight_layout(); fig.savefig(FIG/"eda_sik_tokenlar.png", dpi=150); plt.show()""")
code("""KEYS = ["select","from","where","union","or","and","sleep","benchmark","--","#","'","\\"",";","=","0x","char","concat","information_schema","drop","insert"]
rows = []
for k in KEYS:
    pat = re.compile(re.escape(k) if not k.isalpha() else rf"\\b{k}\\b", re.I)
    for s, g in df.groupby("Sınıf"):
        rows.append({"kalıp": k, "Sınıf": s, "oran": g["Query"].astype(str).str.contains(pat).mean()*100})
kw = pd.DataFrame(rows).pivot(index="kalıp", columns="Sınıf", values="oran").loc[KEYS]
display(kw.round(1))
fig, ax = plt.subplots(figsize=(8, 6))
sns.heatmap(kw, annot=True, fmt=".1f", cmap="Reds", cbar_kws={"label": "% sorgu"}, ax=ax)
ax.set_title("SQL anahtar kelime/sembol geçme oranı (%)"); ax.set_ylabel(""); fig.tight_layout()
fig.savefig(FIG/"eda_anahtar_kelime.png", dpi=150); plt.show()
STATS["kalip_orani"] = kw.round(2).to_dict()""")

md("### Kural tabanlı SQLi imzaları sınıflara göre\nArka uçta da kullanılan `sqli/text.py` imzalarının (totoloji, UNION, zaman tabanlı vb.) her sınıfta ne sıklıkla eşleştiğine bakılır.")
code("""sig_rows = []
hits_per_q = df["Query"].map(lambda q: {h["name"] for h in match_signatures(q)})
for sg in SIGNATURES:
    for s in COLORS:
        m = df["Sınıf"] == s
        sig_rows.append({"imza": f"{sg.category}", "Sınıf": s, "oran": hits_per_q[m].map(lambda x: sg.name in x).mean()*100})
sig = pd.DataFrame(sig_rows).pivot(index="imza", columns="Sınıf", values="oran").sort_values("SQLi (1)")
display(sig.round(2))
ax = sig.plot.barh(figsize=(8, 5), color=[COLORS[c] for c in sig.columns]); ax.set_xlabel("% sorgu"); ax.set_title("İmza eşleşme oranı")
plt.tight_layout(); plt.savefig(FIG/"eda_imzalar.png", dpi=150); plt.show()
any_hit = hits_per_q.map(bool)
STATS["imza_herhangi"] = {s: round(float(any_hit[df["Sınıf"]==s].mean()*100), 2) for s in COLORS}
print("En az bir imza eşleşen oran:", STATS["imza_herhangi"])""")

md("## 1.5 İlginç / şüpheli bulgular")
md("### (a) Tekrarlar ve çelişkili etiketler")
code("""dup_exact = int(df.duplicated(["Query","Label"]).sum())
df["norm"] = df["Query"].astype(str).map(normalize)
dup_norm = int(df.duplicated(["norm"]).sum())
nun = df.groupby("norm")["Label"].nunique(); conf = nun[nun > 1].index
print(f"Birebir tekrar: {dup_exact}  |  normalleştirme sonrası tekrar: {dup_norm}  |  çelişkili metin: {len(conf)}")
display(df[df["norm"].isin(conf)][["Query","Label"]])
STATS.update(tekrar_birebir=dup_exact, tekrar_norm=dup_norm, celiskili=int(len(conf)))""")
md("### (b) Biçimsel iz: parantez çevresinde yapay boşluk\nVeri setindeki sorguların çoğunda `count  (  *  )` gibi parantez ve virgül çevresinde çift boşluk var. Bu durum, verinin bir araçla tokenleştirilip yeniden birleştirildiğini düşündürüyor. Gerçek trafikte böyle bir boşluk düzeni olmaz. Model bu izi öğrenirse gerçek sorgularda yanılabilir.")
code("""feat = {
  "'  (  ' (çift boşluklu parantez)": df["Query"].astype(str).str.contains(r"  \\(  ", regex=True),
  "' ( ' (tek boşluklu parantez)": df["Query"].astype(str).str.contains(r"(?<! ) \\( (?! )", regex=True),
  "'(' bitişik parantez": df["Query"].astype(str).str.contains(r"\\S\\(\\S", regex=True),
  "art arda 2+ boşluk": df["Query"].astype(str).str.contains(r"\\S  +\\S", regex=True),
}
bt = pd.DataFrame({k: v.groupby(df["Sınıf"]).mean()*100 for k, v in feat.items()}).T
display(bt.round(1)); STATS["bicimsel_iz"] = bt.round(2).to_dict()
# Kısayol testi: yalnızca "art arda 2+ boşluk var mı?" bilgisiyle tahmin
pred = feat["art arda 2+ boşluk"].astype(int)
acc = (pred == df["Label"]).mean()
print(f"Sadece 'çift boşluk var → SQLi' kuralının doğruluğu: %{acc*100:.1f}")
STATS["kisayol_dogruluk"] = round(float(acc)*100, 2)""")
md("""**Yorum:** Bu çalıştırmada ham sorgularda "art arda 2+ boşluk" SQLi örneklerinin %94,8'inde, normal örneklerin ise %26'sında görülüyor. Yalnızca bu kuralla tahmin yapmak %81,6 doğruluk veriyor; bu oran her şeye "normal" diyen çoğunluk tahmininin (%63,2) çok üstünde. Tek boşluklu ` ( ` kalıbı normal sınıfın %17'sinde var, SQLi'de neredeyse hiç yok. Yani veride ciddi bir **kısayol (shortcut) riski** var. Bu yüzden `normalize()` fonksiyonu sorguları küçük harfe çevirir, boşlukları sadeleştirir ve noktalama çevresindeki boşlukları kaldırır. Böylece model biçime değil içeriğe bakar. Aynı fonksiyon arka uçta da kullanılır.""")
md("### (c) \"Normal\" sınıfının içeriği: SQL olmayan girdiler ve sentetik sorgular")
code("""q = df["Query"].astype(str)
has_kw = q.str.contains(r"\\b(?:select|insert|update|delete|create|drop|alter)\\b", case=False)
num_only = q.str.fullmatch(r"\\s*\\d+\\s*"); 
kinds = pd.DataFrame({
  "SQL deyimi içeren": has_kw.groupby(df["Sınıf"]).mean()*100,
  "Yalnızca sayı": num_only.groupby(df["Sınıf"]).mean()*100,
  "SQL deyimi içermeyen (sayı hariç)": (~has_kw & ~num_only).groupby(df["Sınıf"]).mean()*100,
}).T
display(kinds.round(1)); STATS["normal_icerik"] = kinds.round(2).to_dict()
print("Normal sınıftan SQL deyimi içermeyen örnekler:")
print(df[(df.Label==0) & ~has_kw & ~num_only].sample(10, random_state=3)["Query"].to_string())
print("\\nNormal sınıftan SQL sorgusu örnekleri:")
print(df[(df.Label==0) & has_kw].sample(8, random_state=3)["Query"].to_string())""")
md("""**Yorum:** Normal sınıf iki farklı kaynaktan oluşuyor gibi görünüyor: (1) form alanına girilebilecek kullanıcı adı, sayı gibi kısa serbest metinler, (2) `SELECT * FROM brief WHERE lesson ...` gibi rastgele İngilizce kelimelerle üretilmiş **sentetik SQL sorguları**. Saldırı sınıfında ise `0x7171706a71`, `uslt` gibi rastgele işaretçiler bulunuyor. Bunlar sqlmap gibi otomatik araçların payload kalıplarına benziyor. Sonuç olarak model, veri setinde çok yüksek başarı gösterse bile gerçek trafikte daha düşük başarı beklenmeli. Bu sınırlılık raporda tartışılacak.""")
md("### (d) Saldırı sınıfında araç izleri")
code("""att = df[df.Label==1]["Query"].astype(str)
markers = {
  "hex işaretçi 0x71…(sqlmap)": att.str.contains(r"0x71[0-9a-f]{6,}", case=False).mean()*100,
  "rastgele 4 harf yorum (-- xxxx)": att.str.contains(r"--\\s+[a-z]{4}\\s*$", case=False).mean()*100,
  "'xxxx'='xxxx' kalıbı": att.str.contains(r"'([a-z]{4})'\\s*=\\s*'\\1", case=False).mean()*100,
  "like 'xxxx' kalıbı": att.str.contains(r"([\\"'])([a-z]{4})\\1\\s+like\\s+\\1\\2", case=False).mean()*100,
}
mk = pd.Series(markers).round(1); display(mk.to_frame("% SQLi örneği")); STATS["arac_izi"] = mk.to_dict()""")

md("## 1.6 Temizleme kararları ve çıktı")
code("""prep = json.loads((ROOT/"data"/"prepare_stats.json").read_text(encoding="utf-8"))
display(pd.Series(prep, dtype=object).to_frame("değer"))
(ROOT/"outputs"/"eda_stats.json").write_text(json.dumps(STATS, ensure_ascii=False, indent=2, default=float), encoding="utf-8")
print("outputs/eda_stats.json kaydedildi")""")
md("""**Özet**
1. Veri orta düzeyde dengesiz (yaklaşık 1,7:1). Bu yüzden bölme stratified yapılır ve F1/PR-AUC raporlanır.
2. Az sayıda tekrar ve çelişkili etiket var. `scripts/prepare_data.py` bunları temizler.
3. Parantez çevresindeki yapay boşluklar ciddi bir kısayol riski oluşturuyor. Bu yüzden normalleştirme yapılır.
4. Normal sınıfın bir kısmı sentetik SQL, saldırıların bir kısmı araçla üretilmiş payload. Veri setindeki başarı gerçek dünyaya aynen taşınmayabilir.
5. SQLi sorguları belirgin şekilde daha uzun (medyan 85 karakter; normalde 35). Uzunluk ve sembol (`'`, `--`, `(`) kullanımı sınıflar arasında belirgin şekilde ayrışıyor. Kelime yerine **karakter n-gram** özellikleri bu yüzden uygun.""")

nb["cells"] = C
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
out = ROOT / "notebooks" / "01_veri_analizi.ipynb"
nbf.write(nb, out); print("yazıldı:", out)
