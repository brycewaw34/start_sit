Project: Diamond Scout (fantasy start/sit + NFL pick'em)

Owner: Bryce (Sleeper username bdubs34). Two pages, hosted free on GitHub Pages and updated automatically. No manual weekly updates.

Live site
- Start/Sit: https://brycewaw34.github.io/start_sit/
- Pick'em: https://brycewaw34.github.io/start_sit/picks.html
- Model report (backtest + live accuracy): https://brycewaw34.github.io/start_sit/backtest.html
- Repo: github.com/brycewaw34/start_sit (Claude GitHub app installed, Claude can push directly)

How it updates
- GitHub Actions runs update_stats.py daily ~6am PT, plus Sunday after early and late inactives (~8:45am and ~12:45pm PT in winter, ~9am and ~12:30pm in summer; doubled crons cover both clock settings). Also runs on any push that changes the code. GitHub's own scheduled runs land 3-9 hours late, so three Claude scheduled tasks trigger the update on time (Pacific): Sun 9:07am (early inactives), Sun 12:07pm (late inactives), Thu/Sun/Mon 3:52pm (night games). The GitHub crons stay as a fallback daily refresh.
- backtest.py runs Tuesdays ~8am PT and regrades everything.
- Weekly learning: a Claude scheduled task runs Tuesdays 1:17pm PT. It grades the week, tests at most one open lead from LEARNING.md, and only makes small changes that beat the current method on data it wasn't tuned on (4+ weeks). Findings and open leads live in LEARNING.md.
- Python standard library only, nothing to install. If a data source fails, the run exits without touching the pages.
- Data is baked into each HTML file between /*@@DATA@@*/ and /*@@END@@*/ markers. Never hand-edit that block. The pages make no network calls.

Data sources (all free)
- Sleeper: player database, weekly stats (api.sleeper.app/stats/nfl/{season}/{week}?season_type=regular&position[]=X, includes team and opponent), weekly projections (same path with /projections/), current week (/v1/state/nfl), league settings and rosters.
- ESPN scoreboard: Vegas lines (DraftKings), kickoff times, scores. ESPN fantasy projections join the blend at 1/3 weight (for players ESPN covers) once live grading shows they help; on since Week 7ish (Weeks 5-14: 71.6% of pairs vs 71.2% without, close calls 58.6% vs 57.7%). Matched to Sleeper by ESPN id, else name + team (+ position); Sleeper only has ESPN ids for ~25% of players, so before Dec 16 only ~130 players a week got ESPN, now ~300. Re-test with ESPN backfilled for weeks 5-14 (2,160 player-weeks): Sleeper+model 69.8% of pairs, +ESPN at 1/3 70.2% (better in 7 of 10 weeks), 1/2 about the same. Backfilled values are stored as "eb" in the live log (not shown on the page at the time). Big-miss review (weeks 5-14): no systematic bias by position, injury tag, usage trend, teammate boosts, Vegas, weather or recent form; TD surprises explain about half of all miss variance (10+ pt over-performers averaged 1.45 rush/rec TDs vs 0.32 normal). Small leads only: TEs about 0.5 pt over-projected, deep players (Sleeper rank 300+) about 0.5 over-projected.
- nflverse (GitHub releases): schedule with closing lines and scores, injury reports, Next Gen Stats (separation, YAC over expected, rush yards over expected).
- Open-Meteo: weather forecasts for open-air stadiums.

Start/sit projections
- Final projection = 75% Sleeper + 25% our model (model.py). The blend weight comes from the Tuesday backtest.
- Model: recency-weighted share of team targets/carries/attempts x team volume (adjusted for Vegas total and spread) x points per opportunity (expected from usage, shrunk toward the player's own results), plus light matchup, implied-points, and wind adjustments.
- Injuries: an out teammate's share goes mostly to same-position teammates; a missing QB's role goes to the next QB on the depth chart. The available QB first on the depth chart gets the whole QB role (fixed Dec 17: backups with a spot start used to soak up part of the starter's share, e.g. Caleb Williams projected 10.6 instead of ~21; 2025 test with the starter known: model QB pairs 58.5% -> 61.2%).
- Backtest (2025 + 2026 so far, about 3,100 player-weeks): final projection 67.2% of start/sit pairs right, Sleeper alone 67.2%, our model alone 65.1%, last-3-games average 62.1%. Final has the smallest average miss (5.50 pts).
- Findings: defense-vs-position matchups barely predict anything (about a 1 pt RB swing between soft and tough defenses), so they're weighted lightly. "Due for more" (usage says he should've scored 4+ more per game) predicted about +3 pts the next week; "running hot" about -5.
- League: G-unit regular (Sleeper league 1389704120419495936), 10 teams, full PPR, 6-pt pass TD, -1 INT, yardage bonuses. Lineup: QB, RB, RB, WR, WR, FLEX, W/T flex, K, DEF. "My League" scoring is the default. config.json holds the league ID and my team owner.
- Dynasty league: G-Unit Dynasty (Sleeper league 1313346517351809024), 12 teams, full PPR, 6-pt pass TD, -1 INT, no yardage bonuses, no TE premium. Lineup: QB, RB, RB, WR, WR, WR, TE, FLEX, FLEX, SUPERFLEX (no K/DEF); 4 taxi, 3 IR. config.json key dynasty_league_id. Start/sit page has a League switch (Redraft / Dynasty, #dynasty in the URL); scoring key "dy". Taxi and IR players are kept out of the best lineup. Model report and weekly review still grade only G-unit.
- Add / drop panel (per league): free agents ranked by how much they'd raise my best lineup over the rest of the fantasy season (this week = our projection, later weeks = Sleeper's weekly projections through the league's last playoff week), each paired with the best drop. Also "better backups" (lineup points added in a week a starter misses) and best available by position. Dynasty never suggests dropping rookies, players 23 or younger, or top-150 names; it's rest-of-season value only. Trade finder: maybe later (deadlines passed).
- K and DEF (G-unit only; dynasty has neither): Sleeper's projections scored with G-unit's exact K/DEF rules (K = 0.1 per FG yard + 1 per XP). For defenses, each points-allowed tier is weighted by its chance around the opponent's Vegas implied score (SD 9.5) instead of Sleeper's single tier. K/DEF test (2016-2026 team-games, G-unit scoring, tested on 2024-26 vs Sleeper's projections): defenses: the opponent's Vegas implied score is the best predictor (about 62% of within-week pairs right, top-5 picks beat an average defense by ~3 pts); season averages only 53%; sack/turnover rates add nothing once Vegas is in; the current Sleeper + weighted-tier method already matches the best. Kickers are near coin flips: Sleeper 54%, our Vegas kicker model (implied pts, dome, wind, cold, team FG att/g, opp FG att allowed/g) 56% but it lost in 2026, so the kicker projection is 50/50 Sleeper + model. They fill the K/DEF lineup slots. Add/drop shows the best K and best DEF for each week through the fantasy playoffs, chosen only from my roster and free agents (never other teams' players).
- Page also shows: best lineup for my team vs my current Sleeper lineup, floor/ceiling (20th-80th percentile), roster tags (MINE / FA / other team), weather, Next Gen Stats.

Pick'em
- My pool: straight-up winners, no confidence points, weekly and season prizes, 20 people, run by text.
- My own weeks 1-5: took 14 underdogs and only 3 won, and left 2 picks blank. That's the full 10-win gap vs picking all favorites (50).
- After week 5 I was 40 correct vs the leader's 51 (leader is basically picking all favorites). Catching up is under 1% even with the best strategy, so the page defaults to Win the week and the focus is weekly prizes.
- Win probability = Phi(-spread / 11.25), fit on 2021-2025 (as accurate as moneylines).
- Edge spots (tested on 2006-2026 vs moneylines, held up in both halves): early-season underdogs (wk 1-4) about +2.8%, underdogs in low-total games (O/U 40 or under) about +2.9%, bigger when it's a small dog (+3 or less). Applied at half strength in pickem.py and tagged EDGE. Small dogs alone, windy games, and Thursday night didn't hold up.
- My pool's real picking habits (fit on 1,700 picks, weeks 1-5 and 7, CBS grids; tallies in data/pool_crowd_2026.json): share on favorite = sigmoid(2.75 x logit(win chance) - 0.45 if favorite is home), plus game-level noise (0.85 on the logit scale). The group leans away from close home favorites and sometimes swarms one underdog (8 of top 10 took CLE in wk 5; 14 of 20 took BAL over favored CIN in wk 7). Team-popularity terms (the group likes PHI and CLE, fades HOU) did not predict held-out weeks, so they're not in the model. Because the group already takes lots of dogs, picking favorites is often the contrarian play.
- Tiebreaker: pool guesses run about 4 pts under the Vegas total (weeks 1-5 and 7; week 7 they were right on it, median 43 vs 43.5); page suggests Vegas total + 2. Totals miss by ~13 pts typically, so it's mostly luck. Week 7: tied for 1st at 9 and lost the tiebreak (DAL-PHI went 59 vs a 44.5 total).
- Each game card also shows: line movement (open vs current spread, BIG MOVE tag at 1.5+ pts or a favorite flip), moneyline win chance as a cross-check, total movement, records (home/road), byes, short weeks, division games. Win chances come from the current line, so sharp money is already baked in; we don't use bet/money split data (no free history to test, and its signal is mostly already in the line).
- Pick log: after every update, log_picks.py opens picks.html#log in headless Chrome and saves the page's picks for a 20-person pool in every mode to data/pick_log_<season>.json (frozen at kickoff). The pick'em page shows the graded track record (Win the week vs Balanced vs All favorites). Started Week 15.
- The page simulates the week against my pool size to find upset picks worth taking. Modes: Most wins, Balanced (max 2 cheap upsets), Win the week. In a 20-person pool, a couple of cheap upsets per week help a little; in pools of 10 or fewer they rarely do.

Files
- diamond_scout_startsit.html, picks.html, backtest.html: the pages
- update_stats.py (daily updater), model.py (projections), datasrc.py (data sources), pickem.py (pick'em data), backtest.py (testing)
- config.json, data/ (cached seasons, live projection log, backtest summary), SETUP.md (full notes)

When I ask for changes: edit the repo, test before pushing, push to main, and confirm the GitHub run succeeded. Be honest about what the data does and doesn't show. No em dashes.
