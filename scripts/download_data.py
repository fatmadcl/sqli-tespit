"""Kaggle 'SQL Injection Dataset' (sajid576/sql-injection-dataset) veri setini
indirir ve data/raw/ klasörüne kopyalar. Herkese açık veri seti olduğu için
Kaggle hesabı gerekmez (kagglehub anonim indirme).

Kullanım:  python scripts/download_data.py
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
DATASET = "sajid576/sql-injection-dataset"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    import kagglehub

    src = Path(kagglehub.dataset_download(DATASET))
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    copied = 0
    for f in src.rglob("*.csv"):
        shutil.copy2(f, RAW_DIR / f.name)
        print(f"kopyalandı: data/raw/{f.name}")
        copied += 1
    if not copied:
        sys.exit("Hata: indirilen veri setinde CSV bulunamadı.")


if __name__ == "__main__":
    main()
