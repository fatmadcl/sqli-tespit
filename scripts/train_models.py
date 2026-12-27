"""4 modeli eğitir, karşılaştırır, en iyisini seçer ve kaydeder.

Çıktılar: models/*.joblib, models/metrics.json, outputs/figures/model_*.png
Kullanım:  python scripts/train_models.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from sqli.model import MODELS_DIR, select_best, train_all  # noqa: E402


def run(log=print) -> dict:
    train = pd.read_csv(ROOT / "data" / "train.csv")
    test = pd.read_csv(ROOT / "data" / "test.csv")
    results = train_all(train, test, log=log)
    best, reason = select_best(results)
    out = {"best_model": best, "best_reason": reason, "explainer_model": best,
           "n_train": len(train), "n_test": len(test), "models": results}
    if results[best].get("key") == "rf":
        out["explainer_model"] = "logreg"  # ağaç modelinde imzalı katkı yok; açıklama LR'den
    (MODELS_DIR / "metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"En iyi model: {best}\n{reason}")
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run()
