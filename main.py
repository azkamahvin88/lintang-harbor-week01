#!/usr/bin/env python3
"""Sandbox entrypoint: copy PREDICTED.json to /output/PREDICTED.json.

Runs with no network and no secrets (grader sandbox). The live trading
bot is bot.py, run on our own infrastructure during the NYSE sessions;
nothing else written here is scored.
"""
import shutil
import sys
from pathlib import Path


def main():
    candidates = [Path("/bot/PREDICTED.json"),
                  Path(__file__).resolve().parent / "PREDICTED.json",
                  Path.cwd() / "PREDICTED.json"]
    source = next((p for p in candidates if p.exists()), None)
    if source is None:
        print("PREDICTED.json not found", file=sys.stderr)
        return 1
    out_dir = Path("/output")
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        out_dir = Path.cwd() / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, out_dir / "PREDICTED.json")
    print(f"copied {source} -> {out_dir / 'PREDICTED.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
