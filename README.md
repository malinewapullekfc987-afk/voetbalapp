# VoetbalRadar

Gratis voetbalanalyse-app (PWA) voor **KFC Pulle** en **KFC Heidebloem Pulderbos**, met officiele standen, uitslagen, programma en eindstandvoorspellingen. Werkt zonder Claude, zonder abonnement en zonder betaalde diensten.

**App:** https://malinewapullekfc987-afk.github.io/voetbalapp/

Open de link in Chrome op Android en kies menu -> *App installeren*.

## Hoe het werkt

1. **GitHub Actions** haalt elke 3 uur de gegevens op bij Voetbal Vlaanderen (`.github/workflows/update.yml`). Dat gebeurt ook als de app gesloten is.
2. `pipeline/update.py` rekent de stand na uit de wedstrijden en **vergelijkt die met de officiele stand**. Het resultaat van die controle staat per reeks in de app.
3. Het model (`engine/`) berekent met Poisson-sterktes en Monte Carlo de kans op elke eindpositie. De app voert dezelfde simulatie ook zelf uit in de browser: *Snelle analyse* (1.000) of *Uitgebreid* (20.000 simulaties).
4. Elke wedstrijdvoorspelling wordt 14 dagen voor de wedstrijd **onveranderlijk** vastgelegd (`data/predictions/`) en na de officiele uitslag beoordeeld (tabblad Nauwkeurigheid).
5. De app (`docs/`) is volledig statisch en wordt door GitHub Pages gehost.

## Technologieen

Python 3.12 (numpy) voor gegevens en model, SQLite-schema in `db/schema.sql`, vanilla JavaScript + SVG voor de app, service worker voor offline gebruik, GitHub Actions en GitHub Pages voor hosting, ntfy.sh voor meldingen.

## Gegevensbron

`scraper/vv.py` gebruikt de gegevensaanroepen die voetbalvlaanderen.be zelf gebruikt (officiele bron, geen browser nodig). Als de site deze aanroepen wijzigt, krijgt de update een foutmelding en blijven de laatste gegevens staan; draai dan de workflow *Discover* opnieuw om de nieuwe aanroepen te vinden.

Bevestigde regels (gecontroleerd tegen de officiele standen): een forfait door een ploeg telt mee met de uitslag (meestal 5-0), een forfait door beide ploegen telt als nederlaag met 5 tegendoelpunten voor elk, en algemeen niet-opkomen telt niet mee.

## Meldingen

Gratis via de app **ntfy**. Open in de app-instellingen de gewenste kanalen: uitslagen, voorspelling, herinnering, programma. Jij geeft toestemming in ntfy en kiest zelf welke kanalen actief zijn.

## Beperkingen (eerlijk)

- Gratis hosting garandeert geen 100% beschikbaarheid. Geplande GitHub Actions kunnen vertragen of uitvallen; een publieke repository wordt na lange inactiviteit mogelijk gepauzeerd.
- Gegevens zijn maximaal enkele uren oud, niet real time.
- **Nog niet beschikbaar:** vorige seizoenen en onderlinge resultaten van vorige seizoenen (dus ook geen gewicht van oudere resultaten), doorschuivende jeugdspelers, professionele clubs (andere bron nodig), en de officiele tiebreak-regels per reeks (nu: punten, winst, doelsaldo, doelpunten voor; de officiele stand blijft leidend).
- Jeugdreeksen tot ongeveer U10 hebben geen klassement in de bron; de app toont dan alleen programma.
- Een voorspelling is een berekende waarschijnlijkheid, geen zekerheid. De getoonde betrouwbaarheid meet de stabiliteit van de simulatie; hoe goed het model echt is, blijkt pas uit het tabblad Nauwkeurigheid.

## Een club toevoegen

Zet het club-id (uit de url op voetbalvlaanderen.be) in `config/clubs.json`. Bij de volgende update verschijnt de club met al haar ploegen.

## Testen

`python3 -m unittest discover -s tests` (22 tests; een deel gebruikt echte antwoorden uit `data/discovery2`, de rest nep-ploegen).
