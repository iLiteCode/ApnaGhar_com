"""Explore-by-Category QA against http://localhost:4000 (msedge)."""
import sys, requests
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
api = requests.get("http://localhost:8000/cust_api/home_data/", timeout=20) if False else None
errors = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", args=["--disable-features=LocalNetworkAccessChecks"])
    for name, w, h in [("desktop", 1440, 900), ("tablet", 820, 1100), ("mobile", 390, 844)]:
        ctx = b.new_context(viewport={"width": w, "height": h})
        pg = ctx.new_page()
        pg.on("console", lambda m: errors.append((name, m.text)) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append((name, str(e))))
        pg.goto("http://localhost:4000/", wait_until="networkidle")
        sec = pg.locator(".cc-section")
        pg.wait_for_selector(".cc-count:not(.is-loading)", state="attached", timeout=90000)  # home API can take ~30s locally
        pg.evaluate("document.querySelector('.cc-section').scrollIntoView({block:'center'})")
        pg.wait_for_timeout(2500)
        sec.screenshot(path=str(OUT / f"cat_{name}.png"))
        counts = pg.locator(".cc-count").all_inner_texts()
        sw = pg.evaluate("document.documentElement.scrollWidth")
        boxes = [pg.locator(".cc-card").nth(i).bounding_box() for i in range(3)]
        print(name, "counts", counts, "scrollWidth", sw, "vw", w, "cards", [(round(x['x']), round(x['y']), round(x['width']), round(x['height'])) for x in boxes])
        if name == "desktop":
            for i, path in enumerate(["/advisordashboard?label=Owner", "/advisordashboard?label=Builder", "/upcomingproject"]):
                pg.locator(".cc-card").nth(i).click()
                pg.wait_for_timeout(1500)
                print("click", i, "->", pg.url.replace("http://localhost:4000", ""), "expected", path)
                pg.goto("http://localhost:4000/", wait_until="domcontentloaded")
                pg.wait_for_selector(".cc-count:not(.is-loading)", state="attached", timeout=90000)
                pg.evaluate("document.querySelector('.cc-section').scrollIntoView({block:'center'})")
                pg.wait_for_timeout(1500)
        ctx.close()
    b.close()
print("console errors:", errors)
