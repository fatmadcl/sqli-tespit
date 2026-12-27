"""Ham veri setinden modele girecek CSV'leri üretir.

Adımlar (gerekçeleri notebooks/01_veri_analizi.ipynb içinde):
  1. Boş sorguları at.
  2. Sorguyu normalleştir (sqli.text.normalize).
  3. Normalleştirilmiş hali aynı olan kopyaları tekilleştir; aynı metne hem 0
     hem 1 etiketi verilmiş çelişkili örnekleri tamamen at.
  4. %80 eğitim / %20 test, sınıf oranını koruyarak (stratified) böl.

Çıktılar: data/sqli_clean.csv, data/train.csv, data/test.csv
"""
import json
import sys
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sqli.text import normalize  # noqa: E402

RAW = ROOT / "data" / "raw" / "Modified_SQL_Dataset.csv"
SEED = 42


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if not RAW.exists():
        sys.exit("Önce: python scripts/download_data.py")
    df = pd.read_csv(RAW)
    stats = {"ham_satir": len(df)}
    df = df.dropna(subset=["Query"])
    df["Query"] = df["Query"].astype(str)
    df["norm"] = df["Query"].map(normalize)
    df = df[df["norm"].str.len() > 0]
    stats["bos_sonrasi"] = len(df)

    n_labels = df.groupby("norm")["Label"].nunique()
    conflicting = n_labels[n_labels > 1].index
    stats["celiskili_metin"] = int(len(conflicting))
    df = df[~df["norm"].isin(conflicting)]
    before = len(df)
    df = df.drop_duplicates(subset="norm").reset_index(drop=True)
    stats["tekrar_atilan"] = before - len(df)
    stats["temiz_satir"] = len(df)
    stats["sinif_dagilimi"] = {str(k): int(v) for k, v in df["Label"].value_counts().items()}

    out = df[["Query", "norm", "Label"]]
    out.to_csv(ROOT / "data" / "sqli_clean.csv", index=False)
    tr, te = train_test_split(out, test_size=0.2, stratify=out["Label"], random_state=SEED)
    tr.to_csv(ROOT / "data" / "train.csv", index=False)
    te.to_csv(ROOT / "data" / "test.csv", index=False)
    stats["egitim"], stats["test"] = len(tr), len(te)
    (ROOT / "data" / "prepare_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
