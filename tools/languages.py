"""Refresh tools/languages.json.

Public repos are re-measured with `gh api repos/bright-kumedzro/<repo>/languages`.
The private portfolio numbers are kept from the JSON (measured locally, never fetched).
Run: python tools/languages.py   then   BK_INPUTS=... python tools/build.py
"""
import json, os, subprocess, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "languages.json")

def fetch(repo):
    out = subprocess.run(["gh", "api", "repos/bright-kumedzro/%s/languages" % repo], capture_output=True, text=True, check=True).stdout
    return json.loads(out)

def totals(data):
    t = {}
    for langs in list(data["public"].values()) + [data["private"]["portfolio"]]:
        for k, v in langs.items():
            t[k] = t.get(k, 0) + v
    return dict(sorted(t.items(), key=lambda kv: -kv[1]))

if __name__ == "__main__":
    data = json.load(open(PATH, encoding="utf-8"))
    data["public"] = {r: fetch(r) for r in data["public"]}
    data["totals"] = totals(data)
    data["date"] = datetime.date.today().isoformat()
    json.dump(data, open(PATH, "w", encoding="utf-8"), indent=2)
    print({k: round(100 * v / sum(data["totals"].values()), 1) for k, v in data["totals"].items()})
