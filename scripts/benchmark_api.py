"""Çalışan servisin uç noktalarının yanıt sürelerini ölçer -> outputs/api_benchmark.json

Önkoşul: sunucu çalışıyor olmalı. Ölçüm sırasında oluşturulan geçmiş kayıtları sonunda silinir.
Kullanım:  python scripts/benchmark_api.py [--url http://127.0.0.1:8000] [--n 200]
"""
import argparse
import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sqli.examples import EXAMPLES  # noqa: E402


def call(method: str, url: str, body: dict | None = None) -> tuple[float, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    t = time.perf_counter()
    with urllib.request.urlopen(req) as r:
        payload = json.loads(r.read())
    return (time.perf_counter() - t) * 1000, payload


def summarize(xs: list[float]) -> dict:
    xs = sorted(xs)
    return {"n": len(xs), "ortalama_ms": statistics.mean(xs), "medyan_ms": statistics.median(xs),
            "p95_ms": xs[int(0.95 * (len(xs) - 1))]}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--n", type=int, default=200)
    a = ap.parse_args()
    api = a.url + "/api"
    queries = [q for q, _ in EXAMPLES]
    call("POST", f"{api}/quick-check", {"query": "isinma"})
    res, created = {"quick_check_istemci": [], "quick_check_sunucu": [], "analyze_istemci": [], "analyze_sunucu": []}, []
    for i in range(a.n):
        q = queries[i % len(queries)]
        ms, r = call("POST", f"{api}/quick-check", {"query": q})
        res["quick_check_istemci"].append(ms); res["quick_check_sunucu"].append(r["elapsed_ms"])
        ms, r = call("POST", f"{api}/analyze", {"query": q})
        res["analyze_istemci"].append(ms); res["analyze_sunucu"].append(r["details"]["elapsed_ms"])
        created.append(r["id"])
    hist = [call("GET", f"{api}/history?limit=500")[0] for _ in range(50)]
    for i in created:
        call("DELETE", f"{api}/history/{i}")
    out = {k: summarize(v) for k, v in res.items()}
    out["history_listeleme_istemci"] = summarize(hist)
    out["not"] = ("istemci: HTTP gidiş-dönüş süresi (aynı makinede); sunucu: uç nokta içindeki işlem süresi. "
                  f"Sorgular sqli/examples.py içindeki {len(queries)} örnekten döngüyle seçildi; history ölçümü "
                  f"{len(created)} kayıt varken yapıldı.")
    (ROOT / "outputs" / "api_benchmark.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in out.items():
        print(k, v)


if __name__ == "__main__":
    main()
