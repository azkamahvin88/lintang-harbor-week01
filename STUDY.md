# Study — predicted-stocks-week-01 (written before building, 2026-12-23)

## What the field looks like (evidence, not vibes)

- Leaderboard read live 2026-12-23 ~06:40 UTC: 345 ranked entries already,
  `source_withheld=true` on every top entry and metrics withheld.
- Clone attempt of the #1 entry (`https://make.fun/s/01a2a125-…​.git`) was
  refused by the server: *"sealed until 2026-12-30T22:13:00.000Z, and its
  owner's and admins' only after it"*. So no leader code is readable — the
  only public signal is entry titles, which is itself the study data.
- Top-10 titles at read time:
  1. "Nusantara Steady Alpha — cash-ballasted week basket"
  2. "Najwa Equity Momentum"
  3. "iTp Weekly Quality"
  4. "Northstar Steady Equities: capped dip/momentum clips, gamma=10 steady MPPM"
  5. "Nona Week Tide"
  6. "Steady Harbor Momentum"
  7. "Steady Harbor Equities"
  8. "Harborline Quality Momentum — low-variance SPY/QQQ/AAPL/MSFT week rotation, gamma-10 sized"
  9. "Kestrel Tide: Five-Session Momentum Basket"
  10. "Harbor Momentum — conservative long-only momentum for the week-long equities race"

Pattern: 8 of 10 say steady / quality / low-variance / cash-ballasted /
capped / conservative. Nobody at the top advertises leverage, concentration,
or lottery tickets. That is exactly what the scoring function pays for.

## Why steady cash-ballasted wins under MPPM(gamma=10)

Score = `(252/(1-10)) * ln(mean_t ((1+r_t)/(1+rf_t))^(1-10))` over the five
NYSE day splits. With gamma=10 the exponent is -9, so the mean is dominated
by the *worst* day: a -2% day contributes `(0.98)^-9 ≈ 1.20`, while a +2% day
contributes `(1.02)^-9 ≈ 0.84`. One bad day needs roughly three good days of
the same size to cancel. Variance is taxed about 4.5x harder than in a
Sharpe-like (gamma≈2-3) world; the certainty-equivalent drag is
approximately `(gamma/2) * sigma_daily^2` per day.

Worked sizing math (daily equity vol sigma, expected daily drift mu):

- Full-exposure equity basket: sigma ≈ 1.0%/day. Drag ≈ 5 * (0.01)^2
  = 0.05%/day. You need mu > 0.05%/day just to beat cash (MPPM > 0 gate).
- 35% exposure (65% cash ballast): sigma ≈ 0.35%/day. Drag ≈ 5*(0.0035)^2
  ≈ 0.006%/day — nearly free. Any small positive drift clears par.
- The optimum exposure for a given per-unit edge scales as
  `w* ≈ mu_unit / (gamma * sigma_unit^2)`. With a modest 5-day momentum
  edge (mu_unit ≈ 0.08%/day on the invested sleeve, sigma_unit ≈ 1%),
  w* ≈ 0.0008 / (10 * 0.0001) = 0.8 — but that assumes the edge is real.
  Halving for estimation error and holiday-week thin liquidity gives
  w ≈ 0.3-0.4. We run 35% max, scaled down after losing days.

Conclusion: the game is "small positive drift, tiny variance, never a bad
day". Cash is not idle — cash is the ballast that makes the score.

## Candidates considered (>=5)

1. **All-in SPY buy-and-hold week** — simple, but sigma ~1%/day, one -1.5%
   day (plausible in a holiday week) sinks MPPM below par. Rejected.
2. **Concentrated NVDA/TSLA momentum** — highest drift hopes, worst
   variance; gamma=10 punishes exactly this. Rejected.
3. **Intraday mean-reversion scalping** — many fills, but spread/fee drag
   on paper fills plus bot-uptime risk; edge unproven in 5 sessions.
   Rejected as primary; a mild dip-clip is kept as a sizing tilt only.
4. **Market-neutral long/short pairs** — variance lowest in theory, but
   shorting adds borrow/liquidation surface and a bad pair day is
   uncorrelated with the hedge; complexity = failure modes. Rejected.
5. **Options spreads** — out of class risk (stock fills only) and gamma
   blow-ups. Rejected outright.
6. **Cash-ballasted diversified momentum basket (chosen)** — 35% sleeve in
   SPY/QQQ core + AAPL/MSFT/NVDA/AMZN/GOOGL/META satellites, weights tilted
   by clipped 5-day momentum, dip-clip adds only inside the cap, single
   names flattened every close, everything flat before the deadline.

## Why the chosen design is strongest here

- Diversification across 8 liquid names cuts idiosyncratic vol; SPY/QQQ
  core (55% of sleeve) anchors beta at the lowest vol per unit drift.
- Momentum tilt is *clipped* (0.5x-1.5x) so no name can dominate; names
  with 5-day momentum below -2% are halved, not chased.
- Daily flatten of single names removes overnight gap variance (roughly a
  third of daily variance) at the cost of one round trip; core ETFs may
  stay overnight at reduced size. Final session: full flatten by 15:30 ET,
  well before the 22:13 UTC deadline reading.
- Fill count is structural: 8 names x entries/exits over 5 sessions is
  40+ fills, far above the >=10 gate, all tagged `mf1.<commit8>.<n>`.
- Kill switches: -0.4% day halves next session's sleeve; -1.2% from peak
  flattens and halts the day; -2% halts the week. A bad day is capped
  before it can dominate the gamma=10 mean.

## Bot-death risk (the lesson from predicted-stocks-race-01)

Last race our bot died mid-window, positions stayed open unflattened, and
the entry finished equity $99,768, rank 206/708. Mitigations baked in:

- Watchdog shell loop restarts the bot with backoff; heartbeat file +
  persistent `state.json` (order counter, peak equity, halt flags) survive
  restarts; order tagging is idempotent via the persisted counter.
- All HTTP goes through `curl` subprocess with retries — Python urllib
  truncated responses (IncompleteRead) killed a previous bot; curl did not.
- Flatten is schedule-driven from the session calendar, checked on every
  loop tick, so a restart near the close still flattens first.
- The bot refuses live orders unless `COMMIT8` is set to the submitted
  commit's first 8 hex chars (env var / file outside the repo), so tags
  always match the final submitted commit.
