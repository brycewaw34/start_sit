#!/usr/bin/env python3
"""
Diamond Scout daily updater. Writes everything the page needs into
diamond_scout_startsit.html:

  - projections for every QB/RB/WR/TE: our model (model.py) blended with
    Sleeper's projection, using the mix that tested best (backtest.py)
  - teammate injury effects, projected targets/carries, usage trend
  - expected points vs actual over the last 3 games ("due for more" / "running hot")
  - last-3-game usage and fantasy points, defensive ranks, injury tags
  - Vegas lines (ESPN, DraftKings) and bye weeks
  - Next Gen Stats: separation, YAC over expected, rush yards over expected

Usage:
  python update_stats.py              auto-detects season and week
  python update_stats.py --week 6     force a specific week

Standard library only. If a required source fails, it exits without touching
the HTML so the page keeps its last good data.
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import datasrc as ds
import model

HERE = Path(__file__).resolve().parent
HTML_FILE = HERE / "diamond_scout_startsit.html"
SUMMARY = HERE / "data" / "backtest_summary.json"
CONFIG = HERE / "config.json"
LIVE_LOG = HERE / "data" / "live_log_{season}.json"

LAST_N = 3
DEF_WEEKS = 4
MAX_SEARCH_RANK = 400
DEFAULT_MODEL_WEIGHT = 0.5

ESPN_SCOREBOARD = ("https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
                   "?seasontype=2&week={week}&dates={season}")
ALL_TEAMS = ["ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN", "DET",
             "GB", "HOU", "IND", "JAX", "KC", "LAC", "LAR", "LV", "MIA", "MIN", "NE", "NO",
             "NYG", "NYJ", "PHI", "PIT", "SEA", "SF", "TB", "TEN", "WAS"]
DATA_START, DATA_END = "/*@@DATA@@*/", "/*@@END@@*/"


def r1(v):
    return round(v + 0.0, 1)


def week_range(weeks):
    if not weeks:
        return ""
    weeks = sorted(weeks)
    return f"Wk {weeks[0]}" if len(weeks) == 1 else f"Wks {weeks[0]}-{weeks[-1]}"


def read_page():
    if not HTML_FILE.exists():
        sys.exit(f"ERROR: {HTML_FILE.name} not found next to this script.")
    text = HTML_FILE.read_text(encoding="utf-8")
    if DATA_START not in text or DATA_END not in text:
        sys.exit("ERROR: data markers not found in the HTML.")
    block = text.split(DATA_START, 1)[1].split(DATA_END, 1)[0]
    prev = {}
    for m in re.finditer(r"^const (\w+)\s*=\s*(.*?);\s*$", block, re.M | re.S):
        try:
            prev[m.group(1)] = json.loads(m.group(2))
        except json.JSONDecodeError:
            pass
    return text, prev


def model_weight():
    try:
        return float(json.loads(SUMMARY.read_text())["best_blend"])
    except Exception:  # noqa: BLE001
        return DEFAULT_MODEL_WEIGHT


def espn_weight():
    """ESPN only joins the blend once the live log shows it actually helps."""
    try:
        return float(json.loads(SUMMARY.read_text()).get("espn_weight", 0))
    except Exception:  # noqa: BLE001
        return 0.0


def load_config():
    try:
        return json.loads(CONFIG.read_text())
    except Exception:  # noqa: BLE001
        return {}


def save_live_log(season, week, players, lines):
    """Freeze each player's projections before his game kicks off, for honest grading later."""
    path = Path(str(LIVE_LOG).format(season=season))
    log = json.loads(path.read_text()) if path.exists() else {"season": season, "weeks": {}}
    wk = log["weeks"].setdefault(str(week), {})
    for e in players:
        ln = lines.get(e["t"]) or {}
        if e["p"] not in ds.POSITIONS:
            continue  # only QB/RB/WR/TE are graded
        if ln.get("state", "pre") != "pre":
            continue  # game started: keep what was frozen before kickoff
        if not e.get("pj") or (e["pj"].get("ppr") or 0) < 3:
            wk.pop(e["id"], None)  # ruled out (or not worth a projection) before kickoff: drop any older entry
            continue
        wk[e["id"]] = {"t": e["t"], "p": e["p"], "f": e["pj"], "s": e.get("ps"), "m": e.get("pm"), "e": e.get("pe"),
                       "i": e.get("inj") or ""}
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(log, separators=(",", ":")))
    return len(wk)


# ── LINES (ESPN, falls back to nflverse) ────────────────────────────────────

def parse_details(details):
    if not details:
        return None, None
    m = re.match(r"\s*([A-Za-z]{2,4})\s+([-+]?\d+(?:\.\d+)?)", details)
    if m:
        return ds.team_code(m.group(1)), abs(float(m.group(2)))
    if re.search(r"\b(EVEN|PK|PICK)\b", details.upper()):
        return None, 0.0
    return None, None


def _num_line(s):
    """'+2.5' / '-3' / 'o40.5' / 'EVEN' -> float or None."""
    if s in (None, ""):
        return None
    s = str(s).strip().lower().lstrip("ou")
    if s in ("even", "pk", "pick"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return None


def _ml_prob(ml):
    """American odds string -> implied probability (with the book's cut still in)."""
    try:
        m = float(str(ml).replace("+", ""))
    except (TypeError, ValueError):
        return None
    if str(ml).upper() == "EVEN":
        m = 100.0
    return -m / (-m + 100) if m < 0 else 100 / (m + 100)


def market_info(odds, side):
    """Opening vs current spread, moneyline and total for one side ('home'/'away')."""
    other = "away" if side == "home" else "home"
    ps, ml, tot = odds.get("pointSpread") or {}, odds.get("moneyline") or {}, odds.get("total") or {}
    out = {}
    so, sc = _num_line(((ps.get(side) or {}).get("open") or {}).get("line")), _num_line(((ps.get(side) or {}).get("close") or {}).get("line"))
    if so is not None:
        out["spread_open"] = so
    if sc is not None:
        out["spread_now"] = sc
    for key, when in (("ml_open", "open"), ("ml", "close")):
        mine = ((ml.get(side) or {}).get(when) or {}).get("odds")
        theirs = ((ml.get(other) or {}).get(when) or {}).get("odds")
        pm, pt = _ml_prob(mine), _ml_prob(theirs)
        if mine:
            out[key] = mine
        if pm and pt:
            out[key + "_p"] = round(pm / (pm + pt), 4)  # cut removed
    to, tc = _num_line(((tot.get("over") or {}).get("open") or {}).get("line")), _num_line(((tot.get("over") or {}).get("close") or {}).get("line"))
    if to is not None:
        out["total_open"] = to
    fo = (odds.get(f"{side}TeamOdds") or {}).get("favoriteAtOpen")
    if fo is not None:
        out["fav_open"] = bool(fo)
    return out


def espn_lines(season, week, prev_lines, prev_week):
    data = ds.fetch_json(ESPN_SCOREBOARD.format(season=season, week=week))
    lines = {}
    for ev in data.get("events", []):
        comp = (ev.get("competitions") or [{}])[0]
        teams = {c.get("homeAway"): ds.team_code((c.get("team") or {}).get("abbreviation"))
                 for c in comp.get("competitors", [])}
        names = {c.get("homeAway"): ((c.get("team") or {}).get("shortDisplayName") or (c.get("team") or {}).get("name") or "")
                 for c in comp.get("competitors", [])}
        scores = {c.get("homeAway"): c.get("score") for c in comp.get("competitors", [])}
        recs = {}
        for c in comp.get("competitors", []):
            r = {}
            for rec in c.get("records") or []:
                nm = (rec.get("name") or rec.get("type") or "").lower()
                if nm in ("overall", "total", "ytd"):
                    r["all"] = rec.get("summary")
                elif "home" in nm:
                    r["home"] = rec.get("summary")
                elif "road" in nm or "away" in nm:
                    r["road"] = rec.get("summary")
            recs[c.get("homeAway")] = r
        home, away = teams.get("home"), teams.get("away")
        if not home or not away:
            continue
        status = comp.get("status") or ev.get("status") or {}
        state = (status.get("type") or {}).get("state") or "pre"
        kick = comp.get("date") or ev.get("date")
        odds = (comp.get("odds") or [None])[0] or {}
        total = odds.get("overUnder")
        fav, line = parse_details(odds.get("details"))
        for team, opp, is_home in ((home, away, True), (away, home, False)):
            e = {"opp": opp, "home": is_home, "state": state, "kick": kick, "impl": None, "total": None, "spread": None,
                 "name": names.get("home" if is_home else "away", ""),
                 "rec": recs.get("home" if is_home else "away") or None}
            e.update(market_info(odds, "home" if is_home else "away"))
            if state != "pre":
                mine, theirs = scores.get("home" if is_home else "away"), scores.get("away" if is_home else "home")
                if mine not in (None, "") and theirs not in (None, ""):
                    e["score"], e["opp_score"] = int(float(mine)), int(float(theirs))
            if total is not None and line is not None:
                t = float(total)
                if fav is None:
                    spread, impl = 0.0, t / 2
                elif team == fav:
                    spread, impl = -line, (t + line) / 2
                else:
                    spread, impl = line, (t - line) / 2
                e.update({"impl": round(impl, 2), "total": t, "spread": spread})
            else:
                old = (prev_lines or {}).get(team) if prev_week == week else None
                if old and old.get("opp") == opp and old.get("impl") is not None:
                    e.update({k: old[k] for k in ("impl", "total", "spread")})
                    e.update({k: v for k, v in old.items() if k in ("spread_open", "spread_now", "ml", "ml_p", "ml_open", "ml_open_p", "total_open", "fav_open") and k not in e})
            lines[team] = e
    return lines


# ── DISPLAY STATS (last 3 games, defense ranks) ──────────────────────────────

def volume_and_rz(pos, r):
    if pos == "QB":
        return r["patt"], r["rz_patt"] + r["rz_car"]
    if pos == "RB":
        return r["car"] + r["tgt"], r["rz_car"] + r["rz_tgt"]
    return r["tgt"], r["rz_tgt"]


def recent_stats(games, pos):
    recent = games[:LAST_N]
    if not recent:
        return {"g": 0}
    n = len(recent)
    snaps = [g["snp"] / g["tm_snp"] * 100 for g in recent if g.get("tm_snp")]
    vols, rzs = zip(*(volume_and_rz(pos, g) for g in recent))
    return {
        "g": n, "gp": len(games), "wks": sorted(g["week"] for g in recent),
        "snp": round(sum(snaps) / len(snaps)) if snaps else None,
        "vol": r1(sum(vols) / n), "rz": r1(sum(rzs) / n),
        "ppr": r1(sum(g["pts_ppr"] for g in recent) / n),
        "half": r1(sum(g["pts_half"] for g in recent) / n),
        "std": r1(sum(g["pts_std"] for g in recent) / n),
        **{k: r1(sum(g.get("pts_" + k, 0) for g in recent) / n) for k in ds.LEAGUE_SCORINGS if "pts_" + k in recent[0]},
    }


def def_ranks(rows, weeks):
    use = set(sorted(weeks)[-DEF_WEEKS:])
    out = {}
    scs = model.SCORINGS + tuple(k for k in ds.LEAGUE_SCORINGS if rows and "pts_" + k in rows[0])
    for sc in scs:
        out[sc] = {}
        for pos in ds.POSITIONS:
            per = {}
            for r in rows:
                if r["week"] in use and r["pos"] == pos and r["opp"]:
                    per.setdefault(r["opp"], {}).setdefault(r["week"], 0.0)
                    per[r["opp"]][r["week"]] += r["pts_" + sc]
            avg = {t: sum(v.values()) / len(v) for t, v in per.items()}
            ordered = sorted(avg.items(), key=lambda kv: kv[1], reverse=True)
            out[sc][pos] = {t: i + 1 for i, (t, _) in enumerate(ordered)}
    return out, sorted(use)


# ── KICKERS AND DEFENSES ─────────────────────────────────────────────────────

KDEF_OUT = {"Out", "IR", "PUP", "Sus", "NA", "DNR", "COV", "Doubtful"}

# Kicker model, fit on 2016-2025 team-games in G-unit kicker scoring (0.1 per FG yard + 1 per XP).
# Tested on 2024-2026 vs Sleeper's projections: right on 56% of within-week pairs vs 54% (won 2024 and 2025,
# lost 2026), so the page blends it 50/50 with Sleeper. Defenses: nothing beat Sleeper + Vegas-weighted tiers.
K_MODEL = {"const": 2.609, "impl": 0.166, "dome": 0.514, "windy": -0.054, "cold": -0.06, "fga": 0.79, "opp_fga": 0.256}
K_BLEND = 0.5


def team_fg_rates(season, week):
    """Field goal attempts per game so far: by each team's kicker, and by the kickers facing each defense."""
    rows = [r for r in ds.fetch_csv(f"{ds.NFLVERSE}stats_team/stats_team_week_{season}.csv.gz")
            if r.get("season_type") == "REG" and int(r["week"]) < week]
    by_team, vs_team = {}, {}
    for r in rows:
        t, o, a = ds.team_code(r["team"]), ds.team_code(r["opponent_team"]), ds.num(r.get("fg_att"))
        by_team.setdefault(t, []).append(a)
        vs_team.setdefault(o, []).append(a)
    mean = (sum(sum(v) for v in by_team.values()) / max(1, sum(len(v) for v in by_team.values()))) or 2.0
    shrink = lambda v: (sum(v) + 4 * mean) / (len(v) + 4)  # noqa: E731
    return ({t: shrink(v) for t, v in by_team.items()}, {t: shrink(v) for t, v in vs_team.items()}, mean)


def k_model(ln, team, opp, rates):
    by_team, vs_team, mean = rates
    if ln.get("impl") is None:
        return None
    dome = 1 if ln.get("dome") else 0
    wind, temp = ln.get("wind"), ln.get("temp")
    m = K_MODEL
    return (m["const"] + m["impl"] * ln["impl"] + m["dome"] * dome
            + m["windy"] * (0 if dome else max(0, (wind or 0) - 10))
            + m["cold"] * (0 if dome or temp is None else max(0, 40 - temp))
            + m["fga"] * by_team.get(team, mean) + m["opp_fga"] * vs_team.get(opp, mean))


def kdef_entries(db, season, week, completed, lines, byes, ros_weeks, keys, rostered):
    """K and DEF: Sleeper's projections scored with each league's own rules (no model of our own yet)."""
    recs = lambda w, kind: {str(r["player_id"]): (r.get("stats") or {})  # noqa: E731
                            for r in ds.sleeper_records(season, w, kind, ds.KDEF)}
    now = recs(week, "projections")
    fut = {}
    for w in ros_weeks:
        try:
            fut[w] = recs(w, "projections")
        except Exception:  # noqa: BLE001
            break
    hist = {w: recs(w, "stats") for w in completed[-LAST_N:]}
    try:
        rates = team_fg_rates(season, week)
    except Exception as e:  # noqa: BLE001
        print(f"  WARNING: team kicking stats unavailable ({e}); kickers use Sleeper only")
        rates = None
    out = []
    for pid, p in db.items():
        pos, team = p.get("position"), ds.team_code(p.get("team"))
        if pos not in ds.KDEF or not team:
            continue
        s = now.get(pid) or {}
        played = [hist[w][pid] for w in hist if pid in hist[w] and ds.num(hist[w][pid].get("gp")) > 0]
        if not (ds.num(s.get("pts_ppr")) > 0 or played or pid in rostered):
            continue
        ln = lines.get(team) or {}
        opp = ln.get("opp")
        opp_impl = (lines.get(opp) or {}).get("impl") if opp else None
        nm = f"{p.get('last_name') or team} DEF" if pos == "DEF" else (
            p.get("full_name") or f"{p.get('first_name', '')} {p.get('last_name', '')}").strip()
        inj = p.get("injury_status") or ""
        e = {"id": pid, "n": nm, "t": team, "p": pos, "inj": inj, "rank": p.get("search_rank") if (p.get("search_rank") or 10 ** 9) < 10 ** 9 else None}
        if played:
            n = len(played)
            e.update({"g": n, "wks": sorted(w for w in hist if pid in hist[w]),
                      "ppr": round(sum(ds.num(x.get("pts_ppr")) for x in played) / n, 1)})
            e["half"] = e["std"] = e["ppr"]
            for k in keys:
                e[k] = round(sum(ds.kdef_points(x, k) for x in played) / n, 1)
        else:
            e["g"] = 0
        if team in byes or inj in KDEF_OUT or not s:
            e["pj"] = {sc: 0 for sc in ("ppr", "half", "std", *keys)}
        else:
            pa = opp_impl if pos == "DEF" else None
            base = round(ds.num(s.get("pts_ppr")), 1)
            e["pj"] = {"ppr": base, "half": base, "std": base, **{k: round(ds.kdef_points(s, k, True, pa), 1) for k in keys}}
            e["ps"] = dict(e["pj"])
            km = k_model(ln, team, opp, rates) if pos == "K" and rates and "lg" in keys else None
            if km is not None:
                e["pm"] = {"lg": round(km, 1)}
                e["pj"]["lg"] = round(K_BLEND * km + (1 - K_BLEND) * e["ps"]["lg"], 1)
        if fut:
            ros = {k: [round(ds.kdef_points(fut[w][pid], k, True), 1) if pid in fut[w] else 0 for w in fut] for k in keys}
            if any(v for vals in ros.values() for v in vals):
                e["ros"] = ros
        e["kd"] = {"impl": ln.get("impl"), "opp": opp, "oppImpl": opp_impl}
        out.append(e)
    return out


# ── MAIN ─────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Update Diamond Scout data")
    ap.add_argument("--week", type=int, help="force the upcoming week number")
    ap.add_argument("week_pos", nargs="?", type=int, help=argparse.SUPPRESS)
    args = ap.parse_args()

    text, prev = read_page()
    prev_meta = prev.get("META") or {}
    cfg = load_config()
    # leagues: "lg" = main league (config league_id), "dy" = dynasty (config dynasty_league_id)
    leagues = []
    for key, cfg_key, label in (("lg", "league_id", "Redraft"), ("dy", "dynasty_league_id", "Dynasty")):
        if not cfg.get(cfg_key):
            continue
        try:
            lg = ds.fetch_league(cfg[cfg_key])
            ds.set_league_scoring(lg["scoring"], key)
            lg.update({"key": key, "label": label})
            leagues.append(lg)
            print(f"League {key}: {lg['name']} ({len(lg['teams'])} teams)")
        except Exception as e:  # noqa: BLE001
            print(f"WARNING: league {cfg[cfg_key]} unavailable ({e}); skipping it")
    league = next((lg for lg in leagues if lg["key"] == "lg"), None)

    print("Step 1: current week")
    state = ds.fetch_json(ds.SLEEPER_STATE)
    season = int(state.get("season"))
    week = args.week or args.week_pos
    if not week:
        if state.get("season_type") != "regular":
            print(f"Season type is '{state.get('season_type')}', nothing to update.")
            return
        week = int(state.get("week"))
    completed = list(range(1, week))
    print(f"  Season {season}, Week {week}")
    for lg in leagues:  # use this week's lineups as set in Sleeper
        try:
            ms = ds.matchup_starters(lg["id"], week)
            for tm in lg["teams"]:
                if ms.get(tm["rid"]):
                    tm["starters"] = ms[tm["rid"]]
        except Exception as e:  # noqa: BLE001
            print(f"  WARNING: week {week} lineups unavailable for {lg['name']} ({e}); using roster lineups")

    print("Step 2: players")
    db = ds.fetch_json(ds.SLEEPER_PLAYERS)
    if not isinstance(db, dict) or len(db) < 1000:
        sys.exit("ERROR: Sleeper player database came back empty. Leaving page as-is.")

    print("Step 3: stats")
    rows = [r for w in completed for r in ds.sleeper_rows(season, w)]
    if completed and len(rows) < 100:
        sys.exit("ERROR: Sleeper returned almost no stats. Leaving page as-is.")
    prior = ds.cached_season(season - 1)
    print(f"  {len(rows)} player-games this season, {len(prior)} last season")

    print("Step 4: lines, scores, injuries")
    schedule = []
    try:
        schedule = ds.nfl_games(season)
    except Exception as e:  # noqa: BLE001
        print(f"  WARNING: nflverse schedule unavailable ({e})")
    try:
        lines = espn_lines(season, week, prev.get("LINES"), prev_meta.get("week"))
        source = "DraftKings via ESPN"
    except Exception as e:  # noqa: BLE001
        print(f"  WARNING: ESPN unavailable ({e}); using nflverse lines")
        lines, source = ds.lines_from_games(schedule, week), "nflverse"
    if not lines and schedule:
        lines, source = ds.lines_from_games(schedule, week), "nflverse"
    # games whose odds ESPN already dropped (kicked off): fall back to the closing line from nflverse
    nfl_lines = ds.lines_from_games(schedule, week) if schedule else {}
    for team, ln in lines.items():
        nl = nfl_lines.get(team)
        if ln.get("spread") is None and nl and nl.get("opp") == ln.get("opp"):
            ln.update({k: nl[k] for k in ("impl", "total", "spread")})
    try:
        ds.add_weather(lines, week, ds.roofs_from_games(season))
        windy = sorted({t for t, l in lines.items() if (l.get("wind") or 0) >= 15})
        print(f"  weather added; windy (15+ mph): {', '.join(windy) or 'none'}")
    except Exception as e:  # noqa: BLE001
        print(f"  WARNING: weather unavailable ({e})")
    byes = sorted(t for t in ALL_TEAMS if t not in lines)
    team_pts = ds.team_points(schedule, week)
    print(f"  {len(lines) // 2} games, byes: {', '.join(byes) or 'none'}")

    print("Step 5: projections")
    players_in = {}
    for pid, p in db.items():
        if p.get("position") in ds.POSITIONS and p.get("team"):
            players_in[pid] = {"pos": p["position"], "team": ds.team_code(p["team"]),
                               "status": (p.get("injury_status") or "").lower(),
                               "depth": p.get("depth_chart_order")}
    P = model.Projector(rows, season, week, prior_rows=prior, league=list(ds.LEAGUE_SCORINGS))
    scorings = P.scorings
    proj = P.project(players_in, lines, team_pts)
    try:
        sleeper_proj = ds.sleeper_projections(season, week)
    except Exception as e:  # noqa: BLE001
        print(f"  WARNING: Sleeper projections unavailable ({e}); model only")
        sleeper_proj = {}
    try:
        espn_proj = ds.espn_projections(season, week, db)
    except Exception as e:  # noqa: BLE001
        print(f"  WARNING: ESPN projections unavailable ({e})")
        espn_proj = {}
    # rest-of-season: Sleeper's projections for each week left through the fantasy playoffs (for add/drop)
    last_wk = max([lg.get("last_week") or 17 for lg in leagues] or [17])
    ros_weeks, ros_proj = [], {}
    if leagues:
        for w in range(week + 1, last_wk + 1):
            try:
                ros_proj[w] = ds.sleeper_projections(season, w)
                ros_weeks.append(w)
            except Exception as e:  # noqa: BLE001
                print(f"  WARNING: week {w} projections unavailable ({e}); rest-of-season stops at week {w - 1}")
                break
        print(f"  rest-of-season projections: weeks {ros_weeks[0] if ros_weeks else '-'}-{ros_weeks[-1] if ros_weeks else '-'}")
    w_model, w_espn = model_weight(), espn_weight()
    print(f"  model weight {w_model}, ESPN weight {w_espn}, Sleeper projections for {len(sleeper_proj)}, ESPN for {len(espn_proj)}")

    print("Step 6: Next Gen Stats")
    ngs = {}
    try:
        raw = ds.nfl_ngs(season)
        gm = ds.gsis_map(db)
        by_name = {}
        for pid, info in players_in.items():
            by_name[(ds.norm_name(db[pid].get("full_name")), info["team"])] = pid
        for g, v in raw.items():
            pid = gm.get(g) or by_name.get((ds.norm_name(v.get("_name")), v.get("_team")))
            if pid:
                ngs[pid] = {k: x for k, x in v.items() if not k.startswith("_")}
        print(f"  {len(ngs)} players matched")
    except Exception as e:  # noqa: BLE001
        print(f"  WARNING: Next Gen Stats unavailable ({e})")

    # ── assemble ────────────────────────────────────────────────────────────
    by_player = P.by_player
    defs, def_weeks = def_ranks(rows, completed)
    name = lambda pid: (db.get(pid, {}).get("full_name") or  # noqa: E731
                        f"{db.get(pid, {}).get('first_name', '')} {db.get(pid, {}).get('last_name', '')}").strip()
    players = []
    for pid, info in players_in.items():
        p = db[pid]
        games = by_player.get(pid, [])
        rank = p.get("search_rank") or 10 ** 9
        if not games and (not p.get("active") or rank > MAX_SEARCH_RANK):
            continue
        nm = name(pid)
        if not nm:
            continue
        e = {"id": pid, "n": nm, "t": info["team"], "p": info["pos"], "inj": p.get("injury_status") or "",
             "rank": rank if rank < 10 ** 9 else None}
        e.update(recent_stats(games, info["pos"]))
        pr = proj.get(pid) or {}
        sp = sleeper_proj.get(pid)
        if pr.get("bye") or pr.get("out"):
            e["pj"] = {sc: 0 for sc in scorings}
        else:
            ep = espn_proj.get(pid)
            final = {}
            for sc in scorings:
                m = pr.get(sc)
                if m is None:
                    continue
                v = w_model * m + (1 - w_model) * sp[sc] if sp and sc in sp else m
                if ep and w_espn and sc in ep:
                    v = (1 - w_espn) * v + w_espn * ep[sc]
                final[sc] = round(v, 1)
            if final:
                e["pj"] = final
                e["pm"] = {sc: round(pr[sc], 1) for sc in scorings}
            if sp:
                e["ps"] = {sc: round(sp[sc], 1) for sc in scorings if sc in sp}
            if ep:
                e["pe"] = {sc: round(ep[sc], 1) for sc in scorings if sc in ep}
            if pr.get("opps"):
                e["op"] = pr["opps"]
                e["sh"] = pr["share"]
                if pr.get("base_share"):
                    e["bs"] = pr["base_share"]
                if pr.get("trend") is not None:
                    e["tr"] = pr["trend"]
                if pr.get("boost"):
                    e["bo"] = [[name(src), v] for src, v in pr["boost"]]
        if ros_weeks:
            ros = {k: [round((ros_proj[w].get(pid) or {}).get(k, 0), 1) for w in ros_weeks] for k in ds.LEAGUE_SCORINGS}
            if any(v for vals in ros.values() for v in vals):
                e["ros"] = ros
        if p.get("age"):
            e["age"] = p["age"]
        if p.get("years_exp") is not None:
            e["yx"] = p["years_exp"]
        lk = P.luck(pid)
        if lk:
            e["xp"] = {sc: lk["x_" + sc] for sc in scorings}
        if pid in ngs:
            e["ngs"] = ngs[pid]
        players.append(e)
    if any(s in ("K", "DEF") for lg in leagues for s in lg["positions"]):
        try:
            rostered = {pid for lg in leagues for tm in lg["teams"] for pid in tm["players"]}
            kd = kdef_entries(db, season, week, completed, lines, byes, ros_weeks, list(ds.LEAGUE_SCORINGS), rostered)
            players += kd
            print(f"  kickers and defenses: {len(kd)} listed")
        except Exception as e:  # noqa: BLE001
            print(f"  WARNING: kicker/defense projections unavailable ({e})")
    allpos = ds.POSITIONS + ds.KDEF
    players.sort(key=lambda e: (e["t"], allpos.index(e["p"]), -((e.get("pj") or {}).get("ppr") or 0)))
    try:
        n_logged = save_live_log(season, week, players, lines)
        print(f"  live log: {n_logged} pre-kickoff projections saved for week {week}")
    except Exception as e:  # noqa: BLE001
        print(f"  WARNING: live log not saved ({e})")
    with_proj = sum(1 for e in players if (e.get("pj") or {}).get("ppr"))
    print(f"  {len(players)} players listed, {with_proj} with projections")
    if completed and with_proj < 150:
        sys.exit("ERROR: too few projections. Leaving page as-is.")

    stat_weeks = sorted({w for e in players for w in e.get("wks", [])})
    try:
        bt = json.loads(SUMMARY.read_text())
        acc = {"final": bt["overall"][f"blend{int(w_model * 100)}"]["pairs"], "sleeper": bt["overall"]["sleeper"]["pairs"],
               "model": bt["overall"]["model"]["pairs"]}
    except Exception:  # noqa: BLE001
        acc = None
    meta = {
        "season": season, "week": week,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window": f"L{LAST_N}",
        "statsNote": f"Last {LAST_N} games played ({week_range(stat_weeks)})" if stat_weeks else "No games played yet",
        "defNote": f"Fantasy pts allowed per game, {week_range(def_weeks)}" if def_weeks else "",
        "linesSource": source, "modelWeight": w_model, "espnWeight": w_espn, "accuracy": acc,
        "hasEspn": bool(espn_proj), "rosWeeks": ros_weeks,
    }
    leagues_out = [{"key": lg["key"], "label": lg["label"], "id": lg["id"], "name": lg["name"],
                    "positions": lg["positions"], "teams": lg["teams"], "me": cfg.get("my_team_owner", ""),
                    "playoff_start": lg.get("playoff_start"), "last_week": lg.get("last_week")}
                   for lg in leagues]
    league_out = next((lg for lg in leagues_out if lg["key"] == "lg"), None)
    block = "\n".join([
        DATA_START, "// Auto-generated by update_stats.py. Edits here get overwritten.",
        "const META=" + json.dumps(meta, separators=(",", ":")) + ";",
        "const LINES=" + json.dumps(lines, separators=(",", ":"), sort_keys=True) + ";",
        "const BYES=" + json.dumps(byes) + ";",
        "const DEF=" + json.dumps(defs, separators=(",", ":"), sort_keys=True) + ";",
        "const LEAGUE=" + json.dumps(league_out, separators=(",", ":")) + ";",
        "const LEAGUES=" + json.dumps(leagues_out, separators=(",", ":")) + ";",
        "const PLAYERS=[\n" + ",\n".join(json.dumps(e, separators=(",", ":")) for e in players) + "\n];",
        DATA_END])
    before, rest = text.split(DATA_START, 1)
    HTML_FILE.write_text(before + block + rest.split(DATA_END, 1)[1], encoding="utf-8")
    try:
        import pickem
        pickem.write_page(season, week, lines, byes, schedule, players, meta["updated"])
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: pick'em page not updated ({e})")
    print(f"Done. Wrote {HTML_FILE.name} for Week {week}.")


if __name__ == "__main__":
    main()
