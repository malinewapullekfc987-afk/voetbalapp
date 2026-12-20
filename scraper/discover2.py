"""Tweede verkenning: klikt op 'Kalender en uitslagen', bewaart alle GraphQL-aanroepen
(naam, variabelen, hash, antwoord) en test of dezelfde aanroep ook zonder browser werkt."""
import json, pathlib, traceback, urllib.request
from playwright.sync_api import sync_playwright

BASE = "https://www.voetbalvlaanderen.be"
TEAMS = {"pulle_u17": ("1898", "383497"), "pulderbos": ("1273", "387309")}
LABELS = ["Kalender en uitslagen", "Volledige kalender"]
OUT = pathlib.Path("data/discovery2")
RANK_HASH = "18a00fb0be3d9ac68294cba3c1542b0f48e52a1de5e792a158557f4ce78b9cf1"

def run(name, club, team, pw):
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    log = []
    browser = pw.chromium.launch()
    page = browser.new_context(locale="nl-BE", viewport={"width": 1280, "height": 2400}).new_page()

    def on_response(r):
        try:
            if "/graphql" not in r.url or r.request.method != "POST":
                return
            j = json.loads(r.request.post_data or "{}")
            fn = f"gql_{len(log):03d}_{j.get('operationName')}.json"
            (out / fn).write_text(r.text()[:400000])
            log.append({"op": j.get("operationName"), "variables": j.get("variables"),
                        "hash": j.get("extensions", {}).get("persistedQuery", {}).get("sha256Hash"),
                        "step": current[0], "file": fn})
        except Exception as e:
            log.append({"error": str(e)})

    current = ["start"]
    page.on("response", on_response)
    try:
        page.goto(f"{BASE}/club/{club}/ploeg/{team}/overzicht", wait_until="networkidle", timeout=60000)
        for label in LABELS:
            current[0] = label
            try:
                page.get_by_text(label, exact=False).first.click(timeout=8000)
                page.wait_for_load_state("networkidle", timeout=30000)
                page.wait_for_timeout(2000)
                log.append({"note": f"geklikt: {label}", "url_na_klik": page.url})
                (out / f"txt_{label[:10].replace(' ', '_')}.txt").write_text(page.inner_text("body")[:100000])
                page.screenshot(path=str(out / f"img_{label[:10].replace(' ', '_')}.png"), full_page=True)
            except Exception:
                log.append({"note": f"klik mislukt: {label}", "error": traceback.format_exc()[-500:]})
    except Exception:
        log.append({"note": "fout", "error": traceback.format_exc()[-1000:]})
    (out / "summary.json").write_text(json.dumps(log, indent=1, ensure_ascii=False))
    browser.close()

def direct_probe():
    res = {}
    for name, (club, team) in TEAMS.items():
        body = json.dumps({"operationName": "getSeriesAndRankingsQuery",
                           "variables": {"teamId": team, "language": "nl"},
                           "extensions": {"persistedQuery": {"version": 1, "sha256Hash": RANK_HASH}}}).encode()
        req = urllib.request.Request(f"{BASE}/graphql", data=body, method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                res[name] = {"status": r.status, "start": r.read(300).decode("utf-8", "replace")}
        except Exception as e:
            res[name] = {"error": str(e)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "direct_probe.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))

if __name__ == "__main__":
    direct_probe()
    with sync_playwright() as pw:
        for n, (c, t) in TEAMS.items():
            run(n, c, t, pw)
