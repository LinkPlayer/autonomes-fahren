"""Matten-Bilder fuer `cam_calib pose` umbenennen: 0000.bmp ... -> a1.bmp, a2.bmp, b1.bmp ...

mat_capture.py speichert jedes Bild als mat/NNNN.bmp (Zaehler ab 0000). Fuer den Pose-Fit
muss jede Datei mit dem Buchstaben der Station beginnen. Statt jede Datei von Hand
umzubenennen, die Nummernbereiche je Station angeben:

    python umbenennen.py <ordner> A=0-5 B=6-11 C=12-17 D=18-23

Einzelne Nummern gehen auch:  A=0,1,2,4  (z. B. wenn Bild 3 verwackelt war - dann
einfach weglassen; nicht genannte Bilder bleiben unveraendert und werden vom Pose-Fit
uebersprungen).

Es wird nichts ueberschrieben. Mit --probe wird nur angezeigt, was passieren wuerde.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def nummern(text: str) -> list[int]:
    out: list[int] = []
    for teil in text.split(","):
        teil = teil.strip()
        if not teil:
            continue
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", teil)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if b < a:
                raise ValueError(f"Bereich {teil}: Ende kleiner als Anfang")
            out.extend(range(a, b + 1))
        elif teil.isdigit():
            out.append(int(teil))
        else:
            raise ValueError(f"'{teil}' ist keine Nummer und kein Bereich")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ordner", type=Path)
    ap.add_argument("zuordnung", nargs="+", help="z. B. A=0-5 B=6-11 C=12-17 D=18-23")
    ap.add_argument("--probe", action="store_true", help="nur anzeigen, nichts umbenennen")
    a = ap.parse_args()

    dateien = {int(p.stem): p for p in a.ordner.iterdir()
               if p.is_file() and p.suffix.lower() == ".bmp" and p.stem.isdigit()}
    plan: list[tuple[Path, Path]] = []
    benutzt: set[int] = set()
    for eintrag in a.zuordnung:
        if "=" not in eintrag:
            print(f"'{eintrag}': Format ist STATION=NUMMERN, z. B. A=0-5")
            return 2
        station, liste = eintrag.split("=", 1)
        station = station.strip().upper()
        if station not in {"A", "B", "C", "D"}:
            print(f"Station '{station}' gibt es nicht (A, B, C, D)")
            return 2
        for lfd, nr in enumerate(nummern(liste), start=1):
            if nr in benutzt:
                print(f"Nummer {nr} ist mehreren Stationen zugeordnet")
                return 2
            benutzt.add(nr)
            if nr not in dateien:
                print(f"Bild {nr:04d}.bmp fehlt im Ordner")
                return 2
            ziel = a.ordner / f"{station.lower()}{lfd}.bmp"
            if ziel.exists():
                print(f"{ziel.name} gibt es schon - es wird nichts ueberschrieben")
                return 2
            plan.append((dateien[nr], ziel))

    for alt, neu in plan:
        print(f"{alt.name} -> {neu.name}")
        if not a.probe:
            alt.rename(neu)
    rest = sorted(set(dateien) - benutzt)
    if rest:
        print("nicht zugeordnet (bleiben so):", ", ".join(f"{n:04d}.bmp" for n in rest))
    print("(Probelauf - nichts umbenannt)" if a.probe else f"{len(plan)} Dateien umbenannt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
