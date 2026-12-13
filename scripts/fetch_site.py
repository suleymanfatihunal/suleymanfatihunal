"""Siteyi gerçek bir tarayıcıyla (Playwright/Chromium) açıp ham HTML'ini kaydeder.

Barındırma firmasının bot koruması (__test çerezi) düz isteklerde JavaScript ister;
tarayıcı bu adımı kendisi geçer, sonra aynı çerezlerle sayfanın ham hâli indirilir.
Kullanım:  python scripts/fetch_site.py https://suleymanfatihunal.com.tr site.html
"""
import sys

from playwright.sync_api import sync_playwright

url, out = sys.argv[1].rstrip("/"), sys.argv[2]
with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(locale="tr-TR")
    page = ctx.new_page()
    page.goto(url + "/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector("#about", timeout=60000)  # bot korumasını geçip asıl sayfaya ulaştık
    # Ham HTML'i tarayıcının kendi ağ katmanıyla iste (sitenin sertifika zinciri eksik olduğu
    # için Node tabanlı istekler hata veriyor, Chromium ise bunu kendisi tamamlıyor).
    raw = page.evaluate("async () => { const r = await fetch('/index.php', {credentials: 'include'}); return r.ok ? await r.text() : ''; }")
    if 'id="about"' not in raw:
        raw = page.content()  # yedek: tarayıcıdaki DOM
    browser.close()
with open(out, "w", encoding="utf-8") as f:
    f.write(raw)
print(f"{len(raw)} bayt indirildi")
