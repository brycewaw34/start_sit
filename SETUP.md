# Diamond Scout setup (one time, about 5 minutes)

After this, the page updates itself every morning. No more running scripts or pasting JSON.

## 1. Create the repo
1. Go to github.com, click **+** (top right), then **New repository**.
2. Name it `diamond-scout`. Set it to **Public** (free GitHub Pages needs public).
3. Don't add a README. Click **Create repository**.

## 2. Add the files
Either tell Claude "the repo is created" and it will push the files for you, or upload them yourself:
1. On the new repo page click **uploading an existing file**.
2. Drag in `diamond_scout_startsit.html`, `update_stats.py`, `index.html`, and `SETUP.md`. Commit.
3. The workflow file has to live in a folder. Click **Add file > Create new file**, type the name
   `.github/workflows/update.yml` (the slashes create the folders), paste in the contents of
   `update.yml`, and commit.

## 3. Turn on the website
1. Repo **Settings > Pages**.
2. Under "Build and deployment", Source: **Deploy from a branch**, Branch: **main**, folder **/ (root)**. Save.
3. After a minute the page is live at `https://brycewaw34.github.io/start_sit/`. Bookmark it.

## 4. Kick off the first update
1. Repo **Actions** tab. If it asks, click the button to enable workflows.
2. Click **Update Diamond Scout data**, then **Run workflow**.
3. Green check means it worked. Refresh your bookmark and the header shows the new "updated" time.

## What runs and when
- **Every day around 6am Pacific:** new stats, injury tags, Vegas lines, and projections.
- **On-time triggers:** GitHub's scheduled runs have been landing 3 to 9 hours late, so Claude scheduled tasks kick off the update at Sun 9:07am, Sun 12:07pm and Thu/Sun/Mon 3:52pm Pacific (the GitHub schedules below are the fallback).
- **Sunday after inactives:** around 8:45am and 12:45pm Pacific in standard time (9am and 12:30pm in daylight time). There are two runs for each window so one always lands after early and late game inactives come out.
- **Tuesdays:** the model report (`backtest.html`) re-grades Sleeper vs our model vs actual results.
- If Sleeper or another source is down, the run fails safely and the page keeps its last good data.
  GitHub emails you about failed runs.

## How projections work
- **Final projection = 75% Sleeper + 25% our model.** That mix tested best (see the model report).
  The weight updates itself from the Tuesday report.
- **Our model (`model.py`):** each player's recent share of team targets/carries/attempts, times
  the team's expected volume this week (adjusted for the Vegas total and spread), times points per
  opportunity (what that kind of usage usually produces, blended toward the player's own results).
  Then light adjustments for matchup and implied team points.
- **Injuries:** when a teammate is out, most of his share goes to same-position teammates.
  A missing QB's whole role goes to the next QB on the depth chart.
- **Due for more / Running hot:** expected points from usage vs actual points over the last 3 games.
  In testing, players 4+ pts/G below expectation scored about 3 more the next week; players 4+ above
  scored about 5 fewer.
- **Advanced stats** (separation, YAC over expected, rush yards over expected) come from NFL Next Gen
  Stats via nflverse. They're shown for context but not weighted, since testing shows they add little
  once you know a player's usage.

## Your league
- `config.json` holds your Sleeper league ID and which team is yours (`my_team_owner`). Change it there.
- **My League** scoring (default) uses your league's exact rules: 6-pt passing TDs, -1 INT, yardage bonuses.
- **Two leagues.** `config.json` also holds `dynasty_league_id`. A League switch at the top of the start/sit page flips between G-unit (Redraft) and G-Unit Dynasty. Each has its own scoring (scoring key `lg` vs `dy`), rosters, team dropdown, MINE/FA tags and lineup slots (superflex and TE slots are filled when the league has them). Taxi squad and IR players stay out of the best lineup and get their own sections. Position reception bonuses (TE premium) are counted if a league turns them on. `#dynasty` or `#redraft` at the end of the URL opens that league; otherwise the page remembers your last pick.
- The model report and weekly review grade the redraft league (`lg`) only.
- **Pick log:** `log_picks.py` runs after each update, opens `picks.html#log` in headless Chrome (the page then computes its picks for a 20-person pool in all three modes and writes them into a hidden JSON block) and merges them into `data/pick_log_<season>.json`. Each game's entry is overwritten until kickoff. `pickem.py` grades finished weeks into the "The page's track record" table.
- **Kickers and defenses:** Sleeper's K/DEF projections, scored with your league's own K/DEF settings. Defenses get every points-allowed tier weighted by its chance around the opponent's Vegas implied score. They fill the K/DEF lineup slots, show in search, and add/drop shows a week-by-week table of the best K and DEF to have, picked only from your roster and free agents. Kickers blend 50/50 with a small Vegas kicker model (`K_MODEL` in update_stats.py, fit 2016-2025; uses nflverse team stats for FG attempts). Tested on 2024-26: defenses ~62% of within-week pairs right with Vegas-driven projections (season averages 53%); kickers 54% Sleeper vs 56% model. Not graded in the model report.
- **Add / drop panel:** for the selected league and team, ranks free agents by how many points they'd add to your best lineup from this week through the league's last playoff week (this week from our projection, later weeks from Sleeper's weekly projections, fetched each run as `ros` on each player). Each add is paired with the drop that costs least. Shows better backups (points added in a week a starter misses) and best available by position. In dynasty, rookies, players 23 or younger and top-150 names are never suggested as drops.
  Projections are scored by those rules, including the expected chance of hitting a yardage bonus.
- **Best lineup** fills your QB/RB/WR/FLEX/W-T slots with the highest projections and lists the changes
  vs the lineup currently set in Sleeper. The team dropdown shows any team in the league.
- Search tags each player **MINE**, **FA** (free agent), or the team that rosters him.

## Extra signals
- **Weather:** wind, gusts, rain, and temperature for outdoor games (Open-Meteo, free). Backtesting showed
  passing/receiving drops about 2% per mph of wind above 10, so that's built into the model.
- **Floor / ceiling:** the 20th to 80th percentile range of outcomes for a projection, fit on 2025 results.
- **ESPN projections:** pulled and saved every day but only blended in after 3+ graded weeks show they help.
- **Live log:** each player's projections are frozen before his game kicks off (`data/live_log_<season>.json`)
  and graded every Tuesday in the model report.

## Pick'em page (`picks.html`)
- Win chances for every game from the Vegas spread (fit on 2021-2025; as accurate as moneylines).
- Set how many people are in your pool and your goal: **Most wins** (every favorite), **Balanced**
  (only cheap upset picks, max 2), or **Win the week** (simulates your pool to find upsets worth taking).
- Upset picks only pay off in bigger pools. The page defaults to your 20-person pool; at ~10 people it usually says take all favorites.
- Key injuries, weather, live scores, the tiebreaker total, and a season record of how favorites have done.
- Updated by the same daily run as the start/sit page. Linked from the start/sit header.

## Files
- `diamond_scout_startsit.html`: the tool. Data at the top is rewritten automatically.
- `update_stats.py`: daily updater. `model.py`: projection model. `datasrc.py`: data sources.
- `backtest.py` / `backtest.html`: the head-to-head test and its report.
- `picks.html` / `pickem.py`: the pick'em page and its data builder.
- `data/`: cached past seasons so runs stay fast.

## Manual refresh
Actions tab > Update Diamond Scout data > Run workflow. Or locally: `python update_stats.py`.
