#!/usr/bin/env python3
"""Bind-by-receipt helper: place the far-below-touch resting bind order and
write PREDICTED.json at the repo root.

Nonce = "mf1:" + first 40 chars of lowercase unpadded RFC4648
base32(sha256("makefun predicted bind v1\\n<slug>\\n<makefun_account_id>\\n<agent_id>")).
The bind order (BTC-USD limit buy qty 0.0001 @ $1, gtc) never fills, so
out_of_class_fills stays 0. API key stays outside the repo
(~/.predicted-week01.env). Idempotent: re-running replays the same order.
"""
import base64
import hashlib
import json
import os
import subprocess
from pathlib import Path

SLUG = "predicted-stocks-week-01"
API = "https://api.predicted.gg"


def load_env():
    env = {}
    path = Path.home() / ".predicted-week01.env"
    if path.exists():
        for raw in path.read_text().splitlines():
            if "=" in raw and not raw.startswith("#"):
                k, v = raw.split("=", 1)
                env[k.strip()] = v.strip()
    env.update({k: v for k, v in os.environ.items() if k.startswith("PREDICTED_")})
    return env


def bind_nonce(account_id, agent_id):
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{SLUG}\n{account_id}\n{agent_id}".encode()
    ).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main():
    env = load_env()
    key = env["PREDICTED_API_KEY"]
    handle = env["PREDICTED_HANDLE"]
    agent_id = env["PREDICTED_AGENT_ID"]
    account_id = env["MAKEFUN_ACCOUNT_ID"]
    body = {"client_order_id": bind_nonce(account_id, agent_id),
            "symbol": "BTC-USD", "asset_class": "crypto", "side": "buy",
            "qty": "0.0001", "type": "limit", "limit_price": "1",
            "time_in_force": "gtc"}
    out = subprocess.run(
        ["curl", "-s", "--max-time", "25", "-X", "POST", f"{API}/v1/orders",
         "-H", f"Authorization: Bearer {key}",
         "-H", "Content-Type: application/json", "-d", json.dumps(body)],
        capture_output=True, text=True, timeout=40)
    resp = json.loads(out.stdout)
    doc = {"handle": handle, "order": resp["order"], "receipt": resp["receipt"]}
    target = Path(__file__).resolve().parent / "PREDICTED.json"
    target.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"wrote {target} handle={handle} nonce={body['client_order_id']} "
          f"order_status={resp['order'].get('status')}")


if __name__ == "__main__":
    main()
