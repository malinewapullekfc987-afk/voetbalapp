"""Derde verkenning: ploegenlijst per club en reekspagina. Bewaart GraphQL-aanroepen + alle links."""
import json, pathlib, traceback
from playwright.sync_api import sync_playwright

BASE = "https://www.voetbalvlaanderen.be"
OUT = pathlib.Path("data/discovery3")
STEPS = [
    ("club_pulle_ploegen", f"{BASE}/club/1898/ploegen"),
    ("club_pulderbos_ploegen", f"{BASE}/club/1273/ploegen"),
    ("team_pulle_overzicht", f"{BASE}/club/1898/ploeg/383497/overzicht"),
]

def links(page):
    return page.evaluate("""() => [...document.querySelectorAll('a[href]')].map(a => [a.innerText.trim().slice(0,80), a.getAttribute('href')])""")

def run(pw):
    OUT.mkdir(parents=True, exist_ok=True)
    browser = pw.chromium.launch()
    page = browser.new_context(locale="nl-BE", viewport={"width": 1280, "height": 2400}).new_page()
    log, cur = [], ["start"]

    def on_response(r):
        try:
            if "/graphql" not in r.url or r.request.method != "POST":
                return
            j = json.loads(r.request.post_data or "{}")
            fn = f"gql_{len(log):03d}_{j.get('operationName')}.json"
            (OUT / fn).write_text(r.text()[:600000])
            log.append({"op": j.get("operationName"), "variables": j.get("variables"),
                        "hash": j.get("extensions", {}).get("persistedQuery", {}).get("sha256Hash"),
                        "step": cur[0], "file": fn})
        except Exception as e:
            log.append({"error": str(e)})

    page.on("response", on_response)

    def visit(name, url):
        cur[0] = name
        try:
            page.goto(url, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(2500)
            (OUT / f"{name}.txt").write_text(page.inner_text("body")[:100000])
            (OUT / f"{name}_links.json").write_text(json.dumps(links(page), indent=0, ensure_ascii=False))
            page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
            log.append({"note": f"bezocht {name}", "url": page.url})
        except Exception:
            log.append({"note": f"fout {name}", "error": traceback.format_exc()[-600:]})

    for name, url in STEPS:
        visit(name, url)
    # reekspagina: volg de eerste link naar een reeks vanaf het teamoverzicht
    try:
        ls = links(page)
        series = [h for t, h in ls if h and ("serie" in h.lower() or "reeks" in h.lower() or "competitie/" in h.lower())]
        log.append({"note": "reekslinks", "links": series[:10]})
        if series:
            h = series[0]
            visit("reeks", h if h.startswith("http") else BASE + h)
            ls2 = links(page)
            log.append({"note": "links op reekspagina", "links": [h2 for t, h2 in ls2][:60]})
            for label in ["Kalender en uitslagen", "Rangschikking", "Klassement"]:
                try:
                    cur[0] = f"reeks_{label}"
                    page.get_by_text(label, exact=False).first.click(timeout=6000)
                    page.wait_for_load_state("networkidle", timeout=30000)
                    page.wait_for_timeout(2000)
                    (OUT / f"reeks_{label[:6]}.txt").write_text(page.inner_text("body")[:100000])
                    log.append({"note": f"geklikt {label}", "url": page.url})
                except Exception:
                    log.append({"note": f"klik mislukt {label}"})
    except Exception:
        log.append({"note": "reeksfout", "error": traceback.format_exc()[-600:]})
    (OUT / "summary.json").write_text(json.dumps(log, indent=1, ensure_ascii=False))
    browser.close()

if __name__ == "__main__":
    with sync_playwright() as pw:
        run(pw)
