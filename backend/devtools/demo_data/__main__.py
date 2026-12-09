"""``python -m devtools.demo_data [--out DIR]``: regenerate the synthetic dataset."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from devtools.demo_data.generate import generate

DEFAULT_OUT = Path(__file__).resolve().parents[3] / "datasets" / "synthetic" / "v1"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output directory")
    args = parser.parse_args(argv)
    paths = generate(args.out)
    sys.stdout.write(f"Wrote {len(paths)} files to {args.out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
