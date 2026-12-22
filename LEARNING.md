# Weekly learning log

Each Tuesday a scheduled task grades the latest week, follows up on the open leads below, and changes the model only when the evidence clears the bar. Newest entries go at the bottom.

## Rules for changing anything

- A change has to beat the current method on data it was not tuned on: across at least 4 graded weeks, better in most of them, and by more than noise (roughly 2+ standard errors, or a clear pair-accuracy gain of 0.3 points or more on 1,500+ player-weeks).
- One lead tested per week at most, so a lucky week can't stack several changes.
- Small, reversible changes only (a weight, a cap, a shrink). Anything bigger gets written up here as a suggestion for Bryce instead.
- Never hand-edit the data blocks in the HTML pages. Test on a temp branch against live data before pushing to main, then confirm the GitHub run succeeded.
- Be honest: most weeks the answer is "nothing worth changing," and that gets logged too.

## Open leads (from the Dec 16 review of weeks 5-14)

- QB fix (Dec 17): check live grading of QBs from week 15 on (week 15: QBs beat the final by +0.95, SE 1.4, one week only); the model was +2.4 under real results before the fix. Also the model still runs ~1.4 under Sleeper for QBs and ~0.5 under real results for RB/WR overall; worth a look at whether team volume or efficiency is conservative.
- TEs projected about 0.5 pts too high in weeks 5-14 (about 2 SE), but week 15 went the other way (+0.85, n=48). Watch; a TE-only shrink only if it holds through more weeks.
- Deep players (Sleeper rank 300+) projected about 0.5 pts too high (about 2.4 SE). Watch.
- Rookies looked about +0.8 underrated in 2026 but not in 2025. Watch.
- Kickers: Vegas kicker model blended 50/50 with Sleeper (won 2024 and 2025, lost 2026). Field-goal share of scoring trips helped top picks in 2 of 3 seasons; not added yet.
- Defenses: Sleeper + Vegas-weighted points-allowed tiers matched the best method tested. Opponent sack rate adds about 0.3 pts of accuracy; not added.
- Injury tags are stored in the live log ("i") since Dec 2 (weeks 13-15 graded so far). Once there are 4+ weeks (after week 16), test whether Questionable players should be marked down more.
- Pick'em: refit the pool crowd model if new CBS grids are sent.
- Pick'em: the page's picks are saved before kickoff since Week 15 (data/pick_log_2026.json, pool of 20, every mode). Grade Win the week and Balanced against All favorites each week; the upset logic only earns its keep if it wins more weeks than chalk over a full season (one season is a small sample, so mostly a next-season question).

## Log

- 2026-12-16: ESPN matching fixed (Sleeper has ESPN ids for ~25% of players; now name + team fallback, ~130 -> ~300 players a week). ESPN past projections backfilled (weeks 5-15, stored as "eb"). Re-test: Sleeper+model 69.8% of pairs, +ESPN at 1/3 70.2% (7 of 10 weeks better). ESPN stays at 1/3. Big-miss review: no systematic bias; TD surprises explain about half the miss variance.
- 2026-12-17: QB bug fixed. Backup QBs' passing shares were measured only over games they played (e.g. a spot start), then shares were normalized across all of a team's QBs, squeezing the starter (Caleb Williams got 48% of CHI's pass attempts; model 10.6 vs Sleeper 22.1). Live 2026 (weeks 5-14): QBs beat the model by +2.4 pts on average vs -0.06 for Sleeper. Fix: when the depth chart is known (live), the first available QB on it gets the QB role and backups get none unless he's out; without a depth chart (backtest) the old hedge stays. Test on 2025 with the actual starter known: model QB pairs 58.5% -> 61.2%, MAE 6.93 -> 6.29; final blend QB pairs 59.9% -> 61.1%. Note: the Tuesday backtest can't see this fix (no depth charts), so judge it from live grading.
- 2026-12-22: Graded week 15 (245 players). Final 69.1% of pairs vs Sleeper 68.9%, model 67.2%, ESPN 68.1%; MAE 5.29 for final and Sleeper. Season live (weeks 5-15, 2,430 players): final 69.6% vs Sleeper 69.2%. Bryce started exactly the tool's lineup: 117.1 skill pts vs 122.3 in hindsight (Taylor 9.6 on 19.5, McConkey 4.3 on 13.2), won 127.1-111.7. Pick'em: all three modes and all favorites went 9 of 16 (plus a PIT-BAL tie); Win the week's two upsets split (DET won, LV lost). Tested the ESPN weight lead (1/2 vs current 1/3) on weeks 5-15 with actuals pulled via the probe branch (2,403 players with ESPN): pairs 70.11% vs 70.06%, +0.06 pts, SE 0.05, better in 7 of 11 weeks, and week 15 (the only week the lead hadn't seen) went the other way. Leave-one-week-out also picks 1/2 but gains only 0.06. Below the bar (0.3 pts or 2 SE), so ESPN stays at 1/3 and the lead is closed for this season. The "ESPN 3+ above final" group is only 14 players with the current blend (+1.4 pts), too few to act on. Big misses: mostly QBs both ways (Mayfield, Mahomes, Slovis, Sanders under; Young, Dalton, Mendoza, Allen, Williams over), no direction, normal QB variance. Nothing changed.
