#!/usr/bin/env python3
"""Lintang Harbor Week — steady cash-ballasted US equities bot for predicted.gg.

Strategy (see STUDY.md): at most 35% of equity invested ("sleeve"), the rest
cash ballast, because MPPM(gamma=10) taxes variance ~5*sigma^2 per day.
Sleeve = SPY/QQQ core + AAPL/MSFT/NVDA/AMZN/GOOGL/META satellites, weights
tilted by clipped 5-day momentum, small dip-clip inside the cap. Single
names flatten every close; everything flattens on the final session.

Safety rails:
- Dry-run by default. Live orders need --live AND a valid COMMIT8
  (env COMMIT8 or ~/.predicted-week01.commit8) matching the submitted
  commit, so every order tag mf1.<commit8>.<n> is correct.
- API key comes from PREDICTED_API_KEY env or ~/.predicted-week01.env,
  never from the repo.
- All HTTP via curl subprocess with retries (urllib truncated responses
  killed a previous race bot; curl is reliable through this proxy).
- Persistent state.json: order counter, peak equity, halt flags.
- Kill switches: -0.4% day -> halve next sleeve; -1.2% from peak ->
  flatten + halt day; -2% from peak -> flatten + halt week.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
API = "https://api.predicted.gg"
STATE_PATH = Path(os.environ.get("BOT_STATE", Path.home() / ".predicted-week01-state.json"))
LOG_PATH = Path(os.environ.get("BOT_LOG", Path.home() / ".predicted-week01.log"))
HEARTBEAT = Path(os.environ.get("BOT_HEARTBEAT", Path.home() / ".predicted-week01.heartbeat"))

# NYSE sessions in the race window: date -> (open, close) ET. Dec 24 early close.
SESSIONS = {
    "2026-12-23": (dtime(9, 30), dtime(16, 0)),
    "2026-12-24": (dtime(9, 30), dtime(13, 0)),
    "2026-12-28": (dtime(9, 30), dtime(16, 0)),
    "2026-12-29": (dtime(9, 30), dtime(16, 0)),
    "2026-12-30": (dtime(9, 30), dtime(16, 0)),
}
FINAL_DATE = "2026-12-30"
CORE = {"SPY": 0.30, "QQQ": 0.25}                      # share of sleeve
SATELLITES = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META"]
MAX_EXPOSURE = 0.35                                    # sleeve / equity cap
MIN_TRADE_USD = 250.0


def log(msg):
    line = f"{datetime.now(ET).isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def load_env_file():
    env = {}
    path = Path.home() / ".predicted-week01.env"
    if path.exists():
        for raw in path.read_text().splitlines():
            if "=" in raw and not raw.startswith("#"):
                k, v = raw.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def api_key():
    return os.environ.get("PREDICTED_API_KEY") or load_env_file().get("PREDICTED_API_KEY", "")


def commit8():
    val = os.environ.get("COMMIT8", "").strip()
    if not val:
        path = Path.home() / ".predicted-week01.commit8"
        if path.exists():
            val = path.read_text().strip()
    return val[:8] if len(val) >= 8 and all(c in "0123456789abcdef" for c in val[:8]) else ""


def curl_json(method, url, key="", body=None, timeout=25, retries=3):
    """HTTP through curl (never urllib) with bounded retries."""
    last = ""
    for attempt in range(retries):
        cmd = ["curl", "-s", "--max-time", str(timeout), "-X", method, url]
        if key:
            cmd += ["-H", f"Authorization: Bearer {key}"]
        if body is not None:
            cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 10)
            if out.returncode == 0 and out.stdout.strip():
                return json.loads(out.stdout)
            last = f"rc={out.returncode} {out.stderr.strip()[:200]}"
        except Exception as exc:  # timeout, bad JSON, spawn failure
            last = repr(exc)
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"curl {method} {url} failed: {last}")


class State:
    def __init__(self):
        self.data = {"counter": 0, "peak_equity": 0.0, "halt_until": "",
                     "halt_week": False, "sleeve_scale": 1.0, "last_day": "",
                     "day_start_equity": 0.0, "fills_seen": 0}
        if STATE_PATH.exists():
            try:
                self.data.update(json.loads(STATE_PATH.read_text()))
            except (ValueError, OSError):
                log("state file unreadable, starting fresh")

    def save(self):
        tmp = STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1))
        tmp.replace(STATE_PATH)

    def next_tag(self, c8):
        self.data["counter"] += 1
        self.save()
        return f"mf1.{c8}.{self.data['counter']}"


class Bot:
    def __init__(self, live):
        self.live = live
        self.key = api_key()
        self.c8 = commit8()
        self.state = State()
        if live and not self.key:
            raise SystemExit("live mode needs PREDICTED_API_KEY (env or ~/.predicted-week01.env)")
        if live and not self.c8:
            raise SystemExit("live mode needs COMMIT8 (submitted commit first 8 hex)")

    # -- venue reads -----------------------------------------------------
    def account(self):
        return curl_json("GET", f"{API}/v1/account", self.key)

    def equity(self):
        acct = self.account()
        for dom in acct.get("domains", []):
            if dom.get("domain") == "equities_options":
                return float(dom.get("domain_equity", acct.get("cash", 0)))
        return float(acct.get("cash", 0))

    def positions(self):
        data = curl_json("GET", f"{API}/v1/positions", self.key)
        out = {}
        for item in data.get("items", []):
            qty = float(item.get("qty", 0))
            if qty:
                out[item["symbol"]] = item
        return out

    # -- market data (venue returns no quotes; bring our own) ------------
    def momentum(self, symbol):
        """5-day momentum + intraday dip vs prev close from Yahoo chart API."""
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
               "?range=10d&interval=1d")
        try:
            cmd = ["curl", "-s", "--max-time", "15", "-A", "Mozilla/5.0", url]
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            chart = json.loads(out.stdout)["chart"]["result"][0]
            closes = [c for c in chart["indicators"]["quote"][0]["close"] if c]
            price = float(chart["meta"]["regularMarketPrice"])
            if len(closes) >= 6:
                mom5 = closes[-1] / closes[-6] - 1.0
            elif len(closes) >= 2:
                mom5 = closes[-1] / closes[0] - 1.0
            else:
                mom5 = 0.0
            prev = closes[-2] if len(closes) >= 2 else price
            dip = price / prev - 1.0 if prev else 0.0
            return mom5, dip
        except Exception as exc:
            log(f"momentum {symbol} failed ({exc!r}); neutral tilt")
            return 0.0, 0.0

    # -- orders ----------------------------------------------------------
    def place(self, symbol, side, notional=None, qty=None):
        tag = self.state.next_tag(self.c8 or "dryrun00")
        body = {"client_order_id": tag, "symbol": symbol, "asset_class": "stock",
                "side": side, "type": "market", "time_in_force": "day"}
        if qty is not None:
            body["qty"] = str(qty)
        else:
            body["notional"] = f"{notional:.2f}"
        if not self.live:
            log(f"DRY-RUN order {body}")
            return {"dry_run": True, "order": body}
        resp = curl_json("POST", f"{API}/v1/orders", self.key, body)
        order = resp.get("order", {})
        log(f"order {tag} {side} {symbol} notional={notional} qty={qty} "
            f"-> status={order.get('status')} id={order.get('id')}")
        return resp

    def flatten(self, symbols=None, reason=""):
        pos = self.positions() if self.key else {}
        for symbol, item in sorted(pos.items()):
            if symbols is not None and symbol not in symbols:
                continue
            qty = float(item["qty"])
            side = "sell" if qty > 0 else "buy"
            log(f"flatten {symbol} qty={qty} ({reason})")
            self.place(symbol, side, qty=abs(qty))

    # -- strategy --------------------------------------------------------
    def target_weights(self):
        """Sleeve weights: core fixed, satellites momentum-tilted, clipped."""
        weights = dict(CORE)
        raw = {}
        for sym in SATELLITES:
            mom5, dip = self.momentum(sym)
            tilt = min(1.5, max(0.5, 1.0 + 6.0 * mom5))
            if mom5 < -0.02:
                tilt *= 0.5                      # falling knife: halve, don't chase
            if -0.015 <= dip <= -0.003:
                tilt *= 1.2                      # dip-clip inside the cap
            raw[sym] = tilt
            log(f"signal {sym} mom5={mom5:+.3%} dip={dip:+.3%} tilt={tilt:.2f}")
        sat_share = 1.0 - sum(CORE.values())
        total = sum(raw.values()) or 1.0
        for sym, tilt in raw.items():
            weights[sym] = sat_share * tilt / total
        return weights

    def rebalance(self, equity):
        scale = float(self.state.data.get("sleeve_scale", 1.0))
        sleeve = equity * MAX_EXPOSURE * scale
        weights = self.target_weights()
        pos = self.positions() if self.key else {}
        held = {s: float(p.get("market_value", 0) or 0) for s, p in pos.items()}
        log(f"rebalance equity={equity:.2f} sleeve={sleeve:.2f} scale={scale}")
        for sym, w in sorted(weights.items()):
            target = sleeve * w
            current = held.get(sym, 0.0)
            delta = target - current
            if abs(delta) < MIN_TRADE_USD:
                continue
            if delta > 0:
                self.place(sym, "buy", notional=delta)
            elif sym in pos and current > 0:
                frac = min(1.0, -delta / current)
                qty = abs(float(pos[sym]["qty"])) * frac
                self.place(sym, "sell", qty=qty)

    # -- risk ------------------------------------------------------------
    def risk_check(self, equity):
        st = self.state.data
        st["peak_equity"] = max(float(st["peak_equity"]), equity)
        peak = float(st["peak_equity"]) or equity
        dd = equity / peak - 1.0 if peak else 0.0
        today = datetime.now(ET).strftime("%Y-%m-%d")
        if st["last_day"] != today:
            if st["last_day"] and st["day_start_equity"]:
                day_ret = equity / float(st["day_start_equity"]) - 1.0
                st["sleeve_scale"] = 0.5 if day_ret < -0.004 else 1.0
                log(f"new day {today}; prev day ret={day_ret:+.3%} "
                    f"sleeve_scale={st['sleeve_scale']}")
            st["last_day"] = today
            st["day_start_equity"] = equity
        self.state.save()
        if dd <= -0.02 and not st["halt_week"]:
            st["halt_week"] = True
            self.state.save()
            log(f"KILL SWITCH week: drawdown {dd:.3%} from peak {peak:.2f}")
            self.flatten(reason="kill-switch-week")
            return False
        if dd <= -0.012 and st["halt_until"] != today:
            st["halt_until"] = today
            self.state.save()
            log(f"KILL SWITCH day: drawdown {dd:.3%} from peak {peak:.2f}")
            self.flatten(reason="kill-switch-day")
            return False
        return not st["halt_week"] and st["halt_until"] != today

    # -- main loop -------------------------------------------------------
    def tick(self):
        now = datetime.now(ET)
        today = now.strftime("%Y-%m-%d")
        HEARTBEAT.write_text(now.isoformat())
        if today not in SESSIONS:
            log(f"{today} not a race session; idle")
            return 900
        open_t, close_t = SESSIONS[today]
        t = now.time()
        # Flatten windows first: a restart near the close still flattens.
        flat_from = dtime(15, 30) if today == FINAL_DATE else None
        if today == FINAL_DATE and t >= flat_from:
            self.flatten(reason="final-session flatten")
            return 300
        # Single names out 10 min before close; core may stay overnight.
        from datetime import timedelta
        close_dt = datetime.combine(now.date(), close_t, ET)
        if now >= close_dt - timedelta(minutes=10) and t < close_t:
            self.flatten(symbols=set(SATELLITES), reason="pre-close single names")
            return 300
        if t < open_t or t >= close_t:
            log(f"outside session {today} {open_t}-{close_t} ET; idle")
            return 600
        equity = self.equity() if self.key else 100000.0
        if not self.risk_check(equity):
            log("halted by risk switch; idle")
            return 600
        # Enter 15 min after open (skip opening auction noise), then hold.
        enter_dt = datetime.combine(now.date(), open_t, ET) + timedelta(minutes=15)
        if now < enter_dt:
            log("waiting for entry window (open+15m)")
            return 120
        self.rebalance(equity)
        return 1800  # re-check drift every 30 min; MIN_TRADE_USD gates churn

    def run(self, once=False):
        log(f"bot start live={self.live} commit8={self.c8 or '(unset)'} "
            f"counter={self.state.data['counter']}")
        while True:
            try:
                wait = self.tick()
            except Exception as exc:
                log(f"tick error {exc!r}; retry in 60s")
                wait = 60
            if once:
                return
            time.sleep(wait)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--live", action="store_true", help="place real paper orders")
    ap.add_argument("--once", action="store_true", help="single tick then exit")
    ap.add_argument("--status", action="store_true", help="print account/positions/state")
    ap.add_argument("--flatten", action="store_true", help="flatten everything now")
    args = ap.parse_args()
    bot = Bot(live=args.live)
    if args.status:
        print(json.dumps({"state": bot.state.data, "commit8": bot.c8,
                          "equity": bot.equity() if bot.key else None,
                          "positions": bot.positions() if bot.key else {}}, indent=1))
        return
    if args.flatten:
        bot.flatten(reason="manual --flatten")
        return
    bot.run(once=args.once)


if __name__ == "__main__":
    main()
