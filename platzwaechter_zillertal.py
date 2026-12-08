#!/usr/bin/env python3
"""
Platzwächter für: YOUNGSTAR TRAVEL Ski-/Snowboardfreizeit Zillertal Arena
Termin: 02.01. - 08.01. (Buchungscode 27-GER330-02WJ)

Einrichtung (einmalig):
    pip install playwright
    playwright install chromium

Start:
    python3 platzwaechter_zillertal.py            # dauerhaft überwachen
    python3 platzwaechter_zillertal.py --einmal   # nur einmal prüfen und anzeigen,
                                                  # was das Skript auf der Seite sieht
    python3 platzwaechter_zillertal.py --test     # Testnachricht an ntfy
"""

import os
import random
import sys
import time
import urllib.request
from playwright.sync_api import sync_playwright

# Die Buchungstabelle ("Weihnachten") ist ein eingebettetes Widget von camps.digital
URL = ("https://pf.camps.digital/#/termin-tabelle?pf-anbieter-id=3&pf-subdomain=my"
       "&pf-host-id=15D&pf-theme-color=0097db&pf-bg-color=fafafa&destination_id=330")

# Woran das Skript die richtige Zeile erkennt (erster Treffer zählt)
CODE = "27-330-02WJ"   # Reise mit Bus-Abfahrt 01.01.27, Rückkehr 08.01.

NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "yst-zillertal-0201-k7f3q9")   # in der ntfy-App genau dieses Topic abonnieren
CHECK_INTERVALL_MIN = 5

AUSGEBUCHT = ["ausgebucht", "ausverkauft", "warteliste", "belegt", "voll", "auf anfrage"]
FREI = ["buchen", "verfügbar", "anmelden"]


def ntfy(titel: str, text: str, prio: str = "urgent"):
    req = urllib.request.Request(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=text.encode("utf-8"),
        headers={"Title": titel.encode("utf-8"), "Priority": prio,
                 "Click": "https://youngstar-travel.de/jugendreisen/ski-snowboardcamp-zillertal-arena/"},
    )
    urllib.request.urlopen(req, timeout=15)


def hole_zeile(page) -> str:
    """Lädt das Widget und gibt den Textblock rund um den 02.01.-Termin zurück."""
    page.goto(URL, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(3000)
    text = page.inner_text("body")
    open("letzter_stand.txt", "w", encoding="utf-8").write(text)  # zum Nachschauen
    zeilen = [z.strip() for z in text.splitlines() if z.strip()]
    for i, z in enumerate(zeilen):
        if CODE in z:
            # Der Code steht am Anfang einer Tabellenzeile: lesen bis zum nächsten Code
            ende = min(i + 15, len(zeilen))
            for j in range(i + 1, min(i + 15, len(zeilen))):
                if "27-330-" in zeilen[j]:
                    ende = j
                    break
            return " | ".join(zeilen[i:ende])
    return ""


def bewerte(zeile: str) -> str:
    low = zeile.lower()
    if not zeile:
        return "unbekannt"
    if any(w in low for w in AUSGEBUCHT):
        return "ausgebucht"
    if any(w in low for w in FREI):
        return "frei"
    return "unklar"


def main():
    if "--test" in sys.argv:
        ntfy("Test", "Platzwächter funktioniert.", "default")
        print("Testnachricht gesendet.")
        return

    with sync_playwright() as p:
        try:
            if "--cloud" in sys.argv:
                browser = p.chromium.launch(channel="chrome", headless=True)
            else:
                browser = p.chromium.launch(headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        if "--cloud" in sys.argv:
            # Einmal prüfen, ohne Gedächtnis (für GitHub Actions)
            zeile = hole_zeile(page)
            status = bewerte(zeile)
            print(status, "|", zeile[:200])
            if status in ("frei", "unklar"):
                ntfy("🎉 Platz frei? Zillertal 01.-08.01.",
                     f"Status: '{status}'.\n{zeile[:300]}\nJetzt prüfen und buchen!")
            browser.close()
            return

        if "--einmal" in sys.argv:
            zeile = hole_zeile(page)
            print("Gefundene Zeile:", zeile or "(nichts gefunden, siehe letzter_stand.txt)")
            print("Bewertung:", bewerte(zeile))
            browser.close()
            return

        letzte_zeile, letzter_status, fehler = None, None, 0
        print(f"Überwache Termin 02.01.-08.01. alle ~{CHECK_INTERVALL_MIN} Min. (Strg+C beendet)")
        while True:
            try:
                zeile = hole_zeile(page)
                status = bewerte(zeile)
                fehler = 0
                print(time.strftime("%H:%M:%S"), status, "|", zeile[:120])

                if letzte_zeile is None:
                    ntfy("Platzwächter läuft",
                         f"Aktueller Stand: {status}\n{zeile[:300]}", "default")
                elif status == "frei" or (letzter_status == "ausgebucht" and status != "ausgebucht"):
                    ntfy("🎉 Platz frei? Zillertal 02.-08.01.",
                         f"Status geändert auf '{status}'.\n{zeile[:300]}\nJetzt prüfen und buchen!")
                    print("Alarm gesendet. Beende.")
                    break
                elif zeile != letzte_zeile and status != "ausgebucht":
                    ntfy("Änderung auf Buchungsseite", zeile[:300], "high")

                letzte_zeile, letzter_status = zeile, status
            except Exception as e:
                fehler += 1
                print("Fehler:", e)
                if fehler == 6:
                    try:
                        ntfy("Platzwächter: Problem", f"6 Fehler in Folge: {e}", "high")
                    except Exception:
                        pass
            time.sleep(CHECK_INTERVALL_MIN * 60 + random.randint(0, 60))
        browser.close()


if __name__ == "__main__":
    main()
