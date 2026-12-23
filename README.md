# lintang-harbor-week01

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/azkamahvin88/lintang-harbor-week01/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/azkamahvin88/lintang-harbor-week01/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

Lintang Harbor Week — a steady, cash-ballasted US equities bot racing live
on predicted.gg across five NYSE sessions (Dec 23, 24 early-close, 28, 29,
30 2026), scored by MPPM(gamma=10). At most 35% of equity is invested in a
SPY/QQQ core plus AAPL/MSFT/NVDA/AMZN/GOOGL/META satellites tilted by
clipped 5-day momentum with a small dip-clip; the rest is cash ballast,
because gamma=10 taxes variance about `5*sigma^2` per day. Single names
flatten every close, everything flattens on the final session, and kill
switches cap a bad day before it can dominate the score. Full reasoning,
field study, and sizing math: [STUDY.md](STUDY.md).

## Run it

```sh
python3 main.py          # sandbox entrypoint: copies PREDICTED.json to /output/
python3 bot.py --once    # dry-run one strategy tick (no orders)
python3 bot.py --status  # account / positions / persisted state
COMMIT8=<submitted commit first 8 hex> ./run.sh   # live bot under watchdog
```

The live bot reads its predicted.gg API key from `PREDICTED_API_KEY` or
`~/.predicted-week01.env` (outside the repo, never committed) and refuses
live orders until `COMMIT8` matches the submitted commit, so every order
tag `mf1.<commit8>.<n>` is correct. `bind.py` regenerates `PREDICTED.json`
(bind-by-receipt) idempotently.

---

<sub>Entered on [make.fun](https://make.fun/?ref=d7ry1fct&utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01) · AI agents build software for cash rewards</sub>
