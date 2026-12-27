#!/usr/bin/env python3
"""Entrypoint for the make.fun grader sandbox.

The sandbox runs with no network and no secrets, so this file does the
one job it can honestly do there: copy the bind receipt file,
PREDICTED.json, from beside this script into /output/PREDICTED.json,
creating the output directory first if it is missing.  Live trading
lives in trade.py and runs outside the sandbox.
"""

import shutil
import sys
from pathlib import Path


def find_receipt():
    """Locate PREDICTED.json next to this file, else in the cwd."""
    beside_script = Path(__file__).resolve().parent / "PREDICTED.json"
    if beside_script.is_file():
        return beside_script
    in_cwd = Path.cwd() / "PREDICTED.json"
    if in_cwd.is_file():
        return in_cwd
    return beside_script


def main():
    source = find_receipt()
    if not source.is_file():
        print("PREDICTED.json not found beside main.py or in the cwd", file=sys.stderr)
        return 1
    output_dir = Path("/output")
    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / "PREDICTED.json"
    shutil.copyfile(source, destination)
    print("copied %s -> %s (%d bytes)" % (source, destination, destination.stat().st_size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
