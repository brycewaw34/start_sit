"""
Saves the pick'em page's picks before kickoff, so they can be graded later.

Opens picks.html#log in headless Chrome (the page computes its picks for a 20-person pool in every mode and
writes them into a hidden JSON block), then merges them into data/pick_log_<season>.json. Each game's entry
is overwritten on every run until that game kicks off, so the saved picks are the last ones shown before kickoff.
Standard library only. Never fails the workflow: if Chrome isn't there, it just says so.
"""

import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def chrome():
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    return None


def main():
    exe = chrome()
    if not exe:
        print("pick log: no headless Chrome found, skipped")
        return
    url = (HERE / "picks.html").as_uri() + "#log"
    try:
        dom = subprocess.run([exe, "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=60000",
                              "--dump-dom", url], capture_output=True, text=True, timeout=600).stdout
    except Exception as e:  # noqa: BLE001
        print(f"pick log: headless Chrome failed ({e}), skipped")
        return
    m = re.search(r'<script[^>]*id="pick-log"[^>]*>(.*?)</script>', dom, re.S)
    if not m:
        print("pick log: page didn't produce picks, skipped")
        return
    data = json.loads(m.group(1))
    if not data.get("games"):
        print("pick log: no open games this week")
        return
    path = HERE / "data" / f"pick_log_{data['season']}.json"
    log = json.loads(path.read_text()) if path.exists() else {"season": data["season"], "weeks": {}}
    wk = log["weeks"].setdefault(str(data["week"]), {"games": {}, "modes": {}})
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    for key, g in data["games"].items():
        if g.get("kick") and g["kick"] <= now:
            continue  # already started: keep what was saved before kickoff
        wk["games"][key] = dict(g, picks={mode: data["modes"][mode]["picks"].get(key) for mode in data["modes"]},
                                saved=now)
    for mode, v in data["modes"].items():
        wk["modes"][mode] = {"win_week": v["win_week"], "exp_wins": v["exp_wins"], "saved": now}
    path.write_text(json.dumps(log, separators=(",", ":")))
    print(f"pick log: week {data['week']}, {len(data['games'])} open games saved "
          f"(win-the-week picks {sum(1 for k, g in data['games'].items() if data['modes']['week']['picks'][k] != g['fav'])} upsets)")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"pick log: error ({e}), skipped")
    sys.exit(0)
