"""SQL Injection tespit servisi (FastAPI).

Çalıştırma (proje kökünden):  python -m uvicorn backend.app:app --port 8000
Arayüz: http://127.0.0.1:8000     API dokümanı: http://127.0.0.1:8000/docs
"""
import json
import sys
import time
from pathlib import Path
from typing import Literal

import joblib
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import db  # noqa: E402
from sqli.examples import EXAMPLES  # noqa: E402
from sqli.model import explain, ngram_weights  # noqa: E402
from sqli.text import SEVERITY_LABELS, danger_level, match_signatures  # noqa: E402

MODELS = ROOT / "models"
FRONTEND = ROOT / "frontend"
MAX_LEN = 5000


class Engine:
    """Eğitilmiş en iyi modeli ve açıklama ağırlıklarını bellekte tutar."""

    def __init__(self) -> None:
        metrics_path = MODELS / "metrics.json"
        if not metrics_path.exists():
            raise RuntimeError("models/metrics.json yok. Önce: python scripts/train_models.py")
        self.metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        extra = ROOT / "outputs" / "model_extra.json"
        self.extra = json.loads(extra.read_text(encoding="utf-8")) if extra.exists() else {}
        self.key = self.metrics["best_model"]
        self.name = self.metrics["models"][self.key]["name"]
        self.model = joblib.load(MODELS / f"{self.key}.joblib")
        exp_key = self.metrics.get("explainer_model", self.key)
        self.explainer = self.model if exp_key == self.key else joblib.load(MODELS / f"{exp_key}.joblib")
        self.weights = ngram_weights(self.explainer)
        explain(self.explainer, "warm up", self.weights)  # n-gram adı önbelleğini açılışta doldur

    def proba(self, q: str) -> float:
        return float(self.model.predict_proba([q])[0, 1])


engine = Engine()
db.init()

app = FastAPI(title="SQLi Tespit API", version="1.0",
              description="Makine öğrenmesiyle SQL Injection tespiti. Tüm uç noktalar /api altında.")


class QueryIn(BaseModel):
    query: str = Field(..., min_length=1, max_length=MAX_LEN, examples=["' OR '1'='1"])


def _summary(q: str) -> dict:
    p = engine.proba(q)
    sigs = match_signatures(q)
    lvl = danger_level(p, sigs)
    return {"probability": round(p, 4), "is_sqli": p >= 0.5, "confidence": round(max(p, 1 - p), 4),
            "danger_level": lvl, "danger_label": SEVERITY_LABELS[lvl], "signatures": sigs}


@app.get("/api/health")
def health():
    return {"status": "ok", "model": engine.name}


@app.post("/api/analyze")
def analyze(body: QueryIn):
    """Tam analiz: karar, güven, tehlike seviyesi, şüpheli unsurlar. Sonuç geçmişe kaydedilir."""
    t = time.perf_counter()
    s = _summary(body.query)
    exp = explain(engine.explainer, body.query, engine.weights, highlight=s["is_sqli"])
    elapsed = (time.perf_counter() - t) * 1000
    details = {"signatures": s["signatures"], "explanation": exp, "elapsed_ms": round(elapsed, 2)}
    rec = {"query": body.query, "is_sqli": s["is_sqli"], "probability": s["probability"],
           "confidence": s["confidence"], "danger_level": s["danger_level"],
           "danger_label": s["danger_label"], "model": engine.name, "details": details}
    rec["id"], rec["created_at"] = db.insert(rec)
    return rec


@app.post("/api/quick-check")
def quick_check(body: QueryIn):
    """Yazarken çağrılan hafif ön değerlendirme: açıklama üretmez, geçmişe yazmaz."""
    t = time.perf_counter()
    s = _summary(body.query)
    return {"probability": s["probability"], "is_sqli": s["is_sqli"], "danger_level": s["danger_level"],
            "danger_label": s["danger_label"], "signals": sorted({h["category"] for h in s["signatures"]}),
            "elapsed_ms": round((time.perf_counter() - t) * 1000, 2)}


@app.get("/api/history")
def history(q: str = Query("", max_length=200, description="Sorgu metninde arama"),
            result: Literal["all", "sqli", "safe"] = "all",
            limit: int = Query(500, ge=1, le=5000)):
    """Geçmiş analizleri listeler (en yeni önce); arama ve sonuç türüne göre filtre."""
    return db.list_(q, result, limit)


@app.get("/api/history/{item_id}")
def history_item(item_id: int):
    item = db.get(item_id)
    if not item:
        raise HTTPException(404, "Kayıt bulunamadı")
    return item


@app.delete("/api/history/{item_id}")
def delete_history_item(item_id: int):
    if not db.delete_one(item_id):
        raise HTTPException(404, "Kayıt bulunamadı")
    return {"deleted": 1}


@app.delete("/api/history")
def clear_history():
    """Geçmişi tamamen temizler."""
    return {"deleted": db.clear()}


@app.get("/api/models/metrics")
def model_metrics():
    """Karşılaştırılan tüm modellerin metrikleri, en iyi model ve seçilme nedeni."""
    return {**engine.metrics, "ablation": engine.extra.get("ablation", []),
            "ood_accuracy": engine.extra.get("ood_accuracy", {})}


@app.get("/api/examples")
def examples():
    """Arayüzdeki örnek girdiler (veri seti dışı, yapay zekâ asistanıyla hazırlanmış)."""
    return {"examples": [{"query": q, "label": y} for q, y in EXAMPLES]}


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONTEND / "index.html")
