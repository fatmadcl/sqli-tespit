"""Model tanımları, eğitim/değerlendirme ve açıklama (şüpheli unsurlar)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, confusion_matrix,
                             f1_score, precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, cross_validate
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from .text import normalize

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
SEED = 42

MODEL_NAMES = {
    "logreg": "Lojistik Regresyon",
    "linsvm": "Lineer SVM",
    "nb": "Multinomial Naive Bayes",
    "rf": "Random Forest",
}


def _lower(s: str) -> str:
    return str(s).lower()


def make_vectorizer(max_features: int | None = 200_000, preprocessor=normalize) -> TfidfVectorizer:
    # Karakter n-gram: SQLi'yi ayırt eden sinyaller çoğu zaman kelime değil sembol
    # dizileri ('--, ' or, 1=1, 0x...). 1–5 uzunluğunda n-gramlar hem sembolleri hem
    # anahtar kelime parçalarını yakalar. sublinear_tf uzun sorguların baskınlığını azaltır.
    return TfidfVectorizer(preprocessor=preprocessor, analyzer="char", ngram_range=(1, 5),
                           min_df=2, sublinear_tf=True, max_features=max_features, dtype=np.float32)


def build_models() -> dict[str, Pipeline]:
    return {
        "logreg": Pipeline([("tfidf", make_vectorizer()),
                            ("clf", LogisticRegression(alpha=0.1, max_iter=3000, class_weight="balanced"))]),
        "linsvm": Pipeline([("tfidf", make_vectorizer()),
                            ("clf", CalibratedClassifierCV(LinearSVC(C=1.0, class_weight="balanced"),
                                                           cv=3, method="sigmoid"))]),
        "nb": Pipeline([("tfidf", make_vectorizer()), ("clf", MultinomialNB(alpha=0.05))]),
        # Ağaçlar yüz binlerce seyrek özellikte çok yavaşlar; en sık 20.000 n-gram ile sınırlanır.
        "rf": Pipeline([("tfidf", make_vectorizer(max_features=20_000)),
                        ("clf", RandomForestClassifier(n_estimators=200, n_jobs=-1, random_state=SEED,
                                                       class_weight="balanced"))]),
    }


def evaluate(model, X, y) -> dict:
    proba = model.predict_proba(X)[:, 1]
    pred = (proba >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred).ravel()
    return {
        "accuracy": accuracy_score(y, pred), "precision": precision_score(y, pred),
        "recall": recall_score(y, pred), "f1": f1_score(y, pred),
        "roc_auc": roc_auc_score(y, proba), "pr_auc": average_precision_score(y, proba),
        "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
    }


def single_query_latency_ms(model, queries, n: int = 300) -> float:
    qs = list(queries[:n])
    model.predict_proba(qs[:5])
    t = time.perf_counter()
    for q in qs:
        model.predict_proba([q])
    return (time.perf_counter() - t) / len(qs) * 1000


def train_all(train: pd.DataFrame, test: pd.DataFrame, log=print) -> dict:
    MODELS_DIR.mkdir(exist_ok=True)
    Xtr, ytr = train["Query"].tolist(), train["Label"].to_numpy()
    Xte, yte = test["Query"].tolist(), test["Label"].to_numpy()
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    results = {}
    for key, model in build_models().items():
        log(f"[{key}] 5 katlı çapraz doğrulama…")
        cvr = cross_validate(model, Xtr, ytr, cv=cv, n_jobs=1,
                             scoring=["f1", "precision", "recall", "roc_auc"])
        t = time.perf_counter()
        model.fit(Xtr, ytr)
        fit_s = time.perf_counter() - t
        if hasattr(model.named_steps["clf"], "n_jobs"):
            model.named_steps["clf"].n_jobs = 1  # tek sorguda iş parçacığı açma maliyetini önler
        t = time.perf_counter()
        test_m = evaluate(model, Xte, yte)
        batch_ms = (time.perf_counter() - t) * 1000
        lat = single_query_latency_ms(model, Xte)
        path = MODELS_DIR / f"{key}.joblib"
        joblib.dump(model, path, compress=3)
        results[key] = {
            "key": key, "name": MODEL_NAMES[key],
            "cv": {m: {"mean": float(cvr[f"test_{m}"].mean()), "std": float(cvr[f"test_{m}"].std())}
                   for m in ["f1", "precision", "recall", "roc_auc"]},
            "test": {k: (float(v) if isinstance(v, (float, np.floating)) else v) for k, v in test_m.items()},
            "fit_seconds": fit_s, "test_batch_ms": batch_ms, "latency_ms": lat,
            "n_features": len(model.named_steps["tfidf"].vocabulary_),
            "model_mb": path.stat().st_size / 1e6,
        }
        log(f"   test F1={test_m['f1']:.4f} recall={test_m['recall']:.4f} "
            f"FP={test_m['fp']} FN={test_m['fn']} gecikme={lat:.2f} ms")
    return results


def select_best(results: dict) -> tuple[str, str]:
    """Seçim kuralı: 5 katlı çapraz doğrulamadaki ortalama F1 en yüksek model.

    Tek bir test bölmesinde modeller arasında 1-2 hatalık fark tesadüf olabilir;
    5 farklı bölmenin ortalaması daha güvenilirdir. Ortalama F1 farkı birinci modelin
    standart sapmasından küçükse modeller istatistiksel olarak ayırt edilemez kabul
    edilir ve bu gruptan tek sorgu gecikmesi en düşük olan seçilir (canlı servis için).
    """
    ranked = sorted(results.values(), key=lambda r: r["cv"]["f1"]["mean"], reverse=True)
    top = ranked[0]
    tol = top["cv"]["f1"]["std"]
    tied = [r for r in ranked if top["cv"]["f1"]["mean"] - r["cv"]["f1"]["mean"] <= tol]
    best = min(tied, key=lambda r: r["latency_ms"])
    others = ", ".join(f"{r['name']} {r['cv']['f1']['mean']:.4f}" for r in ranked if r is not best)
    if len(tied) > 1:
        tie_names = ", ".join(r["name"] for r in tied)
        why = (f"Çapraz doğrulama F1 ortalamaları birbirine bir standart sapmadan ({tol:.4f}) daha yakın olan "
               f"modeller ({tie_names}) istatistiksel olarak ayırt edilemedi; bunların arasından tek sorgu "
               f"tahmini en hızlı olan {best['name']} ({best['latency_ms']:.2f} ms) seçildi. ")
    else:
        why = f"{best['name']} çapraz doğrulamada diğerlerinden açık farkla önde. "
    t = best["test"]
    reason = (f"{why}5 katlı çapraz doğrulama F1: {best['cv']['f1']['mean']:.4f} ± {best['cv']['f1']['std']:.4f} "
              f"(diğerleri: {others}). Test kümesinde F1 {t['f1']:.4f}, recall {t['recall']:.4f}: "
              f"{t['tp'] + t['fn']} saldırının {t['fn']} tanesi kaçırıldı, {t['tn'] + t['fp']} normal sorguda "
              f"{t['fp']} yanlış alarm verildi.")
    return best["key"], reason


# ---------------------------------------------------------------- açıklama
_NAMES_CACHE: dict[int, np.ndarray] = {}


def _feature_names(vec: TfidfVectorizer) -> np.ndarray:
    """get_feature_names_out() yüz binlerce dizgi üretir; her istekte tekrar etmemek için önbellek."""
    key = id(vec)
    if key not in _NAMES_CACHE:
        _NAMES_CACHE[key] = vec.get_feature_names_out()
    return _NAMES_CACHE[key]


def ngram_weights(model: Pipeline) -> dict[str, float] | None:
    """Doğrusal/olasılıksal modeller için n-gram başına SQLi yönlü ağırlık."""
    vec, clf = model.named_steps["tfidf"], model.named_steps["clf"]
    if isinstance(clf, LogisticRegression):
        w = clf.coef_[0]
    elif isinstance(clf, CalibratedClassifierCV):
        w = np.mean([c.estimator.coef_[0] for c in clf.calibrated_classifiers_], axis=0)
    elif isinstance(clf, MultinomialNB):
        w = clf.feature_log_prob_[1] - clf.feature_log_prob_[0]
    else:
        return None
    return dict(zip(vec.get_feature_names_out(), w))


def explain(model: Pipeline, query: str, weights: dict[str, float], top_k: int = 8,
            highlight: bool = True) -> dict:
    """Sorgudaki n-gramların katkısını (tfidf × ağırlık) karakterlere dağıtır.

    Hem SQLi yönlü (+) hem normal yönlü (−) katkılar toplanır; net skoru belirgin
    biçimde pozitif olan karakterler şüpheli sayılır. Aradaki 1-2 karakterlik
    boşluklar birleştirilerek okunabilir bölgeler elde edilir. highlight=False ise
    (model saldırı demiyorsa) bölge işaretlenmez, yalnızca katkılar döner.
    """
    vec = model.named_steps["tfidf"]
    q = normalize(query)
    x = vec.transform([query]).tocoo()
    names = _feature_names(vec)
    contrib = {names[j]: float(v) * float(weights.get(names[j], 0.0)) for j, v in zip(x.col, x.data)}
    char_score = np.zeros(len(q))
    for g, c in contrib.items():
        if not g.strip():
            continue
        start = q.find(g)
        while start != -1:
            char_score[start:start + len(g)] += c / len(g)
            start = q.find(g, start + 1)
    flag = np.zeros(len(q), dtype=bool)
    if highlight and len(q) and char_score.max() > 0:
        thr = max(char_score.max() * 0.3, 0.02)
        flag = char_score >= thr
        idx = np.where(flag)[0]
        for a, b in zip(idx[:-1], idx[1:]):  # küçük boşlukları doldur
            if 1 < b - a <= 3:
                flag[a:b] = True
        k = 0  # tek harf/rakamlık yalnız işaretleri at (sembollerse kalsın: ' # ;)
        while k < len(q):
            e = k
            while e < len(q) and flag[e] == flag[k]:
                e += 1
            if flag[k] and e - k == 1 and q[k].isalnum():
                flag[k] = False
            k = e
    segments, i = [], 0
    while i < len(q):
        j = i
        while j < len(q) and flag[j] == flag[i]:
            j += 1
        segments.append({"text": q[i:j], "suspicious": bool(flag[i]),
                         "score": round(float(char_score[i:j].mean()), 4)})
        i = j
    top = sorted(((g, c) for g, c in contrib.items() if c > 0 and g.strip()), key=lambda t: -t[1])
    shown = []  # birbirini içeren n-gramlardan yalnızca en uzununu göster
    for g, c in top:
        if any(g in s_ for s_, _ in shown):
            continue
        shown = [(s_, sc) for s_, sc in shown if s_ not in g] + [(g, c)]
        if len(shown) >= top_k:
            break
    return {"normalized": q, "segments": segments,
            "top_ngrams": [{"ngram": g, "weight": round(float(c), 4)} for g, c in shown]}
