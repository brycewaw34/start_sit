"""
Data plumbing shared by update_stats.py and backtest.py. Standard library only.

Sources:
  Sleeper   player database, weekly stats, weekly projections, current week
  nflverse  schedule with Vegas lines and scores, injury reports, Next Gen Stats
            (free, open data published on GitHub)
"""

import csv
import gzip
import io
import json
import os
import re
import time
import urllib.request
from pathlib import Path

POSITIONS = ["QB", "RB", "WR", "TE"]
KDEF = ["K", "DEF"]
HERE = Path(__file__).resolve().parent
CACHE = HERE / "data"

SLEEPER_STATE = "https://api.sleeper.app/v1/state/nfl"
SLEEPER_PLAYERS = "https://api.sleeper.app/v1/players/nfl"
SLEEPER_WEEK = ("https://api.sleeper.app/{kind}/nfl/{season}/{week}"
                "?season_type=regular&position[]={pos}")
NFLVERSE = "https://github.com/nflverse/nflverse-data/releases/download/"
NFL_GAMES = NFLVERSE + "schedules/games.csv"
NFL_INJURIES = NFLVERSE + "injuries/injuries_{season}.csv"
NFL_NGS = NFLVERSE + "nextgen_stats/ngs_{kind}.csv.gz"

TEAM_FIX = {"WSH": "WAS", "JAC": "JAX", "LA": "LAR", "OAK": "LV", "SD": "LAC", "STL": "LAR"}

FIXTURES = os.environ.get("DS_FIXTURES")  # offline testing: folder of saved responses


def team_code(abbr):
    abbr = (abbr or "").upper()
    return TEAM_FIX.get(abbr, abbr)


def fixture_name(url):
    return re.sub(r"[^A-Za-z0-9]+", "_", url.split("://", 1)[-1])


def fetch_bytes(url, retries=3):
    if FIXTURES:
        for ext in (".json", ""):
            path = Path(FIXTURES) / (fixture_name(url) + ext)
            if path.exists():
                return path.read_bytes()
        raise RuntimeError(f"missing fixture {fixture_name(url)}")
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "diamond-scout/3.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{url} failed: {last}")


def fetch_json(url):
    return json.loads(fetch_bytes(url).decode("utf-8"))


def fetch_csv(url):
    raw = fetch_bytes(url)
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))


def num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


# ── SLEEPER ──────────────────────────────────────────────────────────────────

def sleeper_records(season, week, kind="stats", positions=None):
    """All QB/RB/WR/TE records (or the positions given) for one week. kind = 'stats' or 'projections'."""
    out = []
    for pos in positions or POSITIONS:
        data = fetch_json(SLEEPER_WEEK.format(kind=kind, season=season, week=week, pos=pos))
        for rec in data or []:
            if rec.get("player_id"):
                rec["_pos"] = ((rec.get("player") or {}).get("position") or pos)
                out.append(rec)
    return out


def played(s):
    return num(s.get("off_snp")) > 0 or num(s.get("gp")) > 0


def to_row(rec, season, week):
    """Sleeper stat record -> model row (see model.py)."""
    s = rec.get("stats") or {}
    g = lambda k: num(s.get(k))  # noqa: E731
    return {
        "pid": str(rec["player_id"]), "pos": rec["_pos"], "season": int(season), "week": int(week),
        "team": team_code(rec.get("team")), "opp": team_code(rec.get("opponent")),
        "tgt": g("rec_tgt"), "air": g("rec_air_yd"), "rz_tgt": g("rec_rz_tgt"),
        "car": g("rush_att"), "rz_car": g("rush_rz_att"),
        "patt": g("pass_att"), "rz_patt": g("pass_rz_att"),
        "rec": g("rec"), "rec_yd": g("rec_yd"), "rec_td": g("rec_td"),
        "rush_yd": g("rush_yd"), "rush_td": g("rush_td"),
        "pass_yd": g("pass_yd"), "pass_td": g("pass_td"), "pass_int": g("pass_int"),
        "fum_lost": g("fum_lost"), "two_pt": g("rec_2pt") + g("rush_2pt") + g("pass_2pt"),
        "snp": g("off_snp"), "tm_snp": g("tm_off_snp"),
        "pts_ppr": g("pts_ppr"), "pts_half": g("pts_half_ppr"), "pts_std": g("pts_std"),
        **league_parts(s, rec["_pos"]),
    }


# ── YOUR LEAGUE ──────────────────────────────────────────────────────────────

LEAGUE_SCORINGS = {}  # scoring key ("lg" = main league, "dy" = dynasty, ...) -> that league's scoring settings
LEAGUE_SCORING = {}   # the main league's settings (key "lg"); kept for older callers


def set_league_scoring(scoring, key="lg"):
    s = {k: float(v) for k, v in (scoring or {}).items() if float(v or 0) != 0}
    LEAGUE_SCORINGS[key] = s
    if key == "lg":
        LEAGUE_SCORING.clear()
        LEAGUE_SCORING.update(s)


def _group(key):
    """Which part of a player's game a scoring key belongs to (offense only)."""
    if key.startswith(("rec", "bonus_rec")) and not key.startswith("bonus_rush_rec"):
        return "rec"
    if key.startswith(("rush", "bonus_rush")):
        return "rush"
    if key.startswith(("pass", "bonus_pass")) and key != "pass_int_td":
        return "pass"
    if key in ("fum_lost", "fum"):
        return "rush"
    return None


# position-specific reception bonuses (TE premium etc.): Sleeper scores them off the player's receptions
POS_REC_BONUS = {"bonus_rec_te": "TE", "bonus_rec_rb": "RB", "bonus_rec_wr": "WR", "bonus_rec_qb": "QB"}


def _stat_value(stats, k, pos):
    if k in POS_REC_BONUS:
        return num(stats.get("rec")) if pos == POS_REC_BONUS[k] else 0.0
    return num(stats.get(k))


def league_parts(stats, pos=None):
    out = {}
    for key, scoring in LEAGUE_SCORINGS.items():
        parts = {"rec": 0.0, "rush": 0.0, "pass": 0.0}
        for k, v in scoring.items():
            grp = _group(k)
            if grp and (k in stats or k in POS_REC_BONUS):
                parts[grp] += v * _stat_value(stats, k, pos)
        out.update({f"{key}_rec": round(parts["rec"], 2), f"{key}_rush": round(parts["rush"], 2),
                    f"{key}_pass": round(parts["pass"], 2), f"pts_{key}": round(sum(parts.values()), 2)})
    return out


def _p_over(mean, line, sd):
    from math import erf, sqrt
    if mean <= 0 or sd <= 0:
        return 0.0
    return 0.5 * (1 - erf((line - mean) / (sd * sqrt(2))))


def league_projection(stats, key="lg", pos=None):
    """Score a projected stat line with a league's rules, including expected yardage bonuses."""
    sc = LEAGUE_SCORINGS.get(key) or {}
    pts = sum(v * _stat_value(stats, k, pos) for k, v in sc.items()
              if _group(k) and (k in stats or k in POS_REC_BONUS) and (not k.startswith("bonus") or k in POS_REC_BONUS))
    for kind in ("rec", "rush"):
        mu = num(stats.get(f"{kind}_yd"))
        sd = max(15.0, 0.6 * mu)
        pts += sc.get(f"bonus_{kind}_yd_100", 0) * _p_over(mu, 100, sd)
        pts += sc.get(f"bonus_{kind}_yd_200", 0) * _p_over(mu, 200, sd)
    mu = num(stats.get("pass_yd"))
    pts += sc.get("bonus_pass_yd_300", 0) * _p_over(mu, 300, 65)
    pts += sc.get("bonus_pass_yd_400", 0) * _p_over(mu, 400, 65)
    return round(pts, 2)


# ── KICKERS AND DEFENSES ─────────────────────────────────────────────────────
# Scored with each league's own K/DEF rules. For a projected defense, Sleeper marks a single points-allowed tier;
# here every tier is weighted by its chance, from the expected points allowed (Vegas implied score for the
# opponent when there is one) with a spread of 9.5 pts, about how much one NFL team's score varies around its implied total.
PA_TIERS = [("pts_allow_0", -99, 0.5), ("pts_allow_1_6", 0.5, 6.5), ("pts_allow_7_13", 6.5, 13.5),
            ("pts_allow_14_20", 13.5, 20.5), ("pts_allow_21_27", 20.5, 27.5), ("pts_allow_28_34", 27.5, 34.5),
            ("pts_allow_35p", 34.5, 999)]
PA_SD = 9.5


def _phi(x):
    from math import erf, sqrt
    return 0.5 * (1 + erf(x / sqrt(2)))


def pa_tier_points(mean, sc):
    """Expected points-allowed tier score for a defense expected to allow `mean` points."""
    return sum(sc.get(k, 0) * (_phi((hi - mean) / PA_SD) - _phi((lo - mean) / PA_SD)) for k, lo, hi in PA_TIERS)


def kdef_points(stats, key="lg", projected=False, pa_mean=None):
    """K or DEF points under a league's rules. Actual stat lines carry the points-allowed tier as a flag;
    projected ones get the weighted tiers above."""
    sc = LEAGUE_SCORINGS.get(key) or {}
    pts = sum(v * num(stats.get(k)) for k, v in sc.items()
              if k in stats and _group(k) is None and not (projected and k.startswith("pts_allow")))
    if projected and ("pts_allow" in stats or pa_mean is not None):
        pts += pa_tier_points(pa_mean if pa_mean is not None else num(stats.get("pts_allow")), sc)
    return round(pts, 2)


def league_projections(stats, pos=None):
    return {key: league_projection(stats, key, pos) for key in LEAGUE_SCORINGS}


def fetch_league(league_id):
    base = f"https://api.sleeper.app/v1/league/{league_id}"
    lg = fetch_json(base)
    users = {u["user_id"]: u for u in fetch_json(base + "/users")}
    teams = []
    for r in fetch_json(base + "/rosters"):
        u = users.get(r.get("owner_id")) or {}
        name = ((u.get("metadata") or {}).get("team_name") or "").strip() or u.get("display_name") or f"Team {r['roster_id']}"
        teams.append({"rid": r["roster_id"], "owner": u.get("display_name") or "", "name": name,
                      "players": [str(p) for p in (r.get("players") or [])],
                      "starters": [str(p) for p in (r.get("starters") or [])],
                      "taxi": [str(p) for p in (r.get("taxi") or [])],
                      "reserve": [str(p) for p in (r.get("reserve") or [])]})
    st = lg.get("settings") or {}
    po_start = int(st.get("playoff_week_start") or 15)
    rounds = 3 if int(st.get("playoff_teams") or 6) > 4 else 2
    last = min(18, po_start + rounds - 1 + (1 if st.get("playoff_round_type") in (1, 2) else 0))
    return {"id": str(league_id), "name": lg.get("name"), "scoring": lg.get("scoring_settings") or {},
            "positions": lg.get("roster_positions") or [], "teams": teams,
            "playoff_start": po_start, "last_week": last}


def matchup_starters(league_id, week):
    """The lineup each team has set for this week (roster_id -> starters). Sleeper keeps the live weekly
    lineup on the matchup; the roster's own starters list can lag behind changes."""
    out = {}
    for m in fetch_json(f"https://api.sleeper.app/v1/league/{league_id}/matchups/{week}") or []:
        if m.get("starters"):
            out[m["roster_id"]] = [str(p) for p in m["starters"]]
    return out


def sleeper_rows(season, week):
    return [to_row(r, season, week) for r in sleeper_records(season, week, "stats")
            if played(r.get("stats") or {}) and r.get("team")]


def sleeper_projections(season, week):
    out = {}
    for r in sleeper_records(season, week, "projections"):
        s = r.get("stats") or {}
        if s.get("pts_ppr") is None:
            continue
        out[str(r["player_id"])] = {"ppr": num(s.get("pts_ppr")), "half": num(s.get("pts_half_ppr")),
                                    "std": num(s.get("pts_std"))}
        out[str(r["player_id"])].update(league_projections(s, r.get("_pos")))
    return out


def cached_season(season, last_week=18):
    """Full completed season, fetched once then read from data/."""
    path = CACHE / f"sleeper_rows_{season}.json"
    if path.exists():
        cached = json.loads(path.read_text())
        ok = len(cached.get("weeks", [])) >= last_week
        have = cached.get("league_scorings") or ({"lg": cached["league_scoring"]} if cached.get("league_scoring") else {})
        if ok and any(have.get(k) != v for k, v in LEAGUE_SCORINGS.items()):
            ok = False  # a league's scoring changed or is missing: refetch once
        if ok:
            return cached["rows"]
    rows = []
    for w in range(1, last_week + 1):
        rows += sleeper_rows(season, w)
    if len(rows) > 3000:  # only cache a real season
        CACHE.mkdir(exist_ok=True)
        path.write_text(json.dumps({"season": season, "weeks": list(range(1, last_week + 1)),
                                    "league_scorings": {k: dict(v) for k, v in LEAGUE_SCORINGS.items()} or None,
                                    "rows": rows}, separators=(",", ":")))
    return rows


def cached_projections(season, weeks):
    """Sleeper's own weekly projections for past weeks (cached; they don't change)."""
    path = CACHE / f"sleeper_proj_{season}.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    changed = False
    for w in weeks:
        if str(w) not in data:
            data[str(w)] = sleeper_projections(season, w)
            changed = True
    if changed:
        CACHE.mkdir(exist_ok=True)
        path.write_text(json.dumps(data, separators=(",", ":")))
    return {int(k): v for k, v in data.items()}


# ── NFLVERSE ─────────────────────────────────────────────────────────────────

def nfl_games(season):
    """Regular-season games with home/away, Vegas line, and scores."""
    out = []
    for g in fetch_csv(NFL_GAMES):
        if g.get("season") != str(season) or g.get("game_type") != "REG":
            continue
        out.append({
            "week": int(g["week"]), "home": team_code(g["home_team"]), "away": team_code(g["away_team"]),
            "spread_line": num(g["spread_line"]) if g.get("spread_line") not in ("", "NA", None) else None,
            "total_line": num(g["total_line"]) if g.get("total_line") not in ("", "NA", None) else None,
            "home_score": num(g["home_score"]) if g.get("home_score") not in ("", "NA", None) else None,
            "away_score": num(g["away_score"]) if g.get("away_score") not in ("", "NA", None) else None,
            "home_rest": int(num(g["home_rest"])) if g.get("home_rest") not in ("", "NA", None) else None,
            "away_rest": int(num(g["away_rest"])) if g.get("away_rest") not in ("", "NA", None) else None,
            "div": g.get("div_game") == "1",
        })
    return out


def lines_from_games(games, week):
    """nflverse spread_line = points the HOME team is favored by."""
    lines = {}
    for g in games:
        if g["week"] != week or g["spread_line"] is None or g["total_line"] is None:
            continue
        sl, tl = g["spread_line"], g["total_line"]
        lines[g["home"]] = {"opp": g["away"], "home": True, "total": tl, "spread": -sl, "impl": round((tl + sl) / 2, 2)}
        lines[g["away"]] = {"opp": g["home"], "home": False, "total": tl, "spread": sl, "impl": round((tl - sl) / 2, 2)}
    return lines


def team_points(games, before_week):
    pts = {}
    for g in games:
        if g["week"] < before_week and g["home_score"] is not None:
            pts.setdefault(g["home"], []).append(g["home_score"])
            pts.setdefault(g["away"], []).append(g["away_score"])
    return pts


def nfl_injuries(season):
    """{week: {gsis_id: status}} from official weekly injury reports."""
    out = {}
    for r in fetch_csv(NFL_INJURIES.format(season=season)):
        if (r.get("game_type") or "REG") != "REG" or not r.get("report_status"):
            continue
        out.setdefault(int(r["week"]), {})[r["gsis_id"]] = r["report_status"].lower()
    return out


def nfl_ngs(season):
    """Season-to-date Next Gen Stats by gsis id."""
    out = {}
    for r in fetch_csv(NFL_NGS.format(kind="receiving")):
        if r.get("season") == str(season) and r.get("week") == "0" and r.get("season_type", "REG") == "REG":
            out.setdefault(r["player_gsis_id"], {"_name": r.get("player_display_name"), "_team": team_code(r.get("team_abbr"))}).update({
                "sep": round(num(r["avg_separation"]), 2),
                "cush": round(num(r["avg_cushion"]), 2),
                "yacoe": round(num(r["avg_yac_above_expectation"]), 2),
                "iay": round(num(r["avg_intended_air_yards"]), 1),
                "ays": round(num(r["percent_share_of_intended_air_yards"]), 1),
            })
    for r in fetch_csv(NFL_NGS.format(kind="rushing")):
        if r.get("season") == str(season) and r.get("week") == "0" and r.get("season_type", "REG") == "REG":
            out.setdefault(r["player_gsis_id"], {"_name": r.get("player_display_name"), "_team": team_code(r.get("team_abbr"))}).update({
                "ryoe": round(num(r["rush_yards_over_expected_per_att"]), 2),
                "rpoe": round(num(r["rush_pct_over_expected"]) * (100 if num(r["rush_pct_over_expected"]) <= 1 else 1), 1),
                "box8": round(num(r.get("percent_attempts_gte_eight_defenders")), 1),
            })
    return out


def norm_name(s):
    s = re.sub(r"[.'’`-]", "", (s or "").lower())
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", s)
    return re.sub(r"\s+", " ", s).strip()


def gsis_map(db):
    """gsis id -> sleeper id."""
    out = {}
    for pid, p in db.items():
        g = (p.get("gsis_id") or "").strip()
        if g:
            out[g] = pid
    return out


# ── ESPN PROJECTIONS ─────────────────────────────────────────────────────────

ESPN_PLAYERS = ("https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{season}"
                "/segments/0/leaguedefaults/3?view=kona_player_info&scoringPeriodId={week}")
# ESPN stat ids -> Sleeper stat keys (offense)
ESPN_STAT = {"3": "pass_yd", "4": "pass_td", "20": "pass_int", "19": "pass_2pt", "24": "rush_yd", "25": "rush_td",
             "26": "rush_2pt", "42": "rec_yd", "43": "rec_td", "44": "rec_2pt", "53": "rec", "72": "fum_lost"}


ESPN_POS = {1: "QB", 2: "RB", 3: "WR", 4: "TE"}
ESPN_TEAM = {1: "ATL", 2: "BUF", 3: "CHI", 4: "CIN", 5: "CLE", 6: "DAL", 7: "DEN", 8: "DET", 9: "GB", 10: "TEN",
             11: "IND", 12: "KC", 13: "LV", 14: "LAR", 15: "MIA", 16: "MIN", 17: "NE", 18: "NO", 19: "NYG", 20: "NYJ",
             21: "PHI", 22: "ARI", 23: "PIT", 24: "LAC", 25: "SF", 26: "SEA", 27: "TB", 28: "WAS", 29: "CAR", 30: "JAX",
             33: "BAL", 34: "HOU"}


def espn_projections(season, week, db):
    """ESPN's weekly projections, keyed by Sleeper id. Returns {} if ESPN won't answer."""
    if FIXTURES:
        try:
            data = fetch_json(ESPN_PLAYERS.format(season=season, week=week))
        except RuntimeError:
            return {}
    else:
        flt = {"players": {"filterSlotIds": {"value": [0, 2, 4, 6, 23]},
                           "filterStatsForSourceIds": {"value": [1]},
                           "filterStatsForSplitTypeIds": {"value": [1]},
                           "filterStatsForTopScoringPeriodIds": {"value": 1, "additionalValue": [f"11{season}{week}"]},
                           "sortPercOwned": {"sortPriority": 1, "sortAsc": False}, "limit": 500}}
        req = urllib.request.Request(ESPN_PLAYERS.format(season=season, week=week),
                                     headers={"User-Agent": "diamond-scout/3.0", "X-Fantasy-Filter": json.dumps(flt),
                                              "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            data = json.loads(r.read().decode("utf-8"))
    by_espn = {str(p.get("espn_id")): pid for pid, p in db.items() if p.get("espn_id")}
    # Sleeper only has ESPN ids for a fraction of players, so also match on name + team (+ position)
    by_name, by_name_pos = {}, {}
    for pid, p in db.items():
        pos = p.get("position")
        if pos not in POSITIONS:
            continue
        nm = norm_name(p.get("full_name") or f"{p.get('first_name', '')} {p.get('last_name', '')}")
        team = team_code(p.get("team"))
        if team:
            by_name.setdefault((nm, team), []).append(pid)
        by_name_pos.setdefault((nm, pos), []).append(pid)
    out = {}
    for entry in data.get("players", []):
        pl = entry.get("player") or entry
        pid = by_espn.get(str(pl.get("id")))
        if not pid:
            nm = norm_name(pl.get("fullName") or "")
            pos = ESPN_POS.get(pl.get("defaultPositionId"))
            hits = by_name.get((nm, ESPN_TEAM.get(pl.get("proTeamId"))), [])
            if len(hits) != 1:
                hits = by_name_pos.get((nm, pos), [])
            pid = hits[0] if len(hits) == 1 else None
        if not pid:
            continue
        for st in pl.get("stats") or []:
            if st.get("statSourceId") == 1 and st.get("scoringPeriodId") == week and st.get("seasonId") == season:
                raw = st.get("stats") or {}
                s = {ESPN_STAT[k]: num(v) for k, v in raw.items() if k in ESPN_STAT}
                std = (s.get("pass_yd", 0) / 25 + 4 * s.get("pass_td", 0) - 2 * s.get("pass_int", 0)
                       + s.get("rush_yd", 0) / 10 + 6 * s.get("rush_td", 0) + s.get("rec_yd", 0) / 10
                       + 6 * s.get("rec_td", 0) - 2 * s.get("fum_lost", 0)
                       + 2 * (s.get("pass_2pt", 0) + s.get("rush_2pt", 0) + s.get("rec_2pt", 0)))
                rec = s.get("rec", 0)
                proj = {"ppr": round(std + rec, 2), "half": round(std + rec / 2, 2), "std": round(std, 2)}
                proj.update(league_projections(s, (db.get(pid) or {}).get("position")))
                if proj["ppr"] > 0:
                    out[pid] = proj
    return out


# ── WEATHER ──────────────────────────────────────────────────────────────────

# Domes and retractable roofs (ARI, ATL, DAL, DET, HOU, IND, LAC, LAR, LV, MIN, NO) are treated as covered.
COVERED = {"ARI", "ATL", "DAL", "DET", "HOU", "IND", "LAC", "LAR", "LV", "MIN", "NO"}
STADIUMS = {  # home team -> (lat, lon) of an open-air stadium
    "BAL": (39.2780, -76.6227), "BUF": (42.7738, -78.7870),
    "CAR": (35.2258, -80.8528), "CHI": (41.8623, -87.6167), "CIN": (39.0955, -84.5161),
    "CLE": (41.5061, -81.6995), "DEN": (39.7439, -105.0201),
    "GB": (44.5013, -88.0622),
    "JAX": (30.3239, -81.6373), "KC": (39.0489, -94.4839), "MIA": (25.9580, -80.2389),
    "NE": (42.0909, -71.2643), "NYG": (40.8135, -74.0745), "NYJ": (40.8135, -74.0745),
    "PHI": (39.9008, -75.1675), "PIT": (40.4468, -80.0158), "SEA": (47.5952, -122.3316),
    "SF": (37.4030, -121.9700), "TB": (27.9759, -82.5033), "TEN": (36.1665, -86.7713),
    "WAS": (38.9078, -76.8645),
}
OPEN_METEO = ("https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
              "&hourly=wind_speed_10m,wind_gusts_10m,precipitation,temperature_2m"
              "&wind_speed_unit=mph&temperature_unit=fahrenheit&timezone=UTC&forecast_days=10")


def roofs_from_games(season):
    """{(week, home_team): roof} from nflverse; dome/closed = no weather."""
    out = {}
    for g in fetch_csv(NFL_GAMES):
        if g.get("season") == str(season) and g.get("game_type") == "REG":
            out[(int(g["week"]), team_code(g["home_team"]))] = (g.get("roof") or "").lower()
    return out


def add_weather(lines, week, roofs):
    """Adds wind (mph), gusts, rain (mm/hr), temp (F) to each team's line for outdoor games."""
    from datetime import datetime
    done = {}
    for team, ln in lines.items():
        home = team if ln.get("home") else ln.get("opp")
        roof = roofs.get((week, home), "")
        if roof in ("dome", "closed") or (home in COVERED and roof != "outdoors"):
            ln["dome"] = True
            continue
        if home not in STADIUMS or not ln.get("kick"):
            continue
        if home not in done:
            try:
                lat, lon = STADIUMS[home]
                h = fetch_json(OPEN_METEO.format(lat=lat, lon=lon))["hourly"]
                kick = datetime.strptime(ln["kick"][:13], "%Y-%m-%dT%H")
                key = kick.strftime("%Y-%m-%dT%H:00")
                if key not in h["time"]:
                    done[home] = None
                    continue
                i = h["time"].index(key)
                win = range(i, min(i + 3, len(h["time"])))  # the three hours of the game
                done[home] = {"wind": round(max(h["wind_speed_10m"][j] for j in win), 1),
                              "gust": round(max(h["wind_gusts_10m"][j] for j in win), 1),
                              "rain": round(max(h["precipitation"][j] for j in win), 1),
                              "temp": round(h["temperature_2m"][i])}
            except Exception:  # noqa: BLE001
                done[home] = None
        if done.get(home):
            ln.update(done[home])
