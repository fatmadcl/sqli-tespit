"""Dört ekranı gerçek tarayıcıda (Microsoft Edge, Playwright) uçtan uca dener ve
rapor için ekran görüntülerini outputs/screenshots/ klasörüne kaydeder.

Önkoşul: sunucu çalışıyor olmalı  (python -m uvicorn backend.app:app --port 8000)
Kullanım:  python scripts/ui_test.py [--url http://127.0.0.1:8000]
Not: Test başlangıçta analiz geçmişini temizler.
"""
import argparse
import datetime
import json
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "outputs" / "screenshots"
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, info: str = "") -> None:
    RESULTS.append((name, ok, info))
    print(f"[{'GEÇTİ' if ok else 'KALDI'}] {name} {info}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    url = ap.parse_args().url
    SHOTS.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 860}, device_scale_factor=1.5)
        console_errors = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(str(e)))

        page.request.delete(f"{url}/api/history")
        page.goto(url)
        expect(page.locator("#apiStatus")).to_have_class("status ok", timeout=10000)
        check("Sayfa açıldı ve API'ye bağlandı", True, page.locator("#apiStatus").inner_text())

        # ---------------- 4.1 Girdi Analiz
        box = page.locator("#queryInput")
        box.press_sequentially("Ankara", delay=40)
        expect(page.locator("#liveState")).to_have_class("live-state lvl-0", timeout=5000)
        check("4.1 Yazarken anlık değerlendirme (normal girdi → güvenli)", True, page.locator("#liveLabel").inner_text())
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / "01a_girdi_guvenli.png")

        box.fill("")
        box.press_sequentially("admin' OR '1'='1' --", delay=45)
        page.wait_for_function("document.querySelector('#inputWrap').className.match(/lvl-[34]/)", timeout=5000)
        cls = page.locator("#inputWrap").get_attribute("class")
        alarm_opacity = page.locator("#alarmIcon").evaluate("e => getComputedStyle(e).opacity")
        check("4.1 Tehlikede görsel uyarı (kırmızı çerçeve + alarm ikonu)", "lvl-3" in cls or "lvl-4" in cls,
              f"class='{cls}', alarm opaklığı={alarm_opacity}")
        page.wait_for_timeout(450)
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / "01b_girdi_tehlike.png")

        # ---------------- 4.2 Analiz Sonuç
        page.click("#analyzeBtn")
        expect(page.locator("#screen-result")).to_have_class("screen active", timeout=5000)
        title = page.locator("#verdictTitle").inner_text()
        check("4.2 Saldırı var/yok", "tespit edildi" in title, title)
        check("4.2 Model güveni gösteriliyor", "%" in page.locator("#confValue").inner_text(), page.locator("#confValue").inner_text())
        check("4.2 Tehlike ciddiyeti gösteriliyor", page.locator(".sev.on").count() == 1, page.locator(".sev.on").inner_text())
        marks = page.locator("#highlighted mark").all_inner_texts()
        check("4.2 Şüpheli unsurlar vurgulandı", len(marks) > 0, f"vurgular={marks}")
        check("4.2 Kural imzaları listelendi", page.locator("#sigTable tbody tr").count() > 0,
              f"{page.locator('#sigTable tbody tr').count()} imza")
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / "02a_sonuc_saldiri.png", full_page=True)

        # Birkaç sorgu daha analiz et (geçmiş için; örnek butonlarıyla)
        for q in ["SELECT name, email FROM customers WHERE id = 42", "1' AND SLEEP(5)#", "john.doe@example.com",
                  "' UNION SELECT username, password FROM users--", "O'Brien", "1; DROP TABLE users"]:
            page.click("[data-screen=input]")
            page.locator(".example", has_text=q).first.click()
            page.click("#analyzeBtn")
            expect(page.locator("#screen-result")).to_have_class("screen active", timeout=5000)
            if q == "O'Brien":
                check("4.2 Normal girdi doğru sonuç", "edilmedi" in page.locator("#verdictTitle").inner_text(),
                      page.locator("#verdictTitle").inner_text())
                page.wait_for_timeout(400)
                page.screenshot(path=SHOTS / "02b_sonuc_guvenli.png", full_page=True)

        # ---------------- 4.3 Model Performans
        page.click("[data-screen=perf]")
        page.wait_for_selector("#perfTable tbody tr")
        page.wait_for_timeout(1200)  # grafik animasyonu
        rows = page.locator("#perfTable tbody tr").count()
        check("4.3 Tüm modeller tabloda", rows == 4, f"{rows} satır")
        n_canvas = page.evaluate("[...document.querySelectorAll('#screen-perf canvas')].filter(c => Chart.getChart(c)).length")
        check("4.3 En az bir grafik çizildi", n_canvas >= 1, f"{n_canvas} grafik")
        check("4.3 En iyi model ve seçilme nedeni", "EN İYİ MODEL" in page.locator("#bestCard").inner_text(),
              page.locator("#bestCard .best-title").inner_text().replace("\n", " "))
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / "03_model_performans.png", full_page=True)

        # ---------------- 4.4 Analiz Geçmişi
        page.click("[data-screen=history]")
        page.wait_for_selector("#histTable tbody tr")
        total = page.locator("#histTable tbody tr").count()
        check("4.4 Tüm geçmiş listelendi", total == 7, f"{total} kayıt")
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / "04a_gecmis_tumu.png", full_page=True)

        page.fill("#histSearch", "sleep")
        page.wait_for_timeout(600)
        found = page.locator("#histTable .q").all_inner_texts()
        check("4.4 Arama çalışıyor ('sleep', büyük/küçük harf duyarsız)",
              len(found) == 1 and "SLEEP" in found[0], f"{len(found)} sonuç: {found}")
        page.fill("#histSearch", "")
        page.click(".seg-btn[data-filter=sqli]")
        page.wait_for_timeout(500)
        pills = page.locator("#histTable .pill").all_inner_texts()
        check("4.4 Sonuç türüne göre filtre (SQLi)", len(pills) > 0 and all("SQLi" in t for t in pills), f"{len(pills)} SQLi kaydı")
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / "04b_gecmis_filtre_sqli.png", full_page=True)
        page.click(".seg-btn[data-filter=safe]")
        page.wait_for_timeout(500)
        pills = page.locator("#histTable .pill").all_inner_texts()
        check("4.4 Sonuç türüne göre filtre (Güvenli)", len(pills) > 0 and all("Güvenli" in t for t in pills), f"{len(pills)} güvenli kayıt")

        page.click(".seg-btn[data-filter=all]")
        page.wait_for_timeout(400)
        page.locator("#histTable tbody tr").first.click()
        check("4.4 Geçmişten kayıt açma", "active" in page.locator("#screen-result").get_attribute("class"))
        page.click("[data-screen=history]")
        page.wait_for_selector("#histTable tbody tr")
        page.click("#clearHist")
        page.wait_for_selector("#confirmDlg[open]")
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / "04c_gecmis_temizle_onay.png")
        page.click("#confirmDlg button[value=ok]")
        page.wait_for_timeout(700)
        check("4.4 Geçmişi tamamen temizleme", page.locator("#histTable tbody tr").count() == 0,
              page.locator("#histCounts").inner_text())

        check("Tarayıcı konsolunda JavaScript hatası yok", not console_errors, "; ".join(console_errors[:3]))
        browser.close()

    failed = [r for r in RESULTS if not r[1]]
    (ROOT / "outputs" / "ui_test_results.json").write_text(json.dumps({
        "tarih": datetime.datetime.now().isoformat(timespec="seconds"), "tarayici": "Microsoft Edge (headless)",
        "kontroller": [{"ad": n, "gecti": ok, "bilgi": i} for n, ok, i in RESULTS]}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} kontrol geçti. Ekran görüntüleri: {SHOTS}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
