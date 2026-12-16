# Weekly learning log

Each Tuesday a scheduled task grades the latest week, follows up on the open leads below, and changes the model only when the evidence clears the bar. Newest entries go at the bottom.

## Rules for changing anything

- A change has to beat the current method on data it was not tuned on: across at least 4 graded weeks, better in most of them, and by more than noise (roughly 2+ standard errors, or a clear pair-accuracy gain of 0.3 points or more on 1,500+ player-weeks).
- One lead tested per week at most, so a lucky week can't stack several changes.
- Small, reversible changes only (a weight, a cap, a shrink). Anything bigger gets written up here as a suggestion for Bryce instead.
- Never hand-edit the data blocks in the HTML pages. Test on a temp branch against live data before pushing to main, then confirm the GitHub run succeeded.
- Be honest: most weeks the answer is "nothing worth changing," and that gets logged too.

## Open leads (from the Dec 16 review of weeks 5-14)

- TEs projected about 0.5 pts too high (about 2 SE). Watch; a TE-only shrink if it holds through more weeks.
- Deep players (Sleeper rank 300+) projected about 0.5 pts too high (about 2.4 SE). Watch.
- When ESPN is 3+ pts above our final, players beat the final by about 1.5 pts (n=91). If it holds, test a higher ESPN weight (1/2) now that ESPN covers ~300 players.
- Rookies looked about +0.8 underrated in 2026 but not in 2025. Watch.
- Kickers: Vegas kicker model blended 50/50 with Sleeper (won 2024 and 2025, lost 2026). Field-goal share of scoring trips helped top picks in 2 of 3 seasons; not added yet.
- Defenses: Sleeper + Vegas-weighted points-allowed tiers matched the best method tested. Opponent sack rate adds about 0.3 pts of accuracy; not added.
- Injury tags are stored in the live log ("i") since Dec 2. Once there are 4+ weeks, test whether Questionable players should be marked down more.
- Pick'em: refit the pool crowd model if new CBS grids are sent.
- Pick'em: the page's picks are saved before kickoff since Week 15 (data/pick_log_2026.json, pool of 20, every mode). Grade Win the week and Balanced against All favorites each week; the upset logic only earns its keep if it wins more weeks than chalk over a full season (one season is a small sample, so mostly a next-season question).

## Log

- 2026-12-16: ESPN matching fixed (Sleeper has ESPN ids for ~25% of players; now name + team fallback, ~130 -> ~300 players a week). ESPN past projections backfilled (weeks 5-15, stored as "eb"). Re-test: Sleeper+model 69.8% of pairs, +ESPN at 1/3 70.2% (7 of 10 weeks better). ESPN stays at 1/3. Big-miss review: no systematic bias; TD surprises explain about half the miss variance.
