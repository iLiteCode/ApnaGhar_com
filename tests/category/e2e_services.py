"""Our Services QA against http://localhost:4000 (msedge)."""
import sys, re
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
errors, filt = [], []
def sect(pg):
    pg.wait_for_selector(".sv-section", state="attached", timeout=90000)
    pg.evaluate("document.querySelector('.sv-section').scrollIntoView({block:'center'})")
    pg.wait_for_timeout(2500)
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", args=["--disable-features=LocalNetworkAccessChecks"])
    for name, w, h in [("desktop", 1440, 900), ("tablet", 820, 1100), ("mobile", 390, 844)]:
        pg = b.new_context(viewport={"width": w, "height": h}).new_page()
        pg.on("console", lambda m, n=name: errors.append((n, m.text)) if m.type == "error" else None)
        pg.on("requestfailed", lambda r, n=name: errors.append((n, "REQFAIL " + r.url)))
        pg.goto("http://localhost:4000/", wait_until="domcontentloaded")
        sect(pg)
        pg.locator(".sv-section").screenshot(path=str(OUT / f"svc_{name}.png"))
        bx = [pg.locator(".sv-card").nth(i).bounding_box() for i in range(4)]
        print(name, "scrollW", pg.evaluate("document.documentElement.scrollWidth"), [(round(x['x']), round(x['y']), round(x['width']), round(x['height'])) for x in bx])
        if name == "desktop":
            def rq(r):
                if "search_location" in r.url or "filter_property" in r.url:
                    filt.append((r.url[-20:], re.findall(r'name="(\w+)"\r\n\r\n(.*?)\r\n', r.post_data or "")))
            pg.on("request", rq)
            for i in range(4):
                filt.clear()
                pg.locator(".sv-card").nth(i).click()
                pg.wait_for_timeout(9000)
                print("card", i, pg.url.replace("http://localhost:4000", ""), "cards listed:", pg.locator("text=/₹/").count(), "reqs:", [(u, [kv for kv in f if kv[0] in ("building_type","property_type","property_category_type")]) for u, f in filt][:2])
                pg.goto("http://localhost:4000/", wait_until="domcontentloaded"); sect(pg)
            pg.locator(".sv-all").click(); pg.wait_for_timeout(2000)
            print("view all ->", pg.url)
    b.close()
print("errors:", sorted(set(errors)))
