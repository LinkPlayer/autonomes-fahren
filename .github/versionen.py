"""Versionen aus versionen.json: VERSIONEN.md erzeugen (--md) oder fehlende GitHub-Releases anlegen (--github).

--github laeuft in der GitHub-Action .github/workflows/versionen.yml (nach jedem Merge in main, der versionen.json
aendert, oder von Hand unter Actions -> "Versionen als Releases" -> Run workflow). Vorhandene Releases bleiben,
wie sie sind.
"""
import json
import os
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
REPO_ORDNER = os.path.dirname(HIER)
GITHUB = "https://github.com/LinkPlayer/autonomes-fahren"


def laden():
    with open(os.path.join(REPO_ORDNER, "versionen.json"), encoding="utf-8") as f:
        return json.load(f)["versionen"]


def notizen(v):
    wo = ("Stand von `main` nach %s" % v["pr"]) if v["pr"].startswith("PR") else ("Stand im %s" % v["pr"])
    return "%s\n\n%s, Commit %s (%s)." % (v["text"], wo, v["commit"][:7], v["datum"])


def md():
    vs = laden()
    z = ["# Versionen", "",
         "Jede Zwischenversion, die in `main` übernommen wurde. Neueste oben. „ansehen“ zeigt den Stand auf GitHub, "
         "„ZIP“ lädt ihn herunter. Dieselben Versionen gibt es als Releases (Tags), sobald die GitHub-Action "
         "`versionen.yml` gelaufen ist.", "",
         "Versionsnummern nach SemVer (vMAJOR.MINOR.PATCH): 2.0 vor dem ersten Fahren `v2.0.0-alpha.N`, nach den "
         "ersten erfolgreichen Fahrten `v2.0.0-beta.N`, dann `v2.0.0`. Danach Fehlerbehebung = PATCH (z. B. 2.0.1), "
         "neue Funktion = MINOR (z. B. 2.1.0).", "",
         "Erzeugt aus `versionen.json` mit `python .github/versionen.py --md`, nicht von Hand ändern.", "",
         "| Version | Datum | Was | Links |", "|---|---|---|---|"]
    for v in reversed(vs):
        art = {"stabil": " **(stabil)**", "vorab": " (Vorabversion)"}.get(v["art"], "")
        text = v["text"].split("\n\n")[0].replace("\n", " ").replace("|", "/")
        if len(text) > 260:
            text = text[:257].rsplit(" ", 1)[0] + " …"
        if "**Achtung:**" in v["text"]:
            text += " **Achtung:** " + v["text"].split("**Achtung:**", 1)[1].strip().replace("\n", " ")
        z.append("| %s%s | %s | %s | [ansehen](%s/tree/%s) · [ZIP](%s/archive/%s.zip) |" % (
            v["version"], art, v["datum"], text, GITHUB, v["commit"], GITHUB, v["commit"]))
    with open(os.path.join(REPO_ORDNER, "VERSIONEN.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(z) + "\n")
    print("VERSIONEN.md: %d Versionen" % len(vs))


def github():
    for v in laden():
        if subprocess.run(["gh", "release", "view", v["version"]], capture_output=True).returncode == 0:
            print("%s gibt es schon" % v["version"])
            continue
        cmd = ["gh", "release", "create", v["version"], "--target", v["commit"], "--title", v["titel"],
               "--notes", notizen(v)]
        if v["art"] == "vorab":
            cmd.append("--prerelease")
        cmd.append("--latest=%s" % ("true" if v["art"] == "stabil" else "false"))
        subprocess.run(cmd, check=True)
        print("%s angelegt" % v["version"])


if __name__ == "__main__":
    if "--md" in sys.argv:
        md()
    elif "--github" in sys.argv:
        github()
    else:
        print(__doc__)
