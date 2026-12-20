"""Verkenningsronde: laadt Voetbal Vlaanderen-pagina's in een echte browser en bewaart
wat de pagina ophaalt (JSON-aanroepen), de zichtbare tekst en een schermafbeelding.
Bedoeld om te ontdekken waar de echte data vandaan komt. Maakt zelf geen data aan."""
import json, pathlib, re, traceback
from playwright.sync_api import sync_playwright

URLS = {
    "pulle_u17": "https://www.voetbalvlaanderen.be/club/1898/ploeg/383497/overzicht",
    "pulderbos": "https://www.voetbalvlaanderen.be/club/1273/ploeg/387309/overzicht",
}
OUT = pathlib.Path("data/discovery")
TAB_RE = re.compile(r"klassement|rangschikking|kalender|uitslag|wedstrijd", re.I)
COOKIE_RE = re.compile(r"accepteer|akkoord|alles toestaan|allow all|accept", re.I)

def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "x"

def snapshot(page, out, label):
    try:
        (out / f"{label}.txt").write_text(page.inner_text("body")[:200000])
        (out / f"{label}.html").write_text(page.content()[:600000])
        page.screenshot(path=str(out / f"{label}.png"), full_page=True)
    except Exception:
        (out / f"{label}.error.txt").write_text(traceback.format_exc())

def run(name, url, pw):
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    log = []
    browser = pw.chromium.launch()
    ctx = browser.new_context(locale="nl-BE", viewport={"width": 1280, "height": 1800})
    page = ctx.new_page()

    def on_response(r):
        try:
            ct = r.headers.get("content-type", "")
            kind = r.request.resource_type
            entry = {"url": r.url, "status": r.status, "type": kind, "content_type": ct}
            if kind in ("xhr", "fetch"):
                entry["method"] = r.request.method
                pd = r.request.post_data
                if pd:
                    entry["post_data"] = pd[:2000]
                if "json" in ct:
                    body = r.text()
                    entry["size"] = len(body)
                    fn = f"resp_{len(log):03d}.json"
                    (out / fn).write_text(body[:300000])
                    entry["file"] = fn
            log.append(entry)
        except Exception as e:
            log.append({"url": r.url, "error": str(e)})

    page.on("response", on_response)
    try:
        resp = page.goto(url, wait_until="networkidle", timeout=60000)
        log.append({"note": "eerste pagina", "status": resp.status if resp else None})
        for b in page.get_by_role("button").all()[:30]:
            try:
                if COOKIE_RE.search(b.inner_text(timeout=500) or ""):
                    b.click(timeout=2000); page.wait_for_timeout(1500); break
            except Exception:
                pass
        snapshot(page, out, "00_overzicht")
        labels = []
        for el in page.locator("a, button, [role=tab]").all()[:200]:
            try:
                t = (el.inner_text(timeout=300) or "").strip().split("\n")[0]
                if t and len(t) < 40 and TAB_RE.search(t) and t not in labels:
                    labels.append(t)
            except Exception:
                pass
        log.append({"note": "gevonden tabbladen", "labels": labels})
        for i, label in enumerate(labels[:6], 1):
            try:
                page.goto(url, wait_until="networkidle", timeout=60000)
                page.get_by_text(label, exact=True).first.click(timeout=5000)
                page.wait_for_load_state("networkidle", timeout=30000)
                page.wait_for_timeout(1500)
                snapshot(page, out, f"{i:02d}_{slug(label)}")
                log.append({"note": f"geklikt op {label}", "url_na_klik": page.url})
            except Exception:
                log.append({"note": f"klik mislukt: {label}", "error": traceback.format_exc()[-600:]})
    except Exception:
        log.append({"note": "fout", "error": traceback.format_exc()[-1500:]})
    (out / "summary.json").write_text(json.dumps(log, indent=1, ensure_ascii=False))
    browser.close()

if __name__ == "__main__":
    with sync_playwright() as pw:
        for n, u in URLS.items():
            run(n, u, pw)
